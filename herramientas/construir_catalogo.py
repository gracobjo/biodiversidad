#!/usr/bin/env python3
"""Convierte la tabla oficial LESRPE/CEEA del MITECO en el catálogo legal del cribado.

Entrada : Excel "TablaLESRPE-CEEA_AAAAMMDD.xlsx" (hoja "Taxonomía Especies LESRPE").
Salida  : catalogo_legal.json  (version + especies, validable por cribado.servicio.cargar_catalogo)
          revision_catalogo.csv (todo lo que exige criterio humano)

Uso:
    uv run python herramientas/construir_catalogo.py TablaLESRPE-CEEA_12112026.xlsx
    uv run python herramientas/construir_catalogo.py TablaLESRPE-CEEA_12112026.xlsx --gbif
    uv run python herramientas/construir_catalogo.py tabla.xlsx --gbif --invasoras invasoras.txt

Criterios (el motor del cribado cruza por speciesKey de GBIF o por el campo `species`
de cada registro, que es un binomio SIN autoría):
  * Categoría del Excel -> estatus 1:1: "En peligro de extinción" -> EN_PELIGRO,
    "Vulnerable" -> VULNERABLE, "LESRPE" -> LESRPE.
  * Subespecies (por el nombre actualizado): GBIF resuelve su speciesKey al de la especie madre, así que asignarlo
    marcaría TODA la especie. Por defecto se OMITEN (--subespecies especie las incluye
    a nivel de especie, como sobreinclusión conservadora).
  * Taxones con población referida (p. ej. solo Canarias): se conservan las
    poblaciones y sus ámbitos reconocidos para el cruce territorial preliminar.
    Los ámbitos desconocidos requieren revisión.
  * Filas sin categoría, descatalogadas o sin binomio se omiten y van a revisión.
    Los géneros y familias invasores se conservan para revisión en el cribado.
Este archivo es una ayuda de preparación, no una validación jurídica.
"""
import argparse
import csv
import hashlib
import json
import re
import sys
import time
from collections import OrderedDict
from datetime import date
from pathlib import Path

from openpyxl import load_workbook
from requests import RequestException

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from cribado.ambito import normalizar_ambito
from cribado.reglas import validar_reglas_superior
from cribado.servicio import ErrorCribado, cargar_catalogo

HOJA_TAXONOMIA = "Taxonomía Especies LESRPE"
HOJA_NORMATIVA = "Normativa Especies"
HOJA_TOTAL = "Nº total Taxones"
HOJA_NORMAS = "Relación Normas LESRPE_CEEA"
GRUPOS = {"FLORA", "INVERTEBRADOS", "PECES", "ANFIBIOS", "REPTILES", "AVES", "MAMÍFEROS"}
CATEGORIAS = {"en peligro de extinción": "EN_PELIGRO", "vulnerable": "VULNERABLE", "lesrpe": "LESRPE"}
PARTICULAS = {"de", "von", "van", "ex", "in", "et", "y", "della", "du", "la", "le", "da", "di", "del", "der", "den"}
RE_BINOMIO = re.compile(r"^([A-Z][a-zà-ÿ-]+)\s+([a-z][a-zà-ÿ-]+)(?=[\s(\[A-Z.,]|$)")
RE_SUBGENERO = re.compile(r"^([A-Z][a-zà-ÿ-]+)\s+\([A-Z][a-zà-ÿ-]+\)\s+")
RE_INFRA = re.compile(r"\b(subsp|ssp|var|nothosubsp)\.\s*[a-z]")
GBIF_MATCH = "https://api.gbif.org/v1/species/match"
REGLAS_SUPERIORES = Path(__file__).resolve().parents[1] / "datos" / "catalogos" / "excepciones_superiores.json"
CORRECCIONES_GBIF = Path(__file__).resolve().parents[1] / "datos" / "catalogos" / "correcciones_gbif.json"
CATEGORIAS_PENDIENTES = Path(__file__).resolve().parents[1] / "datos" / "catalogos" / "categorias_pendientes.json"


def limpiar(valor):
    return re.sub(r"\s+", " ", str(valor)).strip() if valor is not None else ""


def normalizar(nombre):
    return RE_SUBGENERO.sub(r"\1 ", limpiar(nombre))  # "Carabus (Messocarabus) riffensis" -> "Carabus riffensis"


def binomio(nombre):
    m = RE_BINOMIO.match(normalizar(nombre))
    if not m or m.group(2) in {"spp", "sp", "cf", "aff"}:
        return None
    return f"{m.group(1)} {m.group(2)}"


def es_trinomio(nombre):
    if RE_INFRA.search(limpiar(nombre)):
        return True
    resto = normalizar(nombre)[len(binomio(nombre) or ""):].split()
    if not resto:
        return False
    sig = resto[0]
    return bool(re.fullmatch(r"[a-z][a-zà-ÿ-]{2,}", sig)) and sig not in PARTICULAS


def leer_excel(ruta):
    libro = load_workbook(ruta, read_only=True, data_only=True)
    for hoja in (HOJA_TAXONOMIA, HOJA_NORMATIVA):
        if hoja not in libro.sheetnames:
            sys.exit(f"Falta la hoja '{hoja}'. Hojas: {libro.sheetnames}")
    rangos = {}
    for fila in libro[HOJA_NORMATIVA].iter_rows(min_row=2, values_only=True):
        if isinstance(fila[1], int) and fila[4]:
            rangos[fila[1]] = limpiar(fila[4]).lower()
    meta = {"fecha_listado": None, "ultima_norma": None}
    if HOJA_TOTAL in libro.sheetnames:
        celda = next(libro[HOJA_TOTAL].iter_rows(max_row=1, values_only=True))[0]
        m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", str(celda or ""))
        if m:
            meta["fecha_listado"] = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    if HOJA_NORMAS in libro.sheetnames:
        normas = [limpiar(f[0]) for f in libro[HOJA_NORMAS].iter_rows(values_only=True) if f[0]]
        meta["ultima_norma"] = normas[-1].split(".")[0] if normas else None
    filas, grupo = [], None
    for f in libro[HOJA_TAXONOMIA].iter_rows(min_row=2, values_only=True):
        f = list(f[:9]) + [None] * (9 - len(f[:9]))
        id_, nombre, actual, comun, comun_act, poblacion, categoria, anterior, obs = f
        if id_ is None and limpiar(nombre).upper() in GRUPOS:
            grupo = limpiar(nombre).upper()
            continue
        if not isinstance(id_, int) or not (limpiar(actual) or limpiar(nombre)):
            continue
        filas.append({"id": id_, "grupo": grupo, "nombre_excel": limpiar(nombre),
                      "actualizado": limpiar(actual) or limpiar(nombre), "comun": limpiar(comun_act or comun),
                      "poblacion": limpiar(poblacion), "categoria": limpiar(categoria),
                      "obs": limpiar(obs), "rango": rangos.get(id_)})
    libro.close()
    return filas, meta


def consultar_gbif(nombre, cache, sesion):
    if nombre in cache and cache[nombre].get("matchType") != "ERROR":
        return cache[nombre]
    for intento in range(3):
        try:
            resp = sesion.get(GBIF_MATCH, params={"name": nombre, "strict": "false", "verbose": "false"}, timeout=20)
            resp.raise_for_status()
            break
        except RequestException as error:
            if intento == 2:
                raise RuntimeError(f"No se pudo consultar GBIF para {nombre}: {error}") from error
            time.sleep(1 + intento * 2)
    cache[nombre] = resp.json()
    time.sleep(0.05)
    return cache[nombre]


def anadir_nota(registro, texto):
    notas = registro.get("nota", "").split("\n") if registro.get("nota") else []
    if texto not in notas:
        notas.append(texto)
    registro["nota"] = "\n".join(notas)


def buscar_registro(taxones, nombre, clave):
    por_nombre = next((t for t in taxones.values()
                       if t["nombre_cientifico"].casefold() == nombre.casefold()), None)
    por_clave = next((t for t in taxones.values()
                      if clave is not None and t.get("speciesKey") == clave), None)
    if por_nombre and por_clave and por_nombre is not por_clave:
        raise ValueError(f"El nombre {nombre} y la clave GBIF {clave} corresponden a entradas distintas.")
    registro = por_nombre or por_clave
    if registro and clave and registro.get("speciesKey") not in (None, clave):
        raise ValueError(f"El nombre {nombre} tiene claves GBIF incompatibles.")
    return registro


def _leer_registros(ruta, campo):
    if not ruta.exists():
        return []
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(datos, dict) or not isinstance(datos.get(campo), list):
        raise ValueError(f"Archivo {ruta} inválido: se requiere la lista {campo}.")
    return datos[campo]


def cargar_correcciones(ruta):
    correcciones = {}
    for entrada in _leer_registros(ruta, "correcciones"):
        if (not isinstance(entrada, dict)
                or not all(isinstance(entrada.get(c), str) and entrada[c].strip()
                           for c in ("nombre_excel", "motivo", "fuente"))):
            raise ValueError("Corrección GBIF inválida: requiere nombre_excel, motivo y fuente.")
        nombre, clave = entrada.get("nombre_aceptado"), entrada.get("speciesKey")
        if (nombre is not None and (not isinstance(nombre, str) or binomio(nombre) != nombre)):
            raise ValueError("Corrección GBIF con nombre aceptado no binomial.")
        if clave is not None and (isinstance(clave, bool) or not isinstance(clave, int) or clave <= 0):
            raise ValueError("Corrección GBIF con speciesKey inválida.")
        if nombre is None and clave is None:
            raise ValueError("Corrección GBIF sin nombre aceptado ni speciesKey.")
        identidad = limpiar(entrada["nombre_excel"]).casefold()
        if identidad in correcciones:
            raise ValueError(f"Corrección GBIF duplicada: {entrada['nombre_excel']}.")
        correcciones[identidad] = entrada
    return correcciones


def cargar_categorias(ruta):
    categorias = {}
    for entrada in _leer_registros(ruta, "categorias"):
        if (not isinstance(entrada, dict) or isinstance(entrada.get("id_taxon"), bool)
                or not isinstance(entrada.get("id_taxon"), int) or entrada["id_taxon"] <= 0
                or not all(isinstance(entrada.get(c), str) and entrada[c].strip()
                           for c in ("nombre_excel", "estatus", "motivo", "fuente"))
                or not isinstance(entrada.get("poblacion"), str)
                or entrada["estatus"] not in CATEGORIAS.values()):
            raise ValueError("Categoría pendiente inválida: revise id_taxon, nombre_excel, poblacion, estatus, motivo y fuente.")
        identidad = (entrada["id_taxon"], limpiar(entrada["nombre_excel"]).casefold(),
                     limpiar(entrada["poblacion"]).casefold())
        if identidad in categorias:
            raise ValueError(f"Categoría pendiente duplicada: {entrada['id_taxon']}, {entrada['nombre_excel']}.")
        categorias[identidad] = entrada
    return categorias


def _correccion(correcciones, nombre_excel):
    return correcciones.get(limpiar(nombre_excel).casefold())


def _resolver_gbif(nombre, candidatos, correccion, sesion, cache, subespecie=False):
    if correccion:
        nombre = correccion.get("nombre_aceptado") or nombre
        if correccion.get("speciesKey") is not None:
            return nombre, correccion["speciesKey"], False, None
        candidatos = [nombre]
    if sesion is None:
        return nombre, None, False, None
    respuesta = None
    for candidato in candidatos:
        respuesta = consultar_gbif(candidato, cache, sesion)
        if respuesta.get("matchType") == "EXACT" and respuesta.get("rank") == "SPECIES" and respuesta.get("speciesKey"):
            return respuesta.get("canonicalName") or binomio(candidato) or nombre, respuesta["speciesKey"], False, respuesta
        if respuesta.get("matchType") == "EXACT" and respuesta.get("speciesKey") and subespecie:
            return nombre, respuesta["speciesKey"], False, respuesta
    return nombre, None, True, respuesta


def construir(filas, args, sesion=None, cache=None, correcciones=None, categorias=None):
    revision, taxones = [], OrderedDict()
    correcciones = correcciones or {}
    categorias = categorias or {}

    def avisar(fila, motivo, detalle, nombre_cat=""):
        revision.append({"id_taxon": fila["id"], "grupo": fila["grupo"] or "", "nombre_excel": fila["actualizado"],
                         "nombre_catalogo": nombre_cat, "categoria_excel": fila["categoria"],
                         "poblacion": fila["poblacion"], "motivo": motivo, "detalle": detalle})

    for fila in filas:
        cat = fila["categoria"].lower()
        categoria = categorias.get((fila["id"], limpiar(fila["actualizado"]).casefold(),
                                    limpiar(fila["poblacion"]).casefold()))
        if categoria and cat:
            raise ValueError(f"La fila {fila['id']} ya tiene categoría; revisar la categoría curada.")
        if cat.startswith("desc"):
            avisar(fila, "DESCATALOGADA", "Taxón excluido del Listado/Catálogo; no se incluye.")
            continue
        estatus = categoria["estatus"] if categoria else CATEGORIAS.get(cat)
        if not estatus:
            avisar(fila, "SIN_CATEGORIA", "El Excel no indica categoría (suele ser una nota al pie sobre género/familia). "
                   "No se incluye hasta confirmarla en el BOE.")
            continue
        nombre = binomio(fila["actualizado"])
        if not nombre:
            avisar(fila, "NOMBRE_NO_BINOMIAL", "Género, familia o híbrido: el motor necesita especie.")
            continue
        nombre_original = nombre
        # El rango de la hoja "Normativa" describe el taxón de la norma original, no el nombre
        # actualizado; por eso manda el nombre actualizado y la discrepancia se avisa.
        subesp = es_trinomio(fila["actualizado"])
        rango_discrepante = fila["rango"] == "subespecie" and not subesp
        if rango_discrepante:
            avisar(fila, "RANGO_DISCREPANTE", "La norma lista una subespecie, pero el nombre actualizado es una especie; "
                   "se incluye a nivel de especie. Confirmar en el BOE.", nombre)
        if subesp and args.subespecies == "omitir":
            avisar(fila, "SUBESPECIE", f"Omitida: GBIF asignaría el speciesKey de {nombre}, marcando toda la especie.", nombre)
            continue
        correccion = _correccion(correcciones, fila["actualizado"])
        nombre, clave, gbif_pendiente, respuesta = _resolver_gbif(
            nombre, [fila["actualizado"]], correccion, sesion, cache, subespecie=subesp)
        if gbif_pendiente:
            avisar(fila, "GBIF_SIN_COINCIDENCIA_EXACTA",
                   f"matchType={respuesta.get('matchType')}, rank={respuesta.get('rank')}, "
                   f"canonico={respuesta.get('canonicalName')}; se deja solo el nombre.", nombre)
        reg = buscar_registro(taxones, nombre, clave)
        if reg is None:
            reg = taxones[nombre] = {"nombre_cientifico": nombre, "speciesKey": clave, "estatus": [],
                                      "nombre_comun": fila["comun"] or None, "taxon_id_mite": fila["id"],
                                      "grupo": fila["grupo"], "poblaciones": [], "origen": "LESRPE-CEEA"}
        elif reg["nombre_cientifico"].casefold() != nombre.casefold():
            nota = f"Clave GBIF compartida con {nombre} (MITECO {fila['id']}); revisar equivalencia."
            anadir_nota(reg, nota)
            avisar(fila, "CLAVE_GBIF_COMPARTIDA", nota, reg["nombre_cientifico"])
        if clave and not reg["speciesKey"]:
            reg["speciesKey"] = clave
        if estatus not in reg["estatus"]:
            reg["estatus"].append(estatus)
        if fila["poblacion"]:
            ambito = normalizar_ambito(fila["poblacion"])
            poblacion = {"poblacion": fila["poblacion"], "estatus": estatus, "ambito": ambito}
            if poblacion not in reg["poblaciones"]:
                reg["poblaciones"].append(poblacion)
            if ambito is None:
                avisar(fila, "AMBITO_NO_NORMALIZABLE",
                       "Población no reconocida; requiere revisión y no se filtra por ámbito.", nombre)
        if subesp:
            anadir_nota(reg, "Subespecie incluida a nivel de especie (sobreinclusión conservadora).")
            avisar(fila, "SUBESPECIE_A_NIVEL_ESPECIE", "Incluida con el binomio de la especie; revisar.", nombre)
        if rango_discrepante:
            anadir_nota(reg, "La norma lista una subespecie y el nombre actualizado es una especie; revisar.")
        if gbif_pendiente:
            anadir_nota(reg, "Sin coincidencia exacta de especie en GBIF; revisar identificación.")
        if correccion:
            detalle = f"Corrección GBIF manual: {correccion['motivo']} Fuente: {correccion['fuente']}"
            anadir_nota(reg, detalle)
            avisar(fila, "CORRECCION_GBIF", detalle, nombre)
        if categoria:
            detalle = f"Categoría curada: {categoria['estatus']}. {categoria['motivo']} Fuente: {categoria['fuente']}"
            anadir_nota(reg, detalle)
            avisar(fila, "CATEGORIA_CURADA", detalle, nombre)
        if nombre.casefold() != nombre_original.casefold():
            nota = f"GBIF asigna {nombre} a {nombre_original} (MITECO {fila['id']}); revisar equivalencia."
            anadir_nota(reg, nota)
            avisar(fila, "NOMBRE_GBIF_DISTINTO", nota, reg["nombre_cientifico"])
        if fila["obs"]:
            anadir_nota(reg, f"Observación del Excel: {fila['obs']}")
            avisar(fila, "OBSERVACION_EXCEL", fila["obs"], nombre)
    for reg in taxones.values():
        if reg["poblaciones"]:
            avisar({"id": reg["taxon_id_mite"], "grupo": reg["grupo"], "actualizado": reg["nombre_cientifico"],
                    "categoria": "/".join(reg["estatus"]), "poblacion": "; ".join(p["poblacion"] for p in reg["poblaciones"])},
                   "AMBITO_TERRITORIAL", "Protección referida a una población/zona; el filtro es preliminar y requiere revisión.",
                   reg["nombre_cientifico"])
        if len(reg["estatus"]) > 1:
            avisar({"id": reg["taxon_id_mite"], "grupo": reg["grupo"], "actualizado": reg["nombre_cientifico"],
                    "categoria": "/".join(reg["estatus"]), "poblacion": ""},
                   "CATEGORIAS_MULTIPLES", "Varias categorías según población; se conservan todas.", reg["nombre_cientifico"])
    return taxones, revision


def leer_invasoras(ruta):
    """Lee Tabla_CEEEI_*.xlsx (hoja "Especies_CEEEI") o un TXT con un nombre por línea."""
    ruta = Path(ruta)
    if ruta.suffix.lower() != ".xlsx":
        return [{"grupo": "", "rango": "especie", "nombre": limpiar(l), "actualizado": "", "ambito": "", "comun": "",
                 "norma": "", "obs": ""} for l in ruta.read_text(encoding="utf-8").splitlines() if limpiar(l)], {}
    libro = load_workbook(ruta, read_only=True, data_only=True)
    filas = []
    for f in libro["Especies_CEEEI"].iter_rows(min_row=2, values_only=True):
        f = list(f[:9]) + [None] * (9 - len(f[:9]))
        if not limpiar(f[2]):
            continue
        filas.append({"grupo": limpiar(f[0]), "rango": limpiar(f[1]).lower(), "nombre": limpiar(f[2]),
                      "actualizado": limpiar(f[3]), "ambito": limpiar(f[4]).rstrip("."), "comun": limpiar(f[5]),
                      "norma": limpiar(f[6]), "obs": limpiar(f[8])})
    meta = {"declarados": None, "ultima_norma": None}
    if "Nº_Total_Taxones" in libro.sheetnames:
        for f in libro["Nº_Total_Taxones"].iter_rows(values_only=True):
            if f and limpiar(f[0]).lower() == "total":
                meta["declarados"] = next((v for v in reversed(f) if isinstance(v, (int, float))), None)
    if "Relación_Normas" in libro.sheetnames:
        normas = [limpiar(f[1]) for f in libro["Relación_Normas"].iter_rows(values_only=True) if len(f) > 1 and f[1]]
        m = re.match(r"(Orden|Real Decreto) [^,]+", normas[-1]) if normas else None
        meta["ultima_norma"] = m.group(0) if m else None
    libro.close()
    return filas, meta


def cargar_reglas_superiores(ruta):
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    if not isinstance(datos, dict) or not isinstance(datos.get("taxones"), list):
        raise ValueError("Archivo de excepciones de taxones superiores inválido.")
    reglas = {}
    for regla in datos["taxones"]:
        if (not isinstance(regla, dict) or regla.get("rango") not in ("genero", "familia")
                or not isinstance(regla.get("nombre"), str) or not regla["nombre"].strip()):
            raise ValueError("Taxón superior inválido en el archivo de excepciones.")
        validar_reglas_superior(regla)
        if not re.fullmatch(r"[a-f0-9]{64}", str(regla.get("sha256_fila", ""))):
            raise ValueError(f"Falta la huella de la fila de {regla['nombre']}.")
        if ((regla.get("requiere_lista_manual") or regla.get("requiere_revision_manual"))
                and not regla.get("motivo_revision")):
            raise ValueError(f"Falta el motivo de revisión de {regla['nombre']}.")
        clave = regla["rango"], regla["nombre"].strip().casefold()
        if clave in reglas:
            raise ValueError(f"Taxón superior duplicado en el archivo de excepciones: {regla['nombre']}")
        reglas[clave] = regla
    return reglas


def fusionar_invasoras(taxones, filas, args, sesion, cache, revision, superiores, correcciones=None):
    """Añade invasoras y conserva géneros y familias para su revisión."""
    reglas = cargar_reglas_superiores(REGLAS_SUPERIORES)
    correcciones = correcciones or {}
    def avisar(fila, motivo, detalle, nombre_cat=""):
        revision.append({"id_taxon": "", "grupo": fila["grupo"], "nombre_excel": fila["actualizado"] or fila["nombre"],
                         "nombre_catalogo": nombre_cat, "categoria_excel": "INVASORA", "poblacion": fila["ambito"],
                         "motivo": motivo, "detalle": detalle})
    nuevos = 0
    for fila in filas:
        crudo = fila["nombre"]
        if re.search(r"\bspp\b|\b[Ff]amilia\s+[A-Z]", crudo):
            m = re.search(r"[Ff]amilia\s+([A-Z][a-z]+)", crudo)
            nombre, rango = (m.group(1), "familia") if m else (crudo.split()[0], "genero")
            exc = re.search(r"\((?:[Ee]xcepto|especies no europeas)[^)]*\)?|\[[Ee]xcepto[^\]]*\]|\[incluye[^\]]*\]", crudo)
            notas = [texto for texto in (exc.group(0) if exc else "", fila["obs"]) if texto]
            ambito = normalizar_ambito(fila["ambito"]) if fila["ambito"] else None
            superior = {"rango": rango, "nombre": nombre, "estatus": ["INVASORA"], "ambito": fila["ambito"] or None,
                        "ambito_normalizado": ambito, "texto_original": crudo, "nota": "\n".join(notas) or None}
            regla = reglas.get((rango, nombre.casefold()), {})
            contenido = json.dumps([crudo, fila["obs"], fila["ambito"]], ensure_ascii=False, separators=(",", ":"))
            if regla and hashlib.sha256(contenido.encode("utf-8")).hexdigest() != regla["sha256_fila"]:
                avisar(fila, "REGLA_SUPERIOR_DESACTUALIZADA",
                       "La fila cambió desde su revisión; no se aplican las excepciones curadas.", nombre)
                regla = {"requiere_revision_manual": True,
                         "motivo_revision": "La fila cambió desde la revisión de sus reglas."}
            for campo in ("excepciones", "generos_incluidos", "especies_incluidas",
                          "requiere_lista_manual", "requiere_revision_manual", "motivo_revision"):
                if campo in regla:
                    superior[campo] = regla[campo]
            superiores.append(superior)
            avisar(fila, "TAXON_SUPERIOR", f"{rango} {nombre}: queda en `taxones_superiores` para revisión.", nombre)
            if regla.get("requiere_lista_manual") or regla.get("requiere_revision_manual"):
                avisar(fila, "REQUIERE_REVISION_MANUAL", regla["motivo_revision"], nombre)
            if fila["ambito"] and ambito is None:
                avisar(fila, "AMBITO_NO_NORMALIZABLE",
                       "Ámbito no reconocido; requiere revisión y no se filtra por ámbito.", nombre)
            continue
        if fila["rango"] == "subespecie" or RE_INFRA.search(crudo):
            avisar(fila, "SUBESPECIE_INVASORA", "Omitida: marcaría toda la especie (p. ej. Sus scrofa var. domestica).",
                   binomio(crudo) or "")
            continue
        candidatos = [n for n in (fila["actualizado"], crudo) if binomio(n)]
        if not candidatos:
            avisar(fila, "NOMBRE_NO_BINOMIAL", "No se pudo extraer un binomio.")
            continue
        nombre, clave, gbif_pendiente = binomio(candidatos[0]), None, False
        nombre_original = nombre
        rango_discrepante = fila["rango"] in {"género", "familia"}
        if rango_discrepante:
            avisar(fila, "RANGO_DISCREPANTE", "El Excel lo rotula como género/familia pero es una especie; se incluye.", nombre)
        correccion = _correccion(correcciones, fila["actualizado"] or crudo)
        nombre, clave, gbif_pendiente, respuesta = _resolver_gbif(nombre, candidatos, correccion, sesion, cache)
        if gbif_pendiente:
            probados = [correccion["nombre_aceptado"]] if correccion and correccion.get("nombre_aceptado") else candidatos
            avisar(fila, "GBIF_SIN_COINCIDENCIA_EXACTA",
                   f"Probados: {probados}; matchType={respuesta.get('matchType')}, rank={respuesta.get('rank')}; "
                   "se deja solo el nombre.", nombre)
        reg = buscar_registro(taxones, nombre, clave)
        if reg is None:
            reg = taxones[nombre] = {"nombre_cientifico": nombre, "speciesKey": clave, "estatus": [],
                                     "nombre_comun": fila["comun"] or None, "grupo": fila["grupo"].upper() or None,
                                     "origen": "CEEEI"}
            nuevos += 1
        else:
            avisar(fila, "CONFLICTO_ESTATUS", f"Ya figuraba como {reg['estatus']} en LESRPE/CEEA; se añade INVASORA.", nombre)
            if reg["nombre_cientifico"].casefold() != nombre.casefold():
                nota = f"Clave GBIF compartida con invasora {nombre}; revisar equivalencia."
                anadir_nota(reg, nota)
                avisar(fila, "CLAVE_GBIF_COMPARTIDA", nota, reg["nombre_cientifico"])
        if clave and not reg.get("speciesKey"):
            reg["speciesKey"] = clave
        if "INVASORA" not in reg["estatus"]:
            reg["estatus"].append("INVASORA")
        if fila["ambito"]:
            reg["ambito_invasora"] = fila["ambito"]
            reg["ambito"] = normalizar_ambito(fila["ambito"])
            avisar(fila, "AMBITO_TERRITORIAL",
                   f"Invasora solo/excepto: {fila['ambito']}. El filtro es preliminar y requiere revisión.", nombre)
            if reg["ambito"] is None:
                avisar(fila, "AMBITO_NO_NORMALIZABLE",
                       "Ámbito no reconocido; requiere revisión y no se filtra por ámbito.", nombre)
        if fila["actualizado"] and binomio(fila["actualizado"]) != binomio(crudo):
            nota = f"BOE: {crudo} -> actualizado: {fila['actualizado']}; revisar equivalencia."
            anadir_nota(reg, nota)
            avisar(fila, "NOMBRE_ACTUALIZADO", nota, nombre)
        if rango_discrepante:
            anadir_nota(reg, "El Excel indica género o familia para una especie; revisar.")
        if gbif_pendiente:
            anadir_nota(reg, "Sin coincidencia exacta de especie en GBIF; revisar identificación.")
        if correccion:
            detalle = f"Corrección GBIF manual: {correccion['motivo']} Fuente: {correccion['fuente']}"
            anadir_nota(reg, detalle)
            avisar(fila, "CORRECCION_GBIF", detalle, nombre)
        if nombre.casefold() != nombre_original.casefold():
            nota = f"GBIF asigna {nombre} a invasora {nombre_original}; revisar equivalencia."
            anadir_nota(reg, nota)
            avisar(fila, "NOMBRE_GBIF_DISTINTO", nota, reg["nombre_cientifico"])
        if fila["obs"]:
            anadir_nota(reg, f"Observación del Excel de invasoras: {fila['obs']}")
            avisar(fila, "OBSERVACION_EXCEL", fila["obs"][:300], nombre)
    return nuevos


def _ambito_comparable(ambito):
    if ambito is None:
        return None
    return {campo: sorted(ambito[campo]) for campo in ("incluye", "excluye")}


def _datos_comparables(fila, rango):
    if rango == "especie":
        poblaciones = [
            {"poblacion": p["poblacion"], "estatus": p["estatus"], "ambito": _ambito_comparable(p.get("ambito"))}
            for p in fila.get("poblaciones", [])
        ]
        poblaciones.sort(key=lambda p: json.dumps(p, ensure_ascii=False, sort_keys=True))
        ambito = {"ambito_invasora": fila.get("ambito_invasora"), "poblaciones": poblaciones}
        if "ambito" in fila:
            ambito["ambito"] = _ambito_comparable(fila["ambito"])
    else:
        ambito = {"texto": fila.get("ambito"), "normalizado": _ambito_comparable(fila.get("ambito_normalizado"))}
    return {"estatus": sorted(set(fila["estatus"])), "ambito": ambito}


def comparar_catalogos(anterior, nuevo):
    def indexar(catalogo):
        indice = {}
        entradas = [("especie", fila) for fila in catalogo["especies"]]
        entradas.extend((fila["rango"], fila) for fila in catalogo.get("taxones_superiores", []))
        for rango, fila in entradas:
            nombre = fila.get("nombre_cientifico") if rango == "especie" else fila["nombre"]
            if isinstance(nombre, str) and nombre.strip():
                nombre = nombre.strip()
                identidad = ("nombre", nombre.casefold())
            elif rango == "especie" and fila.get("speciesKey") is not None:
                nombre = f"speciesKey:{fila['speciesKey']}"
                identidad = ("speciesKey", str(fila["speciesKey"]))
            else:
                raise ValueError(f"Taxón sin nombre ni speciesKey en {catalogo['version']}.")
            clave = (rango, *identidad)
            if clave in indice:
                raise ValueError(f"Taxón duplicado al comparar: {rango} {nombre}.")
            indice[clave] = (nombre, _datos_comparables(fila, rango))
        return indice

    antes, despues = indexar(anterior), indexar(nuevo)
    cambios = []
    for clave in sorted(antes.keys() | despues.keys()):
        previo, actual = antes.get(clave), despues.get(clave)
        nombre = (actual or previo)[0]
        if previo is None or actual is None:
            cambios.append({"tipo": "alta" if previo is None else "baja", "rango": clave[0], "nombre": nombre,
                            "anterior": previo[1] if previo else None, "nuevo": actual[1] if actual else None})
            continue
        for campo, tipo in (("estatus", "cambio_categoria"), ("ambito", "cambio_ambito")):
            if previo[1][campo] != actual[1][campo]:
                cambios.append({"tipo": tipo, "rango": clave[0], "nombre": nombre,
                                "anterior": previo[1][campo], "nuevo": actual[1][campo]})
    return {
        "version_anterior": anterior["version"], "version_nueva": nuevo["version"],
        "resumen": {tipo: sum(c["tipo"] == tipo for c in cambios)
                    for tipo in ("alta", "baja", "cambio_categoria", "cambio_ambito")},
        "cambios": cambios,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("excel")
    p.add_argument("--salida", default="catalogo_legal.json")
    p.add_argument("--revision", default="revision_catalogo.csv")
    p.add_argument("--gbif", action="store_true", help="resolver speciesKey con GBIF (requiere red)")
    p.add_argument("--cache", default=".cache_gbif_match.json")
    p.add_argument("--subespecies", choices=("omitir", "especie"), default="omitir")
    p.add_argument("--invasoras", help="Tabla_CEEEI_*.xlsx del MITECO (o TXT con un nombre científico por línea)")
    p.add_argument("--comparar", help="catálogo JSON anterior; guarda el informe junto a --salida")
    args = p.parse_args(argv)

    anterior = ruta_comparacion = None
    if args.comparar:
        ruta_comparacion = Path(args.salida).with_suffix(".comparacion.json")
        protegidas = [Path(args.comparar), Path(args.excel), Path(args.salida), Path(args.revision)]
        if args.invasoras:
            protegidas.append(Path(args.invasoras))
        if args.gbif:
            protegidas.append(Path(args.cache))
        rutas = [ruta.resolve() for ruta in protegidas]
        if rutas[0] in rutas[1:] or ruta_comparacion.resolve() in rutas:
            p.error("El catálogo anterior y el informe de comparación deben tener rutas distintas de las demás entradas y salidas.")
        try:
            anterior = cargar_catalogo(args.comparar)[0]
            comparar_catalogos(anterior, anterior)
        except (OSError, UnicodeError, ErrorCribado, ValueError) as error:
            p.error(f"No se puede comparar el catálogo anterior: {error}")

    correcciones = cargar_correcciones(CORRECCIONES_GBIF)
    categorias = cargar_categorias(CATEGORIAS_PENDIENTES)
    filas, meta = leer_excel(args.excel)
    sesion = cache = None
    if args.gbif:
        import requests
        sesion = requests.Session()
        sesion.headers["User-Agent"] = "biodiversidad-catalogo/1.0"
        ruta_cache = Path(args.cache)
        cache = json.loads(ruta_cache.read_text(encoding="utf-8")) if ruta_cache.exists() else {}
    try:
        taxones, revision = construir(filas, args, sesion, cache, correcciones, categorias)
        nuevas, superiores, meta_inv = 0, [], {}
        if args.invasoras:
            filas_inv, meta_inv = leer_invasoras(args.invasoras)
            if meta_inv.get("declarados") and meta_inv["declarados"] != len(filas_inv):
                print(f"AVISO: el Excel de invasoras declara {meta_inv['declarados']} taxones y se leyeron {len(filas_inv)}; "
                      "compara con el BOE.")
            nuevas = fusionar_invasoras(taxones, filas_inv, args, sesion, cache, revision, superiores, correcciones)
        correcciones_usadas = {limpiar(r["nombre_excel"]).casefold() for r in revision if r["motivo"] == "CORRECCION_GBIF"}
        categorias_usadas = {(r["id_taxon"], limpiar(r["nombre_excel"]).casefold(), limpiar(r["poblacion"]).casefold())
                            for r in revision if r["motivo"] == "CATEGORIA_CURADA"}
        for identidad, entrada in correcciones.items():
            if identidad not in correcciones_usadas:
                revision.append({"id_taxon": "", "grupo": "", "nombre_excel": entrada["nombre_excel"],
                                 "nombre_catalogo": "", "categoria_excel": "", "poblacion": "",
                                 "motivo": "CORRECCION_NO_UTILIZADA",
                                 "detalle": "Corrección no aplicada; comprobar el nombre y las tablas utilizadas."})
        for identidad, entrada in categorias.items():
            if identidad not in categorias_usadas:
                revision.append({"id_taxon": entrada["id_taxon"], "grupo": "", "nombre_excel": entrada["nombre_excel"],
                                 "nombre_catalogo": "", "categoria_excel": "", "poblacion": entrada["poblacion"],
                                 "motivo": "CATEGORIA_NO_UTILIZADA",
                                 "detalle": "Categoría curada no aplicada; comprobar la fila y la población."})
    finally:
        if cache is not None:
            Path(args.cache).write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")

    version = (f"LESRPE-CEEA {meta['fecha_listado'] or 'sin-fecha'}"
               + (" + CEEEI" if args.invasoras else "") + (" + GBIF" if args.gbif else ""))
    catalogo = {"version": version, "generado": date.today().isoformat(),
                "modo_cruce": "territorial_preliminar_v1",
                "fuente": "MITECO - Tabla LESRPE/CEEA", "ultima_norma_en_excel": meta["ultima_norma"],
                "aviso": "Catálogo de apoyo al cribado preliminar; requiere revisión experta y contraste con el BOE "
                         "y la normativa autonómica.",
                "especies": list(taxones.values())}
    if args.invasoras:
        catalogo["ultima_norma_ceeei_en_excel"] = meta_inv.get("ultima_norma")
        catalogo["taxones_superiores"] = superiores
    informe = comparar_catalogos(anterior, catalogo) if anterior is not None else None
    Path(args.salida).write_text(json.dumps(catalogo, ensure_ascii=False, indent=1), encoding="utf-8")
    campos = ["id_taxon", "grupo", "nombre_excel", "nombre_catalogo", "categoria_excel", "poblacion", "motivo", "detalle"]
    with open(args.revision, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(revision)
    motivos = {}
    for r in revision:
        motivos[r["motivo"]] = motivos.get(r["motivo"], 0) + 1
    con_clave = sum(1 for t in taxones.values() if t.get("speciesKey"))
    print(f"{version}: {len(taxones)} taxones en {args.salida} ({con_clave} con speciesKey, {nuevas} invasoras nuevas, {len(superiores)} géneros/familias aparte)")
    print(f"{len(revision)} avisos en {args.revision}: {motivos}")
    if informe is not None:
        texto = json.dumps(informe, ensure_ascii=False, indent=2)
        ruta_comparacion.write_text(texto + "\n", encoding="utf-8")
        print(f"Comparación guardada en {ruta_comparacion}:\n{texto}")


if __name__ == "__main__":
    main()

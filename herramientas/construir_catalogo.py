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
  * Taxones con población referida (p. ej. solo Canarias): el motor no distingue
    ámbito. Se incluyen y se anota `poblaciones`; todos pasan a revisión.
  * Filas sin categoría, descatalogadas o sin binomio se omiten y van a revisión.
    Los géneros y familias invasores se conservan para revisión en el cribado.
Este archivo es una ayuda de preparación, no una validación jurídica.
"""
import argparse
import csv
import json
import re
import sys
import time
from collections import OrderedDict
from datetime import date
from pathlib import Path

from openpyxl import load_workbook
from requests import RequestException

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


def construir(filas, args, sesion=None, cache=None):
    revision, taxones = [], OrderedDict()

    def avisar(fila, motivo, detalle, nombre_cat=""):
        revision.append({"id_taxon": fila["id"], "grupo": fila["grupo"] or "", "nombre_excel": fila["actualizado"],
                         "nombre_catalogo": nombre_cat, "categoria_excel": fila["categoria"],
                         "poblacion": fila["poblacion"], "motivo": motivo, "detalle": detalle})

    for fila in filas:
        cat = fila["categoria"].lower()
        if cat.startswith("desc"):
            avisar(fila, "DESCATALOGADA", "Taxón excluido del Listado/Catálogo; no se incluye.")
            continue
        estatus = CATEGORIAS.get(cat)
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
        clave, gbif_pendiente = None, False
        if sesion is not None:
            r = consultar_gbif(fila["actualizado"], cache, sesion)
            tipo, rango = r.get("matchType"), r.get("rank")
            if tipo == "EXACT" and rango == "SPECIES" and r.get("speciesKey"):
                clave, nombre = r["speciesKey"], r.get("canonicalName") or nombre
            elif tipo == "EXACT" and r.get("speciesKey") and subesp:
                clave = r["speciesKey"]
            else:
                gbif_pendiente = True
                avisar(fila, "GBIF_SIN_COINCIDENCIA_EXACTA",
                       f"matchType={tipo}, rank={rango}, canonico={r.get('canonicalName')}; se deja solo el nombre.", nombre)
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
        poblacion = {"poblacion": fila["poblacion"], "estatus": estatus}
        if fila["poblacion"] and poblacion not in reg["poblaciones"]:
            reg["poblaciones"].append(poblacion)
        if subesp:
            anadir_nota(reg, "Subespecie incluida a nivel de especie (sobreinclusión conservadora).")
            avisar(fila, "SUBESPECIE_A_NIVEL_ESPECIE", "Incluida con el binomio de la especie; revisar.", nombre)
        if rango_discrepante:
            anadir_nota(reg, "La norma lista una subespecie y el nombre actualizado es una especie; revisar.")
        if gbif_pendiente:
            anadir_nota(reg, "Sin coincidencia exacta de especie en GBIF; revisar identificación.")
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
                   "AMBITO_TERRITORIAL", "Protección limitada a una población/zona; el motor no filtra por ámbito.",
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


def fusionar_invasoras(taxones, filas, args, sesion, cache, revision, superiores):
    """Añade invasoras y conserva géneros y familias para su revisión."""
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
            superiores.append({"rango": rango, "nombre": nombre, "estatus": ["INVASORA"], "ambito": fila["ambito"] or None,
                               "texto_original": crudo, "nota": "\n".join(notas) or None})
            avisar(fila, "TAXON_SUPERIOR", f"{rango} {nombre}: queda en `taxones_superiores` para revisión.", nombre)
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
        if sesion is not None:
            for cand in candidatos:
                r = consultar_gbif(cand, cache, sesion)
                if r.get("matchType") == "EXACT" and r.get("rank") == "SPECIES" and r.get("speciesKey"):
                    clave, nombre = r["speciesKey"], r.get("canonicalName") or binomio(cand)
                    break
            else:
                gbif_pendiente = True
                avisar(fila, "GBIF_SIN_COINCIDENCIA_EXACTA", f"Probados: {candidatos}; se deja solo el nombre.", nombre)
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
            avisar(fila, "AMBITO_TERRITORIAL", f"Invasora solo/excepto: {fila['ambito']}. El motor no filtra por ámbito.", nombre)
        if fila["actualizado"] and binomio(fila["actualizado"]) != binomio(crudo):
            nota = f"BOE: {crudo} -> actualizado: {fila['actualizado']}; revisar equivalencia."
            anadir_nota(reg, nota)
            avisar(fila, "NOMBRE_ACTUALIZADO", nota, nombre)
        if rango_discrepante:
            anadir_nota(reg, "El Excel indica género o familia para una especie; revisar.")
        if gbif_pendiente:
            anadir_nota(reg, "Sin coincidencia exacta de especie en GBIF; revisar identificación.")
        if nombre.casefold() != nombre_original.casefold():
            nota = f"GBIF asigna {nombre} a invasora {nombre_original}; revisar equivalencia."
            anadir_nota(reg, nota)
            avisar(fila, "NOMBRE_GBIF_DISTINTO", nota, reg["nombre_cientifico"])
        if fila["obs"]:
            anadir_nota(reg, f"Observación del Excel de invasoras: {fila['obs']}")
            avisar(fila, "OBSERVACION_EXCEL", fila["obs"][:300], nombre)
    return nuevos


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("excel")
    p.add_argument("--salida", default="catalogo_legal.json")
    p.add_argument("--revision", default="revision_catalogo.csv")
    p.add_argument("--gbif", action="store_true", help="resolver speciesKey con GBIF (requiere red)")
    p.add_argument("--cache", default=".cache_gbif_match.json")
    p.add_argument("--subespecies", choices=("omitir", "especie"), default="omitir")
    p.add_argument("--invasoras", help="Tabla_CEEEI_*.xlsx del MITECO (o TXT con un nombre científico por línea)")
    args = p.parse_args(argv)

    filas, meta = leer_excel(args.excel)
    sesion = cache = None
    if args.gbif:
        import requests
        sesion = requests.Session()
        sesion.headers["User-Agent"] = "biodiversidad-catalogo/1.0"
        ruta_cache = Path(args.cache)
        cache = json.loads(ruta_cache.read_text(encoding="utf-8")) if ruta_cache.exists() else {}
    taxones, revision = construir(filas, args, sesion, cache)
    nuevas, superiores, meta_inv = 0, [], {}
    if args.invasoras:
        filas_inv, meta_inv = leer_invasoras(args.invasoras)
        if meta_inv.get("declarados") and meta_inv["declarados"] != len(filas_inv):
            print(f"AVISO: el Excel de invasoras declara {meta_inv['declarados']} taxones y se leyeron {len(filas_inv)}; "
                  "compara con el BOE.")
        nuevas = fusionar_invasoras(taxones, filas_inv, args, sesion, cache, revision, superiores)
    if cache is not None:
        Path(args.cache).write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")

    version = f"LESRPE-CEEA {meta['fecha_listado'] or 'sin-fecha'}" + (" + CEEEI" if args.invasoras else "")
    catalogo = {"version": version, "generado": date.today().isoformat(),
                "fuente": "MITECO - Tabla LESRPE/CEEA", "ultima_norma_en_excel": meta["ultima_norma"],
                "aviso": "Catálogo de apoyo al cribado preliminar; requiere revisión experta y contraste con el BOE "
                         "y la normativa autonómica.",
                "especies": list(taxones.values())}
    if args.invasoras:
        catalogo["ultima_norma_ceeei_en_excel"] = meta_inv.get("ultima_norma")
        catalogo["taxones_superiores"] = superiores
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


if __name__ == "__main__":
    main()

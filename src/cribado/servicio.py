"""Consulta catastral, cruce espacial y clasificación explícita del cribado."""

from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date
from pathlib import Path

from pyproj import CRS, Transformer
from shapely import transform
from shapely.geometry import MultiPolygon, Point, Polygon, mapping, shape
from shapely.validation import explain_validity

from cribado.ambito import REGIONES, region_de_punto
from cribado.reglas import validar_reglas_superior
from gbif_cliente import crear_sesion

WFS = "https://ovc.catastro.meh.es/INSPIRE/wfsCP.aspx"
GBIF = "https://api.gbif.org/v1/occurrence/search"
GML = "{http://www.opengis.net/gml/3.2}"
CP = "{http://inspire.ec.europa.eu/schemas/cp/4.0}"
LICENCIAS = {
    "CC0_1_0": ("creativecommons.org/publicdomain/zero/1.0", "CC0_1_0"),
    "CC_BY_4_0": ("creativecommons.org/licenses/by/4.0", "CC_BY_4_0"),
}
ESTATUS = {"EN_PELIGRO", "VULNERABLE", "LESRPE", "INVASORA"}
MODO_TERRITORIAL = "territorial_preliminar_v1"


class ErrorCribado(ValueError):
    """Error de entrada o de respuesta de un servicio externo."""


def _validar_estatus(estatus):
    if (not isinstance(estatus, list) or not estatus
            or not all(isinstance(valor, str) for valor in estatus)
            or not set(estatus) <= ESTATUS):
        raise ErrorCribado("Entrada de catálogo inválida o con estatus desconocido.")


def _validar_textos(fila, campos):
    if any(fila.get(campo) is not None and not isinstance(fila[campo], str) for campo in campos):
        raise ErrorCribado("Entrada de catálogo con texto inválido.")


def _validar_ambito(ambito):
    if ambito is None:
        return
    if not isinstance(ambito, dict) or set(ambito) != {"incluye", "excluye"}:
        raise ErrorCribado("Ámbito territorial del catálogo inválido.")
    for valores in ambito.values():
        if (not isinstance(valores, list) or not all(isinstance(valor, str) and valor in REGIONES for valor in valores)
                or len(valores) != len(set(valores))):
            raise ErrorCribado("Ámbito territorial del catálogo inválido.")
    if set(ambito["incluye"]) & set(ambito["excluye"]):
        raise ErrorCribado("Ámbito territorial del catálogo con regiones contradictorias.")


def parcela_catastro(referencia: str, sesion=None):
    referencia = referencia.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{14}(?:[A-Z0-9]{6})?", referencia):
        raise ErrorCribado("La referencia catastral debe tener 14 o 20 caracteres alfanuméricos.")
    http = sesion or crear_sesion()
    respuesta = http.get(WFS, params={
        "service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "STOREDQUERIE_ID": "GetParcel", "refcat": referencia[:14],
        "srsname": "EPSG::4326",
    }, timeout=20)
    respuesta.raise_for_status()
    raiz = ET.fromstring(respuesta.content)
    parcelas = raiz.findall(f".//{CP}CadastralParcel")
    if len(parcelas) != 1:
        raise ErrorCribado("Catastro no devolvió una parcela única; compruebe la referencia y el ámbito territorial.")
    poligonos = []
    for parche in parcelas[0].findall(f".//{GML}PolygonPatch"):
        def anillo(elemento):
            lista = elemento.find(f".//{GML}posList")
            if lista is None or not lista.text or lista.get("srsDimension", "2") != "2":
                raise ErrorCribado("Geometría GML de Catastro no admitida.")
            valores = [float(x) for x in lista.text.split()]
            if len(valores) < 8 or len(valores) % 2:
                raise ErrorCribado("Anillo GML inválido.")
            # EPSG:4326 en GML respeta el orden oficial latitud, longitud.
            return [(valores[i + 1], valores[i]) for i in range(0, len(valores), 2)]

        exterior = parche.find(f"{GML}exterior")
        if exterior is None:
            raise ErrorCribado("Polígono catastral sin anillo exterior.")
        poligonos.append(Polygon(anillo(exterior), [anillo(i) for i in parche.findall(f"{GML}interior")]))
    if not poligonos:
        raise ErrorCribado("Catastro no devolvió una geometría de parcela compatible.")
    return validar_parcela(poligonos[0] if len(poligonos) == 1 else MultiPolygon(poligonos))


def validar_parcela(geometria):
    if geometria.is_empty or geometria.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ErrorCribado("La parcela debe ser un Polygon o MultiPolygon no vacío.")
    if not geometria.is_valid:
        raise ErrorCribado(f"Geometría inválida: {explain_validity(geometria)}")
    oeste, sur, este, norte = geometria.bounds
    if not (-19 <= oeste <= este <= 5 and 27 <= sur <= norte <= 44.5):
        raise ErrorCribado("La geometría debe estar en EPSG:4326 y dentro del ámbito aproximado de España.")
    return geometria


def preparar_geometria(parcela, radio_m):
    validar_parcela(parcela)
    if radio_m not in (1000, 5000, 10000):
        raise ErrorCribado("El radio debe ser 1000, 5000 o 10000 metros.")
    centro = parcela.centroid
    zona = int((centro.x + 180) // 6) + 1
    # Canarias usa WGS84 UTM; ETRS89 es el datum oficial peninsular y balear.
    epsg = (32600 if centro.y < 30 else 25800) + zona
    crs = CRS.from_epsg(epsg)
    ida = Transformer.from_crs(4326, crs, always_xy=True).transform
    vuelta = Transformer.from_crs(crs, 4326, always_xy=True).transform
    metrica = transform(parcela, ida, interleaved=False)
    return metrica, transform(metrica.buffer(radio_m, quad_segs=32), vuelta, interleaved=False), ida, epsg


def cargar_catalogo(ruta):
    try:
        with Path(ruta).open(encoding="utf-8") as archivo:
            catalogo = json.load(archivo)
    except json.JSONDecodeError as error:
        raise ErrorCribado(f"El catálogo legal no es JSON válido: {error}") from error
    if not isinstance(catalogo, dict) or not catalogo.get("version") or not isinstance(catalogo.get("especies"), list):
        raise ErrorCribado("Catálogo legal inválido: se requieren version y especies.")
    if "modo_cruce" in catalogo and catalogo["modo_cruce"] != MODO_TERRITORIAL:
        raise ErrorCribado("Modo de cruce del catálogo desconocido.")
    claves, nombres = {}, {}
    for fila in catalogo["especies"]:
        if not isinstance(fila, dict):
            raise ErrorCribado("Entrada de catálogo inválida.")
        _validar_estatus(fila.get("estatus"))
        _validar_textos(fila, ("ambito_invasora", "nota", "origen", "nombre_comun", "grupo"))
        _validar_ambito(fila.get("ambito"))
        if fila.get("taxon_id_mite") is not None and not isinstance(fila["taxon_id_mite"], (str, int)):
            raise ErrorCribado("Identificador MITECO del catálogo inválido.")
        poblaciones = fila.get("poblaciones", [])
        if not isinstance(poblaciones, list):
            raise ErrorCribado("Poblaciones del catálogo inválidas.")
        for poblacion in poblaciones:
            if (not isinstance(poblacion, dict) or not isinstance(poblacion.get("poblacion"), str)
                    or not poblacion["poblacion"].strip()
                    or poblacion.get("estatus") not in fila["estatus"]):
                raise ErrorCribado("Población del catálogo inválida.")
            _validar_ambito(poblacion.get("ambito"))
        clave, nombre = fila.get("speciesKey"), fila.get("nombre_cientifico")
        if clave is None and not nombre:
            raise ErrorCribado("Cada entrada legal necesita speciesKey o nombre_cientifico.")
        for indice, valor in ((claves, str(clave) if clave is not None else None),
                              (nombres, nombre.strip().casefold() if isinstance(nombre, str) else None)):
            if valor:
                if valor in indice:
                    raise ErrorCribado(f"Taxón duplicado en el catálogo: {valor}")
                indice[valor] = fila
    superiores = catalogo.get("taxones_superiores", [])
    if not isinstance(superiores, list):
        raise ErrorCribado("Taxones superiores del catálogo inválidos.")
    for fila in superiores:
        if (not isinstance(fila, dict) or fila.get("rango") not in ("genero", "familia")
                or not isinstance(fila.get("nombre"), str) or not fila["nombre"].strip()):
            raise ErrorCribado("Taxón superior del catálogo inválido.")
        _validar_estatus(fila.get("estatus"))
        _validar_textos(fila, ("ambito", "nota", "texto_original"))
        _validar_ambito(fila.get("ambito_normalizado"))
        try:
            validar_reglas_superior(fila)
        except ValueError as error:
            raise ErrorCribado(f"Reglas de taxón superior inválidas: {error}") from error
    return catalogo, claves, nombres


def _prioridad(estatus, pendientes):
    return ("critica" if set(estatus) & {"EN_PELIGRO", "VULNERABLE"}
            else "protegida" if "LESRPE" in estatus
            else "invasora" if "INVASORA" in estatus
            else "revision" if pendientes else "general")


def _coincidencias_legales(fila, entrada, superiores):
    coincidencias = []
    if entrada:
        grupos = {}
        for estatus in entrada["estatus"]:
            motivos = []
            if entrada.get("nota"):
                motivos.append("Nota del catálogo: requiere revisión.")
            if estatus != "INVASORA" and entrada.get("poblaciones"):
                motivos.append("Población o ámbito territorial sin verificar.")
            if estatus == "INVASORA" and (entrada.get("ambito_invasora") or "ambito" in entrada):
                motivos.append("Ámbito invasor sin verificar.")
            if estatus != "INVASORA" and "ambito" in entrada and not entrada.get("ambito_invasora"):
                motivos.append("Ámbito territorial sin verificar.")
            grupos.setdefault(tuple(motivos), []).append(estatus)
        for motivos, estatus in grupos.items():
            coincidencias.append({
                "rango": "especie", "nombre": entrada.get("nombre_cientifico") or fila.get("species"),
                "estatus": estatus, "estado": "pendiente_revision" if motivos else "aplicada",
                "motivos": list(motivos),
                "poblaciones": entrada.get("poblaciones", []) if any(e != "INVASORA" for e in estatus) else [],
                "ambito": entrada.get("ambito_invasora") if "INVASORA" in estatus else None,
                "ambito_normalizado": entrada.get("ambito") if (
                    "INVASORA" in estatus or not entrada.get("ambito_invasora")) else None,
                "nota": entrada.get("nota"),
                "origen": entrada.get("origen"), "taxon_id_mite": entrada.get("taxon_id_mite"),
                "nombre_comun_catalogo": entrada.get("nombre_comun"), "grupo_catalogo": entrada.get("grupo"),
            })
    for campo, rango in (("genus", "genero"), ("family", "familia")):
        nombre = fila.get(campo)
        if not isinstance(nombre, str):
            continue
        for superior in superiores.get((rango, nombre.strip().casefold()), []):
            coincidencias.append({
                "rango": rango, "nombre": superior["nombre"], "estatus": superior["estatus"],
                "estado": "pendiente_revision",
                "motivos": ["Taxón superior: revisar taxonomía, ámbito y posibles excepciones."],
                "ambito": superior.get("ambito"), "nota": superior.get("nota"),
                "ambito_normalizado": superior.get("ambito_normalizado"),
                "texto_original": superior.get("texto_original"),
            })
    return coincidencias


def _resumir_coincidencias(coincidencias):
    aplicados, pendientes = [], []
    for coincidencia in coincidencias:
        if coincidencia["estado"] not in ("aplicada", "pendiente_revision"):
            continue
        destino = aplicados if coincidencia["estado"] == "aplicada" else pendientes
        for estatus in coincidencia["estatus"]:
            if estatus not in destino:
                destino.append(estatus)
    return aplicados, pendientes


def _estado_ambito(ambito, region):
    if ambito is None:
        return "desconocido"
    if not ambito["incluye"] and not ambito["excluye"]:
        return "dentro"
    if region is None:
        return "desconocido"
    return ("dentro" if (not ambito["incluye"] or region in ambito["incluye"])
            and region not in ambito["excluye"] else "fuera")


def _es_subespecie(fila):
    if str(fila.get("taxonRank") or "").upper() in {"SUBSPECIES", "VARIETY", "FORM"}:
        return True
    if fila.get("infraspecificEpithet"):
        return True
    nombre = fila.get("scientificName")
    return isinstance(nombre, str) and bool(re.match(
        r"^[A-Z][\w-]+\s+[a-zà-ÿ][\w-]+\s+(?:(?:subsp|ssp|var|nothosubsp)\.\s*)?[a-zà-ÿ][\w-]+(?:\s|$)",
        nombre,
    ))


def _nombre_especie(fila):
    nombre = fila.get("species")
    if not isinstance(nombre, str):
        return None
    nombre = re.sub(r"\s+", " ", nombre.strip())
    return nombre.casefold() if re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ-]+ [A-Za-zÀ-ÖØ-öø-ÿ-]+", nombre) else None


def _region_para_cruce(lon, lat, incertidumbre):
    region = region_de_punto(lon, lat)
    if region is None:
        return None
    latitud = incertidumbre / 110000
    longitud = latitud / math.cos(math.radians(lat))
    for dx in (-longitud, longitud):
        for dy in (-latitud, latitud):
            if region_de_punto(lon + dx, lat + dy) != region:
                return None
    return region


def _coincidencias_territoriales(fila, entrada, superiores, region):
    subespecie = _es_subespecie(fila)
    if entrada:
        coincidencias = []
        poblaciones = entrada.get("poblaciones", [])
        estados_poblaciones = [_estado_ambito(p.get("ambito"), region) for p in poblaciones]
        sin_poblacion_aplicable = bool(poblaciones) and all(e == "fuera" for e in estados_poblaciones)
        for estatus in entrada["estatus"]:
            copia = {**entrada, "estatus": [estatus]}
            coincidencia = _coincidencias_legales(fila, copia, {})[0]
            coincidencia.update({"via_catalogo": "especie", "estado": "aplicada", "motivos": []})
            estado_territorial = "dentro"
            if estatus != "INVASORA" and poblaciones:
                propias = [p for p in poblaciones if p["estatus"] == estatus]
                estados = [_estado_ambito(p.get("ambito"), region) for p in propias]
                if sin_poblacion_aplicable or not propias:
                    estado_territorial = "desconocido"
                elif "dentro" in estados:
                    estado_territorial = "dentro"
                elif "desconocido" in estados:
                    estado_territorial = "desconocido"
                else:
                    estado_territorial = "fuera"
                coincidencia["poblaciones"] = propias
            elif ((estatus == "INVASORA" and (entrada.get("ambito_invasora") or "ambito" in entrada))
                  or (estatus != "INVASORA" and "ambito" in entrada and not entrada.get("ambito_invasora"))):
                estado_territorial = _estado_ambito(entrada.get("ambito"), region)
            if entrada.get("nota"):
                coincidencia["motivos"].append("Nota del catálogo: requiere revisión.")
            if subespecie:
                coincidencia["motivos"].append("Cita de subespecie: revisar su correspondencia con el catálogo.")
            if estado_territorial == "desconocido":
                coincidencia["motivos"].append("Ámbito o población sin resolver para la región aproximada.")
            if coincidencia["motivos"]:
                coincidencia["estado"] = "pendiente_revision"
            elif estado_territorial == "fuera":
                coincidencia["estado"] = "fuera_ambito"
                coincidencia["motivos"].append("Fuera del ámbito según la región aproximada.")
            coincidencia["region_aproximada"] = region
            coincidencias.append(coincidencia)
        return coincidencias

    nombre = _nombre_especie(fila)
    genero = str(fila.get("genus") or "").strip().casefold()
    familia = str(fila.get("family") or "").strip().casefold()
    candidatos = []
    for superior in superiores:
        identidad = superior["nombre"].strip().casefold()
        if ((superior["rango"] == "genero" and identidad == genero)
                or (superior["rango"] == "familia" and identidad == familia)
                or genero in {v.casefold() for v in superior.get("generos_incluidos", [])}
                or nombre in {v.casefold() for v in superior.get("especies_incluidas", [])}):
            candidatos.append(superior)
    coincidencias = []
    for superior in candidatos:
        via = f"{superior['rango']}:{superior['nombre']}"
        motivos = []
        estado = "aplicada"
        excepciones = {e.casefold() for e in superior.get("excepciones", [])}
        if not nombre:
            motivos.append("Nombre de especie insuficiente para comprobar el taxón y sus excepciones.")
        if subespecie:
            motivos.append("Cita de subespecie: revisar su correspondencia con el catálogo.")
        if superior.get("nota"):
            motivos.append("Taxón superior con nota: revisar taxonomía y excepciones.")
        if (superior["rango"] == "familia" and familia
                and familia != superior["nombre"].strip().casefold()):
            motivos.append("El género incluido no coincide con la familia asignada por GBIF.")
        if superior.get("requiere_lista_manual") or superior.get("requiere_revision_manual"):
            motivos.append(superior.get("motivo_revision") or "Requiere revisión manual.")
        tiene_ambito = bool(superior.get("ambito")) or superior.get("ambito_normalizado") is not None
        estado_territorial = _estado_ambito(superior.get("ambito_normalizado"), region) if tiene_ambito else "dentro"
        if estado_territorial == "desconocido":
            motivos.append("Ámbito sin resolver para la región aproximada.")
        if nombre in excepciones and not subespecie:
            estado = "excepcion"
            motivos = ["Especie excluida de este taxón superior."]
        elif motivos:
            estado = "pendiente_revision"
        elif estado_territorial == "fuera":
            estado = "fuera_ambito"
            motivos = ["Fuera del ámbito según la región aproximada."]
        coincidencias.append({
            "rango": superior["rango"], "nombre": superior["nombre"], "estatus": superior["estatus"],
            "estado": estado, "motivos": motivos, "ambito": superior.get("ambito"),
            "ambito_normalizado": superior.get("ambito_normalizado"), "nota": superior.get("nota"),
            "texto_original": superior.get("texto_original"), "via_catalogo": via,
            "region_aproximada": region,
        })
    return coincidencias


def _trazabilidad(coincidencias):
    vias = list(dict.fromkeys(c["via_catalogo"] for c in coincidencias if c.get("via_catalogo")))
    fuera = list(dict.fromkeys(e for c in coincidencias if c["estado"] == "fuera_ambito" for e in c["estatus"]))
    regiones = list(dict.fromkeys(c["region_aproximada"] for c in coincidencias
                                 if c.get("region_aproximada") and (
                                     c.get("ambito_normalizado") is not None or c.get("poblaciones"))))
    return {"via_catalogo": vias[0] if vias else None, "vias_catalogo": vias,
            "ambito_aplicado": regiones[0] if len(regiones) == 1 else None,
            "ambitos_aplicados": regiones, "estatus_fuera_ambito": fuera}


def _licencia_exacta(valor, codigo):
    valor = str(valor or "").lower().rstrip("/")
    url, literal = LICENCIAS[codigo]
    return valor == literal.lower() or valor in {
        f"http://{url}", f"https://{url}", f"http://{url}/legalcode", f"https://{url}/legalcode"
    }


def consultar_gbif(buffer, anios=15, sesion=None):
    if not 1 <= anios <= 100:
        raise ErrorCribado("El periodo debe estar entre 1 y 100 años.")
    http = sesion or crear_sesion()
    minx, miny, maxx, maxy = buffer.bounds
    bbox = f"POLYGON(({minx} {miny},{maxx} {miny},{maxx} {maxy},{minx} {maxy},{minx} {miny}))"
    inicio = date.today().year - anios + 1
    encontrados = {}
    for licencia in LICENCIAS:
        offset = 0
        while True:
            respuesta = http.get(GBIF, params={
                "country": "ES", "hasCoordinate": "true", "hasGeospatialIssue": "false",
                "license": licencia, "coordinateUncertaintyInMeters": "0,1000",
                "year": f"{inicio},{date.today().year}", "geometry": bbox,
                "limit": 300, "offset": offset,
            }, timeout=25)
            respuesta.raise_for_status()
            pagina = respuesta.json()
            filas = pagina.get("results")
            if not isinstance(filas, list):
                raise ErrorCribado("Respuesta de GBIF sin lista de resultados.")
            for fila in filas:
                try:
                    lon, lat = float(fila["decimalLongitude"]), float(fila["decimalLatitude"])
                    incertidumbre = float(fila["coordinateUncertaintyInMeters"])
                    anio = int(fila["year"])
                except (KeyError, TypeError, ValueError):
                    continue
                if (not all(math.isfinite(x) for x in (lon, lat, incertidumbre))
                    or not 0 <= incertidumbre <= 1000 or not inicio <= anio <= date.today().year
                    or not _licencia_exacta(fila.get("license"), licencia)
                    or not buffer.covers(Point(lon, lat))):
                    continue
                clave = fila.get("key")
                if clave is None:
                    raise ErrorCribado("GBIF devolvió una ocurrencia sin identificador.")
                encontrados[str(clave)] = fila
            if pagina.get("endOfRecords") is True:
                break
            if not filas:
                raise ErrorCribado("GBIF devolvió una página vacía antes del final.")
            offset += len(filas)
            if offset >= 100000:
                raise ErrorCribado("La búsqueda supera el límite de paginación de GBIF; se necesita una descarga asíncrona.")
    return list(encontrados.values())


def cribar(parcela, radio_m, ruta_catalogo, anios=15, sesion=None):
    catalogo, claves, nombres = cargar_catalogo(ruta_catalogo)
    territorial = catalogo.get("modo_cruce") == MODO_TERRITORIAL
    catalogo_ampliado = ("taxones_superiores" in catalogo or any(
        any(campo in especie for campo in ("poblaciones", "ambito_invasora", "ambito", "nota"))
        for especie in catalogo["especies"]
    ))
    superiores = defaultdict(list)
    for superior in catalogo.get("taxones_superiores", []):
        superiores[(superior["rango"], superior["nombre"].strip().casefold())].append(superior)
    campos_taxonomicos = {campo for campo, rango in (("genus", "genero"), ("family", "familia"))
                          if any(clave[0] == rango for clave in superiores)}
    metrica, buffer, ida, epsg = preparar_geometria(parcela, radio_m)
    filas = consultar_gbif(buffer, anios, sesion)
    grupos = defaultdict(list)
    puntos = []
    sin_nombre = 0
    for fila in filas:
        nombre = fila.get("species") or fila.get("scientificName")
        if not nombre:
            sin_nombre += 1
            continue
        clave = fila.get("speciesKey")
        entrada = claves.get(str(clave)) if clave is not None else None
        entrada = entrada or nombres.get(str(nombre).strip().casefold())
        punto = Point(float(fila["decimalLongitude"]), float(fila["decimalLatitude"]))
        region = region_de_punto(punto.x, punto.y)
        region_cruce = _region_para_cruce(punto.x, punto.y, float(fila["coordinateUncertaintyInMeters"]))
        coincidencias = (_coincidencias_territoriales(fila, entrada, catalogo.get("taxones_superiores", []), region_cruce)
                         if territorial else _coincidencias_legales(fila, entrada, superiores))
        estatus, pendientes = _resumir_coincidencias(coincidencias)
        incompleta = any(not isinstance(fila.get(campo), str) or not fila[campo].strip()
                         for campo in campos_taxonomicos)
        distancia = transform(punto, ida, interleaved=False).distance(metrica)
        propiedades = {**fila, "region_aproximada": region,
                       "estatus_legal": estatus, "estatus_pendiente": pendientes,
                       "coincidencias_legales": coincidencias, "taxonomia_incompleta": incompleta,
                       "prioridad": _prioridad(estatus, pendientes), "distancia_m": distancia,
                       "url_gbif": f"https://www.gbif.org/occurrence/{fila['key']}"}
        if territorial:
            propiedades.update(_trazabilidad(coincidencias))
        puntos.append({"type": "Feature", "geometry": mapping(punto), "properties": propiedades})
        grupos[("key", str(clave)) if clave is not None else ("nombre", str(nombre).casefold())].append(propiedades)
    resumen = []
    for registros in grupos.values():
        incertidumbres = [float(r["coordinateUncertaintyInMeters"]) for r in registros]
        fechas = [str(r.get("eventDate") or r["year"]) for r in registros]
        primero = registros[0]
        coincidencias = []
        for registro in registros if catalogo_ampliado else registros[:1]:
            for coincidencia in registro["coincidencias_legales"]:
                if coincidencia not in coincidencias:
                    coincidencias.append(coincidencia)
        estatus, pendientes = _resumir_coincidencias(coincidencias)
        especie = {
            "nombre_cientifico": primero.get("species") or primero["scientificName"],
            "speciesKey": primero.get("speciesKey"),
            "nombre_comun": primero.get("vernacularName"), "grupo": primero.get("class"),
            "estatus_legal": estatus, "estatus_pendiente": pendientes,
            "coincidencias_legales": coincidencias, "prioridad": _prioridad(estatus, pendientes),
            "taxonomia_incompleta": any(r["taxonomia_incompleta"] for r in registros),
            "registros": len(registros), "distancia_minima_m": min(r["distancia_m"] for r in registros),
            "ultima_observacion": max(fechas), "incertidumbre_media_m": sum(incertidumbres) / len(incertidumbres),
            "incertidumbre_minima_m": min(incertidumbres),
        }
        if territorial:
            especie.update(_trazabilidad(coincidencias))
        resumen.append(especie)
    resumen.sort(key=lambda r: r["distancia_minima_m"])
    centro = transform(metrica.centroid, Transformer.from_crs(epsg, 4326, always_xy=True).transform,
                       interleaved=False)
    return {
        "parcela": mapping(parcela), "buffer": mapping(buffer),
        "ocurrencias": {"type": "FeatureCollection", "features": puntos},
        "especies": resumen, "superficie_m2": metrica.area, "centroide": mapping(centro),
        "radio_m": radio_m, "epsg_metrico": epsg, "periodo_anios": anios,
        "catalogo_version": catalogo["version"],
        "catalogo_metadata": {campo: catalogo[campo] for campo in (
            "generado", "fuente", "ultima_norma_en_excel", "ultima_norma_ceeei_en_excel", "aviso"
        ) if campo in catalogo},
        "registros_sin_nombre": sin_nombre,
        "registros_taxonomia_incompleta": sum(p["properties"]["taxonomia_incompleta"] for p in puntos),
    }


def parcela_geojson(objeto):
    if objeto.get("type") == "Feature":
        objeto = objeto.get("geometry")
    if not isinstance(objeto, dict):
        raise ErrorCribado("GeoJSON sin geometría.")
    try:
        return validar_parcela(shape(objeto))
    except (KeyError, TypeError, ValueError) as error:
        raise ErrorCribado(f"GeoJSON inválido: {error}") from error

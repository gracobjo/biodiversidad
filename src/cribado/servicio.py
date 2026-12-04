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


class ErrorCribado(ValueError):
    """Error de entrada o de respuesta de un servicio externo."""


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
    claves, nombres = {}, {}
    for fila in catalogo["especies"]:
        if (not isinstance(fila, dict) or not isinstance(fila.get("estatus"), list)
                or not fila["estatus"] or not all(isinstance(valor, str) for valor in fila["estatus"])
                or not set(fila["estatus"]) <= ESTATUS):
            raise ErrorCribado("Entrada de catálogo inválida o con estatus desconocido.")
        clave, nombre = fila.get("speciesKey"), fila.get("nombre_cientifico")
        if clave is None and not nombre:
            raise ErrorCribado("Cada entrada legal necesita speciesKey o nombre_cientifico.")
        for indice, valor in ((claves, str(clave) if clave is not None else None),
                              (nombres, nombre.strip().casefold() if isinstance(nombre, str) else None)):
            if valor:
                if valor in indice:
                    raise ErrorCribado(f"Taxón duplicado en el catálogo: {valor}")
                indice[valor] = fila
    return catalogo, claves, nombres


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
        estatus = entrada["estatus"] if entrada else []
        prioridad = ("critica" if set(estatus) & {"EN_PELIGRO", "VULNERABLE"}
                     else "protegida" if "LESRPE" in estatus
                     else "invasora" if "INVASORA" in estatus else "general")
        punto = Point(float(fila["decimalLongitude"]), float(fila["decimalLatitude"]))
        distancia = transform(punto, ida, interleaved=False).distance(metrica)
        propiedades = {**fila, "estatus_legal": estatus, "prioridad": prioridad, "distancia_m": distancia,
                       "url_gbif": f"https://www.gbif.org/occurrence/{fila['key']}"}
        puntos.append({"type": "Feature", "geometry": mapping(punto), "properties": propiedades})
        grupos[("key", str(clave)) if clave is not None else ("nombre", str(nombre).casefold())].append(propiedades)
    resumen = []
    for registros in grupos.values():
        incertidumbres = [float(r["coordinateUncertaintyInMeters"]) for r in registros]
        fechas = [str(r.get("eventDate") or r["year"]) for r in registros]
        primero = registros[0]
        resumen.append({
            "nombre_cientifico": primero.get("species") or primero["scientificName"],
            "speciesKey": primero.get("speciesKey"),
            "nombre_comun": primero.get("vernacularName"), "grupo": primero.get("class"),
            "estatus_legal": primero["estatus_legal"], "prioridad": primero["prioridad"],
            "registros": len(registros), "distancia_minima_m": min(r["distancia_m"] for r in registros),
            "ultima_observacion": max(fechas), "incertidumbre_media_m": sum(incertidumbres) / len(incertidumbres),
            "incertidumbre_minima_m": min(incertidumbres),
        })
    resumen.sort(key=lambda r: r["distancia_minima_m"])
    centro = transform(metrica.centroid, Transformer.from_crs(epsg, 4326, always_xy=True).transform,
                       interleaved=False)
    return {
        "parcela": mapping(parcela), "buffer": mapping(buffer),
        "ocurrencias": {"type": "FeatureCollection", "features": puntos},
        "especies": resumen, "superficie_m2": metrica.area, "centroide": mapping(centro),
        "radio_m": radio_m, "epsg_metrico": epsg, "periodo_anios": anios,
        "catalogo_version": catalogo["version"], "registros_sin_nombre": sin_nombre,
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

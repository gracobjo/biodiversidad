"""Lectura acotada de archivos vectoriales subidos por el usuario."""

import json
import re
import struct
import zipfile
from io import BytesIO
from pathlib import Path, PurePosixPath

import shapefile
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from pyproj import CRS, Transformer
from pyproj.exceptions import CRSError
from shapely import transform
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union

from cribado.servicio import ErrorCribado, validar_parcela

MAX_ARCHIVO = 20 * 1024 * 1024
MAX_DESCOMPRIMIDO = 100 * 1024 * 1024
MAX_GEOMETRIAS = 10000
KML = "{http://www.opengis.net/kml/2.2}"


def _unir(geometrias):
    if not geometrias or len(geometrias) > MAX_GEOMETRIAS:
        raise ErrorCribado("El archivo debe contener entre 1 y 10000 polígonos.")
    if any(g.is_empty or g.geom_type not in {"Polygon", "MultiPolygon"} or not g.is_valid for g in geometrias):
        raise ErrorCribado("Todas las geometrías deben ser polígonos válidos y no vacíos.")
    return validar_parcela(unary_union(geometrias))


def _geojson(datos):
    try:
        objeto = json.loads(datos.decode("utf-8-sig"))
        if not isinstance(objeto, dict):
            raise ErrorCribado("El GeoJSON debe ser un objeto.")
        if objeto.get("crs") is not None:
            raise ErrorCribado("El GeoJSON debe estar en EPSG:4326 sin campo CRS heredado.")
        if objeto.get("type") == "FeatureCollection":
            features = objeto.get("features")
            if not isinstance(features, list):
                raise ErrorCribado("FeatureCollection sin lista de features.")
            objetos = [f.get("geometry") if isinstance(f, dict) else None for f in features]
        else:
            objetos = [objeto.get("geometry") if objeto.get("type") == "Feature" else objeto]
        if any(g is None for g in objetos):
            raise ErrorCribado("El GeoJSON contiene geometrías vacías.")
        return _unir([shape(g) for g in objetos])
    except (UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        if isinstance(error, ErrorCribado):
            raise
        raise ErrorCribado(f"GeoJSON inválido: {error}") from error


def _kml(datos):
    try:
        raiz = ElementTree.fromstring(datos)
        if raiz.tag != f"{KML}kml" or raiz.findall(f".//{KML}NetworkLink"):
            raise ErrorCribado("KML inválido o con enlaces remotos no admitidos.")
        if any(e.tag.rsplit("}", 1)[-1] in {"Point", "LineString", "Model", "Track", "MultiTrack"}
               for e in raiz.iter()):
            raise ErrorCribado("El KML debe contener exclusivamente polígonos.")
        poligonos = []
        for poligono in raiz.findall(f".//{KML}Polygon"):
            def anillo(ruta):
                coordenadas = ruta.find(f".//{KML}coordinates")
                if coordenadas is None or not coordenadas.text:
                    raise ErrorCribado("Anillo KML sin coordenadas.")
                pares = [c.split(",") for c in coordenadas.text.split()]
                if any(len(p) < 2 for p in pares):
                    raise ErrorCribado("Coordenadas KML inválidas.")
                return [(float(p[0]), float(p[1])) for p in pares]
            exterior = poligono.find(f"{KML}outerBoundaryIs")
            if exterior is None:
                raise ErrorCribado("Polígono KML sin exterior.")
            poligonos.append(Polygon(anillo(exterior), [anillo(i) for i in poligono.findall(f"{KML}innerBoundaryIs")]))
        return _unir(poligonos)
    except (ElementTree.ParseError, DefusedXmlException, ValueError) as error:
        if isinstance(error, ErrorCribado):
            raise
        raise ErrorCribado(f"KML inválido: {error}") from error


def _shapefile(datos):
    try:
        with zipfile.ZipFile(BytesIO(datos)) as archivo:
            infos = archivo.infolist()
            if len(infos) > 100 or sum(i.file_size for i in infos) > MAX_DESCOMPRIMIDO:
                raise ErrorCribado("ZIP demasiado grande o con demasiados archivos.")
            componentes = {}
            for info in infos:
                nombre = info.filename.replace("\\", "/")
                ruta = PurePosixPath(nombre)
                if ruta.is_absolute() or ".." in ruta.parts or re.match(r"^[A-Za-z]:", nombre):
                    raise ErrorCribado("El ZIP contiene rutas inseguras.")
                if info.is_dir():
                    continue
                extension = ruta.suffix.lower()
                if extension in {".shp", ".shx", ".dbf", ".prj"}:
                    clave = (str(ruta.parent).casefold(), ruta.stem.casefold())
                    if (clave, extension) in componentes:
                        raise ErrorCribado("El ZIP contiene componentes duplicados.")
                    componentes[(clave, extension)] = info
            conjuntos = {clave for clave, extension in componentes if extension == ".shp"}
            if len(conjuntos) != 1:
                raise ErrorCribado("El ZIP debe contener exactamente un shapefile.")
            clave = conjuntos.pop()
            if any((clave, ext) not in componentes for ext in (".shp", ".shx", ".dbf", ".prj")):
                raise ErrorCribado("El shapefile requiere archivos .shp, .shx, .dbf y .prj.")
            archivos = {ext: archivo.read(componentes[(clave, ext)]) for ext in (".shp", ".shx", ".dbf", ".prj")}
            crs = CRS.from_wkt(archivos[".prj"].decode("utf-8-sig"))
            proyectar = Transformer.from_crs(crs, 4326, always_xy=True).transform
            with shapefile.Reader(shp=BytesIO(archivos[".shp"]), shx=BytesIO(archivos[".shx"]),
                                  dbf=BytesIO(archivos[".dbf"])) as fuente:
                geometrias = []
                for geometria in fuente.iterShapes():
                    geometrias.append(transform(shape(geometria.__geo_interface__), proyectar, interleaved=False))
                    if len(geometrias) > MAX_GEOMETRIAS:
                        raise ErrorCribado("Demasiadas geometrías en el shapefile.")
                return _unir(geometrias)
    except (zipfile.BadZipFile, RuntimeError, shapefile.ShapefileException, CRSError,
            UnicodeError, EOFError, struct.error, ValueError, TypeError, OverflowError) as error:
        if isinstance(error, ErrorCribado):
            raise
        raise ErrorCribado(f"Shapefile inválido: {error}") from error


def leer_archivo(nombre, datos):
    if not datos or len(datos) > MAX_ARCHIVO:
        raise ErrorCribado("El archivo debe tener entre 1 byte y 20 MiB.")
    extension = Path(nombre).suffix.lower()
    if extension == ".geojson":
        return _geojson(datos)
    if extension == ".kml":
        return _kml(datos)
    if extension == ".zip":
        return _shapefile(datos)
    raise ErrorCribado("Formato no admitido. Use .geojson, .kml o .zip.")

import json
import zipfile
from io import BytesIO

import pytest
import shapefile
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pyproj import CRS, Transformer
from shapely.geometry import Point

from cribado.api import app
from cribado.archivos import leer_archivo
from cribado.servicio import ErrorCribado


def resultado():
    return {
        "referencia_catastral": None, "superficie_m2": 100.0, "radio_m": 1000,
        "centroide": {"type": "Point", "coordinates": [-3.0, 40.0]},
        "periodo_anios": 15, "catalogo_version": "test",
        "especies": [{
            "nombre_cientifico": "=HYPERLINK(\"malicioso\")", "estatus_legal": ["VULNERABLE"],
            "registros": 2, "distancia_minima_m": 10.0, "ultima_observacion": "2025-01-01",
            "incertidumbre_minima_m": 20.0,
        }],
        "ocurrencias": {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-3.0, 40.0]},
             "properties": {"datasetKey": "dataset-1", "license": "CC_BY_4_0",
                            "eventDate": "2025-01-01", "url_gbif": "https://www.gbif.org/occurrence/1"}},
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-3.1, 40.1]},
             "properties": {"datasetKey": "dataset-1", "license": "CC0_1_0",
                            "year": 2024, "url_gbif": "https://www.gbif.org/occurrence/2"}},
        ]},
    }


def zip_shapefile():
    shp, shx, dbf = BytesIO(), BytesIO(), BytesIO()
    escritor = shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON)
    escritor.field("id", "N")
    conversor = Transformer.from_crs(4326, 25830, always_xy=True)
    anillo = [(-3.01, 40.0), (-3.01, 40.01), (-3.0, 40.01), (-3.0, 40.0), (-3.01, 40.0)]
    escritor.poly([[conversor.transform(x, y) for x, y in anillo]])
    escritor.record(1)
    escritor.close()
    datos = BytesIO()
    with zipfile.ZipFile(datos, "w") as z:
        for ext, contenido in (("shp", shp.getvalue()), ("shx", shx.getvalue()), ("dbf", dbf.getvalue()),
                               ("prj", CRS.from_epsg(25830).to_wkt().encode())):
            z.writestr(f"carpeta/parcela.{ext}", contenido)
    return datos.getvalue()


def test_archivo_shapefile_reproyecta_y_rechaza_rutas_inseguras():
    parcela = leer_archivo("parcela.zip", zip_shapefile())
    assert parcela.covers(Point(-3.005, 40.005))
    datos = BytesIO()
    with zipfile.ZipFile(datos, "w") as z:
        z.writestr("../fuera.shp", "contenido")
    with pytest.raises(ErrorCribado, match="rutas inseguras"):
        leer_archivo("malo.zip", datos.getvalue())
    datos = BytesIO()
    with zipfile.ZipFile(datos, "w") as z:
        z.writestr("parcela.shp", "incompleto")
    with pytest.raises(ErrorCribado, match="requiere archivos"):
        leer_archivo("incompleto.zip", datos.getvalue())


def test_archivo_kml_admite_agujero_y_rechaza_red():
    kml = b"""<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><Polygon>
    <outerBoundaryIs><LinearRing><coordinates>-3,40 -3,41 -2,41 -2,40 -3,40</coordinates></LinearRing></outerBoundaryIs>
    <innerBoundaryIs><LinearRing><coordinates>-2.9,40.1 -2.8,40.1 -2.8,40.2 -2.9,40.2 -2.9,40.1</coordinates></LinearRing></innerBoundaryIs>
    </Polygon></Placemark></Document></kml>"""
    parcela = leer_archivo("parcela.kml", kml)
    assert parcela.covers(Point(-2.95, 40.05))
    assert not parcela.covers(Point(-2.85, 40.15))
    with pytest.raises(ErrorCribado, match="enlaces"):
        leer_archivo("malo.kml", b'<kml xmlns="http://www.opengis.net/kml/2.2"><NetworkLink/></kml>')


def test_geojson_coleccion_y_crs_heredado():
    poligono = {"type": "Polygon", "coordinates": [[[-3, 40], [-3, 40.01], [-2.99, 40.01],
                                                     [-2.99, 40], [-3, 40]]]}
    coleccion = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": poligono}]}
    assert leer_archivo("parcela.geojson", json.dumps(coleccion).encode()).covers(Point(-2.995, 40.005))
    coleccion["crs"] = {"type": "name", "properties": {"name": "EPSG:25830"}}
    with pytest.raises(ErrorCribado, match="CRS heredado"):
        leer_archivo("parcela.geojson", json.dumps(coleccion).encode())


def test_excel_y_pdf_endpoint_y_atribucion():
    cliente = TestClient(app)
    excel = cliente.post("/exportar/excel", json=resultado())
    assert excel.status_code == 200
    libro = load_workbook(BytesIO(excel.content))
    assert libro.sheetnames == ["Resumen_Especies", "Registros_Detalle", "Atribucion_GBIF"]
    assert libro["Resumen_Especies"]["A2"].value.startswith("'=")
    assert libro["Atribucion_GBIF"]["A2"].value == "dataset-1"
    assert libro["Atribucion_GBIF"]["B2"].value == 2
    pdf = cliente.post("/exportar/pdf", json=resultado())
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")


def test_endpoint_subida_usa_flujo_existente(monkeypatch, tmp_path):
    import cribado.api as api

    catalogo = tmp_path / "catalogo.json"
    catalogo.write_text(json.dumps({"version": "test", "especies": []}), encoding="utf-8")
    monkeypatch.setenv("CRIBADO_CATALOGO", str(catalogo))
    monkeypatch.setattr(api, "cribar", lambda parcela, radio, ruta, anios: {
        "parcela": parcela.__geo_interface__, "radio_m": radio, "periodo_anios": anios
    })
    cliente = TestClient(app)
    respuesta = cliente.post("/cribados/archivo", data={"radio_m": 5000, "periodo_anios": 10},
                             files={"archivo": ("parcela.zip", zip_shapefile(), "application/zip")})
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["radio_m"] == 5000
    assert respuesta.json()["periodo_anios"] == 10
    invalida = cliente.post("/cribados/archivo", data={"radio_m": 1000},
                            files={"archivo": ("parcela.zip", b"no es zip", "application/zip")})
    assert invalida.status_code == 422

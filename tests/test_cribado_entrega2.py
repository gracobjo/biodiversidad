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
    assert libro.sheetnames == ["Resumen_Especies", "Registros_Detalle", "Atribucion_GBIF", "Catalogo"]
    assert libro["Resumen_Especies"]["A2"].value.startswith("'=")
    assert libro["Atribucion_GBIF"]["A2"].value == "dataset-1"
    assert libro["Atribucion_GBIF"]["B2"].value == 2
    assert libro["Catalogo"]["B2"].value == "test"
    assert [libro["Resumen_Especies"].cell(2, col).value for col in (10, 11, 12)] == [None, None, None]
    pdf = cliente.post("/exportar/pdf", json=resultado())
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")


def test_exportaciones_conservan_coincidencias_pendientes(monkeypatch):
    import cribado.exportacion as exportacion

    data = resultado()
    especie = data["especies"][0]
    especie["estatus_legal"] = []
    especie["estatus_pendiente"] = ["INVASORA"]
    especie["coincidencias_legales"] = [{
        "rango": "genero", "nombre": "Ejemplo", "estatus": ["INVASORA"],
        "estado": "pendiente_revision", "motivos": ["Revisar ámbito"],
        "ambito": "Canarias", "nota": "Excepto Ejemplo especie",
        "texto_original": "Ejemplo spp. (excepto Ejemplo especie)",
    }]
    especie["taxonomia_incompleta"] = True
    data["catalogo_metadata"] = {"fuente": "MITECO", "aviso": "Requiere revisión experta"}
    data["registros_taxonomia_incompleta"] = 1
    data["ocurrencias"]["features"][0]["properties"].update({
        "estatus_pendiente": especie["estatus_pendiente"],
        "coincidencias_legales": especie["coincidencias_legales"],
        "taxonomia_incompleta": True,
    })
    cliente = TestClient(app)
    excel = cliente.post("/exportar/excel", json=data)
    assert excel.status_code == 200
    libro = load_workbook(BytesIO(excel.content))
    assert libro["Resumen_Especies"]["G2"].value == "INVASORA"
    assert "Excepto Ejemplo especie" in libro["Resumen_Especies"]["H2"].value
    assert libro["Resumen_Especies"]["I2"].value == "Sí"
    assert "Canarias" in libro["Registros_Detalle"]["M2"].value
    assert libro["Catalogo"]["B3"].value == "MITECO"

    contenido = []
    documento_real = exportacion.SimpleDocTemplate

    class DocumentoEspia(documento_real):
        def build(self, flowables, *args, **kwargs):
            contenido.extend(getattr(f, "text", "") for f in flowables)
            for f in flowables:
                for fila in getattr(f, "_cellvalues", []):
                    contenido.extend(getattr(celda, "text", "") for celda in fila)
            return super().build(flowables, *args, **kwargs)

    monkeypatch.setattr(exportacion, "SimpleDocTemplate", DocumentoEspia)
    pdf = cliente.post("/exportar/pdf", json=data)
    assert pdf.status_code == 200
    texto = " ".join(contenido)
    assert "Pendiente: INVASORA" in texto
    assert "Excepto Ejemplo especie" in texto
    assert "Fuente: MITECO" in texto
    assert "requiere revisión experta" in texto


def test_exportaciones_no_presentan_exclusion_como_coincidencia_aplicada(monkeypatch):
    import cribado.exportacion as exportacion

    data = resultado()
    especie = data["especies"][0]
    especie["estatus_legal"] = []
    especie["estatus_fuera_ambito"] = ["INVASORA"]
    especie["via_catalogo"] = "genero:Ejemplo"
    especie["coincidencias_legales"] = [{
        "rango": "genero", "nombre": "Ejemplo", "estatus": ["INVASORA"],
        "estado": "fuera_ambito", "via_catalogo": "genero:Ejemplo",
        "region_aproximada": "PENINSULA", "motivos": ["Fuera de ámbito"],
    }]
    cliente = TestClient(app)
    excel = cliente.post("/exportar/excel", json=data)
    assert excel.status_code == 200
    libro = load_workbook(BytesIO(excel.content))
    detalle = libro["Resumen_Especies"]["H2"].value
    assert "fuera de ámbito" in detalle
    assert "coincidencia directa" not in detalle

    contenido = []
    documento_real = exportacion.SimpleDocTemplate

    class DocumentoEspia(documento_real):
        def build(self, flowables, *args, **kwargs):
            contenido.extend(getattr(f, "text", "") for f in flowables)
            return super().build(flowables, *args, **kwargs)

    monkeypatch.setattr(exportacion, "SimpleDocTemplate", DocumentoEspia)
    assert cliente.post("/exportar/pdf", json=data).status_code == 200
    assert "fuera de ámbito" in " ".join(contenido)


def test_trazabilidad_excel_y_pie_pdf_en_todas_las_paginas(monkeypatch):
    from reportlab.pdfgen.canvas import Canvas
    import cribado.exportacion as exportacion

    data = resultado()
    data["catalogo_metadata"] = {
        "generado": "2026-12-05", "ultima_norma_en_excel": "Norma protegidas",
        "ultima_norma_ceeei_en_excel": "Norma invasoras",
    }
    especie = data["especies"][0]
    especie.update({
        "via_catalogo": "genero:Ejemplo", "vias_catalogo": ["genero:Ejemplo", "familia:Ejemplidae"],
        "ambito_aplicado": None, "ambitos_aplicados": ["CANARIAS", "PENINSULA"],
        "estatus_fuera_ambito": ["INVASORA"],
    })
    cliente = TestClient(app)
    excel = cliente.post("/exportar/excel", json=data)
    assert excel.status_code == 200
    libro = load_workbook(BytesIO(excel.content))
    resumen = libro["Resumen_Especies"]
    assert [resumen.cell(1, col).value for col in (10, 11, 12)] == [
        "via_catalogo", "ambito_aplicado", "estatus_fuera_ambito",
    ]
    assert [resumen.cell(2, col).value for col in (10, 11, 12)] == [
        "genero:Ejemplo, familia:Ejemplidae", "CANARIAS, PENINSULA", "INVASORA",
    ]
    metadatos = dict(libro["Catalogo"].values)
    assert metadatos["Versión"] == "test"
    assert metadatos["Generado"] == "2026-12-05"
    assert metadatos["Última norma LESRPE/CEEA en el Excel"] == "Norma protegidas"
    assert metadatos["Última norma CEEEI en el Excel"] == "Norma invasoras"

    pies = []
    dibujar = Canvas.drawString

    def registrar_pie(canvas, x, y, texto, *args, **kwargs):
        if texto.startswith("Catálogo:"):
            pies.append((canvas.getPageNumber(), texto))
        return dibujar(canvas, x, y, texto, *args, **kwargs)

    contenido = []
    documento_real = exportacion.SimpleDocTemplate

    class DocumentoEspia(documento_real):
        def build(self, flowables, *args, **kwargs):
            contenido.extend(getattr(f, "text", "") for f in flowables)
            return super().build(flowables, *args, **kwargs)

    monkeypatch.setattr(Canvas, "drawString", registrar_pie)
    monkeypatch.setattr(exportacion, "SimpleDocTemplate", DocumentoEspia)
    data["especies"] = [{**especie, "nombre_cientifico": f"Especie ejemplo {i}"} for i in range(100)]
    assert cliente.post("/exportar/pdf", json=data).status_code == 200
    assert len(pies) > 1
    assert [numero for numero, _ in pies] == list(range(1, len(pies) + 1))
    assert all(texto == "Catálogo: test | Generado: 2026-12-05" for _, texto in pies)
    texto = " ".join(contenido)
    assert "ausencia en el catálogo no implica ausencia de protección" in texto
    assert "Directivas europeas, CITES ni catálogos autonómicos" in texto
    assert "requiere revisión experta" in texto

    pies.clear()
    data["catalogo_metadata"] = {}
    data["especies"] = []
    assert cliente.post("/exportar/pdf", json=data).status_code == 200
    assert pies == [(1, "Catálogo: test | Generado: no disponible")]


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


def test_cribado_a_exportaciones_con_catalogo_ampliado(monkeypatch, tmp_path):
    from datetime import date

    catalogo = tmp_path / "catalogo.json"
    catalogo.write_text(json.dumps({
        "version": "2026", "fuente": "MITECO", "generado": "2026-12-05",
        "ultima_norma_en_excel": "Norma protegidas", "ultima_norma_ceeei_en_excel": "Norma invasoras",
        "especies": [{"nombre_cientifico": "Ejemplo especie", "estatus": ["VULNERABLE"],
                      "poblaciones": [{"poblacion": "Canarias", "estatus": "VULNERABLE"}]}],
        "taxones_superiores": [{"rango": "genero", "nombre": "Ejemplo", "estatus": ["INVASORA"],
                                "nota": "Excepto Ejemplo especie"}],
    }), encoding="utf-8")
    monkeypatch.setenv("CRIBADO_CATALOGO", str(catalogo))
    monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: [{
        "key": 1, "species": "Ejemplo especie", "genus": "Ejemplo", "speciesKey": 1,
        "year": date.today().year, "decimalLongitude": -3.0, "decimalLatitude": 40.0,
        "coordinateUncertaintyInMeters": 10,
    }])
    geojson = {"type": "Polygon", "coordinates": [[
        [-3.001, 39.999], [-2.999, 39.999], [-2.999, 40.001], [-3.001, 40.001], [-3.001, 39.999],
    ]]}
    cliente = TestClient(app)
    respuesta = cliente.post("/cribados", json={"geojson": geojson, "radio_m": 1000})
    assert respuesta.status_code == 200
    data = respuesta.json()
    assert data["catalogo_version"] == "2026"
    assert data["catalogo_metadata"] == {
        "fuente": "MITECO", "generado": "2026-12-05",
        "ultima_norma_en_excel": "Norma protegidas", "ultima_norma_ceeei_en_excel": "Norma invasoras",
    }
    assert data["especies"][0]["estatus_pendiente"] == ["VULNERABLE", "INVASORA"]
    assert data["especies"][0]["prioridad"] == "revision"
    excel = cliente.post("/exportar/excel", json=data)
    assert excel.status_code == 200
    libro = load_workbook(BytesIO(excel.content))
    assert libro["Resumen_Especies"]["G2"].value == "VULNERABLE, INVASORA"
    assert "Excepto Ejemplo especie" in libro["Resumen_Especies"]["H2"].value
    assert cliente.post("/exportar/pdf", json=data).status_code == 200

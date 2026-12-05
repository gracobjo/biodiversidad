"""Conversión del catálogo legal con tablas y GBIF simulados."""

import csv
import json

import pytest
from openpyxl import Workbook
from requests import ConnectionError
from shapely.geometry import Point

from cribado.servicio import cargar_catalogo, cribar
from herramientas import construir_catalogo as conversor


@pytest.fixture
def tablas(tmp_path):
    libro = Workbook()
    taxonomia = libro.active
    taxonomia.title = conversor.HOJA_TAXONOMIA
    taxonomia.append(["id", "nombre", "actualizado", "común", "común actual", "población", "categoría", "", "observación"])
    taxonomia.append([None, "FLORA"])
    for fila in [
        (1, "Carabus (Messocarabus) riffensis", "En peligro de extinción", None),
        (2, "Lotus spectabilisSer.", "Vulnerable", "Comprobar excepción"),
        (3, "Nicotiana glauca.", "LESRPE", None),
        (4, "Ejemplo especie subsp. minor", "LESRPE", None),
        (5, "Ejemplo spp.", "LESRPE", None),
        (6, "Fuera catalogo", "Descatalogada", None),
        (7, "Otro taxon", "Vulnerable", None),
        (8, "Otro clave", "LESRPE", None),
    ]:
        ident, nombre, categoria, observacion = fila
        taxonomia.append([ident, nombre, None, None, None, None, categoria, None, observacion])
    normativa = libro.create_sheet(conversor.HOJA_NORMATIVA)
    normativa.append(["", "id", "", "", "rango"])
    normativa.append([None, 7, None, None, "Subespecie"])
    ruta = tmp_path / "protegidas.xlsx"
    libro.save(ruta)
    libro.close()

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Especies_CEEEI"
    hoja.append(["grupo", "rango", "nombre", "actualizado", "ámbito", "común", "norma", "", "observación"])
    hoja.append(["Flora", "especie", "Invasora ejemplo", None, "Canarias", None, None, None, None])
    hoja.append(["Flora", "género", "Genera spp.", None, None, None, None, None, "Revisar excepción"])
    hoja.append(["Fauna", "subespecie", "Animal especie subsp. minor", None, None, None, None, None, None])
    invasoras = tmp_path / "invasoras.xlsx"
    libro.save(invasoras)
    libro.close()
    return ruta, invasoras


def _ejecutar(tablas, tmp_path, *opciones):
    entrada, invasoras = tablas
    salida = tmp_path / "catalogo.json"
    revision = tmp_path / "revision.csv"
    conversor.main([str(entrada), "--invasoras", str(invasoras), "--salida", str(salida),
                    "--revision", str(revision), *opciones])
    with revision.open(encoding="utf-8-sig", newline="") as archivo:
        avisos = list(csv.DictReader(archivo))
    return salida, cargar_catalogo(salida)[0], avisos


def test_conversion_y_avisos_llegan_al_cribado(tablas, tmp_path, monkeypatch):
    salida, catalogo, avisos = _ejecutar(tablas, tmp_path)
    assert conversor.binomio("Lynx pardinus (Temminck, 1827)") == "Lynx pardinus"
    especies = {e["nombre_cientifico"]: e for e in catalogo["especies"]}
    assert especies["Carabus riffensis"]["estatus"] == ["EN_PELIGRO"]
    assert especies["Lotus spectabilis"]["estatus"] == ["VULNERABLE"]
    assert especies["Nicotiana glauca"]["estatus"] == ["LESRPE"]
    assert "Ejemplo especie" not in especies
    assert "Ejemplo spp" not in especies
    assert "Fuera catalogo" not in especies
    assert {a["motivo"] for a in avisos} >= {
        "SUBESPECIE", "SUBESPECIE_INVASORA", "NOMBRE_NO_BINOMIAL", "DESCATALOGADA",
        "RANGO_DISCREPANTE", "OBSERVACION_EXCEL", "TAXON_SUPERIOR",
    }
    assert catalogo["taxones_superiores"][0]["nombre"] == "Genera"
    assert catalogo["taxones_superiores"][0]["nota"] == "Revisar excepción"

    base = {"year": 2025, "decimalLongitude": -3.0, "decimalLatitude": 40.0,
            "coordinateUncertaintyInMeters": 10}
    monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: [
        {**base, "key": 1, "species": "Lotus spectabilis"},
        {**base, "key": 2, "species": "Otro taxon"},
        {**base, "key": 3, "species": "Carabus riffensis"},
    ])
    resultado = cribar(Point(-3, 40).buffer(0.001), 1000, salida)
    por_nombre = {e["nombre_cientifico"]: e for e in resultado["especies"]}
    assert por_nombre["Lotus spectabilis"]["estatus_pendiente"] == ["VULNERABLE"]
    assert por_nombre["Otro taxon"]["estatus_pendiente"] == ["VULNERABLE"]
    assert por_nombre["Carabus riffensis"]["estatus_legal"] == ["EN_PELIGRO"]


def test_inclusion_de_subespecies_no_incluye_las_invasoras(tablas, tmp_path):
    _, catalogo, _ = _ejecutar(tablas, tmp_path, "--subespecies", "especie")
    especies = {e["nombre_cientifico"]: e for e in catalogo["especies"]}
    assert "Subespecie incluida" in especies["Ejemplo especie"]["nota"]
    assert "Animal especie" not in especies


def test_gbif_y_cache_incluyen_invasoras_y_claves_compartidas(tablas, tmp_path, monkeypatch):
    class Respuesta:
        def __init__(self, contenido):
            self.contenido = contenido

        def raise_for_status(self):
            pass

        def json(self):
            return self.contenido

    class Sesion:
        def __init__(self):
            self.headers = {}

        def get(self, url, params, timeout):
            nombre = params["name"]
            if nombre in ("Carabus (Messocarabus) riffensis", "Nicotiana glauca.", "Otro clave"):
                return Respuesta({"matchType": "EXACT", "rank": "SPECIES", "speciesKey": 42,
                                  "canonicalName": "Carabus riffensis" if nombre == "Nicotiana glauca."
                                  else conversor.binomio(nombre)})
            if nombre == "Lotus spectabilisSer.":
                return Respuesta({"matchType": "FUZZY", "rank": "SPECIES", "speciesKey": 99})
            if nombre == "Invasora ejemplo":
                return Respuesta({"matchType": "EXACT", "rank": "SPECIES", "speciesKey": 50,
                                  "canonicalName": nombre})
            return Respuesta({"matchType": "NONE"})

    monkeypatch.setattr("requests.Session", Sesion)
    monkeypatch.setattr(conversor.time, "sleep", lambda _: None)
    cache = tmp_path / "cache.json"
    salida, catalogo, avisos = _ejecutar(tablas, tmp_path, "--gbif", "--cache", str(cache))
    especies = {e["nombre_cientifico"]: e for e in catalogo["especies"]}
    assert especies["Carabus riffensis"]["speciesKey"] == 42
    assert set(especies["Carabus riffensis"]["estatus"]) == {"EN_PELIGRO", "LESRPE"}
    assert "Clave GBIF compartida" in especies["Carabus riffensis"]["nota"]
    assert especies["Lotus spectabilis"]["speciesKey"] is None
    assert "Sin coincidencia exacta" in especies["Lotus spectabilis"]["nota"]
    assert "Sin coincidencia exacta" in especies["Otro taxon"]["nota"]
    assert especies["Invasora ejemplo"]["speciesKey"] == 50
    assert any(a["motivo"] == "CLAVE_GBIF_COMPARTIDA" for a in avisos)
    assert any(a["motivo"] == "NOMBRE_GBIF_DISTINTO" for a in avisos)
    assert "Nicotiana glauca" in especies["Carabus riffensis"]["nota"]
    assert "Invasora ejemplo" in json.loads(cache.read_text(encoding="utf-8"))
    assert cargar_catalogo(salida)

    monkeypatch.setattr(Sesion, "get", lambda *args, **kwargs: pytest.fail("La caché debe evitar peticiones"))
    _ejecutar(tablas, tmp_path, "--gbif", "--cache", str(cache))


def test_error_de_red_no_se_guarda_en_cache(monkeypatch):
    class Sesion:
        def get(self, *args, **kwargs):
            raise ConnectionError("sin conexión")

    monkeypatch.setattr(conversor.time, "sleep", lambda _: None)
    cache = {}
    with pytest.raises(RuntimeError, match="No se pudo consultar GBIF"):
        conversor.consultar_gbif("Ejemplo especie", cache, Sesion())
    assert cache == {}


def test_error_antiguo_en_cache_se_consulta_de_nuevo(monkeypatch):
    class Respuesta:
        def raise_for_status(self):
            pass

        def json(self):
            return {"matchType": "NONE"}

    class Sesion:
        def get(self, *args, **kwargs):
            return Respuesta()

    monkeypatch.setattr(conversor.time, "sleep", lambda _: None)
    cache = {"Ejemplo especie": {"matchType": "ERROR"}}
    assert conversor.consultar_gbif("Ejemplo especie", cache, Sesion()) == {"matchType": "NONE"}

import json

import pytest
from shapely.geometry import Point

from cribado.ambito import normalizar_ambito, region_de_punto
from cribado.api import CoincidenciaExportacion
from cribado.servicio import ErrorCribado, cargar_catalogo, cribar


@pytest.mark.parametrize(("texto", "incluye", "excluye"), [
    ("Canarias", ["CANARIAS"], []),
    ("Baleares", ["BALEARES"], []),
    ("Canarias y Baleares", ["CANARIAS", "BALEARES"], []),
    ("Canarias y todo el archipiélago balear", ["CANARIAS", "BALEARES"], []),
    ("Excepto Canarias", [], ["CANARIAS"]),
    ("Excepto Canarias y Baleares", [], ["CANARIAS", "BALEARES"]),
    ("Península Ibérica y Baleares", ["PENINSULA", "BALEARES"], []),
    ("Península", ["PENINSULA"], []),
    ("Península y Baleares", ["PENINSULA", "BALEARES"], []),
    ("Península, Ceuta y Melilla", ["PENINSULA", "CEUTA", "MELILLA"], []),
    ("  PENÍNSULA   Y BALEARES. ", ["PENINSULA", "BALEARES"], []),
])
def test_normalizar_ambitos_reconocidos(texto, incluye, excluye):
    assert normalizar_ambito(texto) == {"incluye": incluye, "excluye": excluye}


@pytest.mark.parametrize("texto", [
    "", "Mediterráneo", "Atlántico", "Galicia", "Gran Canaria", "Sistema Ibérico",
    "Ríos Guadiana, Guadalquivir y Ebro y Cuenca Sur", "Canarias excepto Tenerife",
])
def test_no_inventar_ambitos(texto):
    assert normalizar_ambito(texto) is None


@pytest.mark.parametrize(("lon", "lat", "region"), [
    (-16.25, 28.47, "CANARIAS"),
    (2.65, 39.57, "BALEARES"),
    (1.43, 38.91, "BALEARES"),
    (-4.72, 41.65, "PENINSULA"),
    (-5.32, 35.89, "CEUTA"),
    (-2.94, 35.29, "MELILLA"),
    (-20.0, 28.0, None),
    (0.0, 0.0, None),
])
def test_region_aproximada(lon, lat, region):
    assert region_de_punto(lon, lat) == region


def test_region_rechaza_coordenadas_no_finitas():
    with pytest.raises(ValueError, match="finitos"):
        region_de_punto(float("nan"), 40)


@pytest.mark.parametrize("ambito", [
    {"incluye": "CANARIAS", "excluye": []},
    {"incluye": ["GALICIA"], "excluye": []},
    {"incluye": ["CANARIAS", "CANARIAS"], "excluye": []},
    {"incluye": ["CANARIAS"], "excluye": ["CANARIAS"]},
    {"incluye": ["CANARIAS"]},
])
def test_catalogo_rechaza_ambito_estructurado_invalido(tmp_path, ambito):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({"version": "1", "especies": [
        {"nombre_cientifico": "Ejemplo especie", "estatus": ["INVASORA"], "ambito": ambito},
    ]}), encoding="utf-8")
    with pytest.raises(ErrorCribado, match="Ámbito territorial"):
        cargar_catalogo(ruta)


def test_cribado_expone_region_sin_aplicar_filtro(tmp_path, monkeypatch):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({"version": "1", "especies": [
        {"nombre_cientifico": "Ejemplo especie", "estatus": ["INVASORA"],
         "ambito_invasora": "Canarias", "ambito": {"incluye": ["CANARIAS"], "excluye": []}},
    ]}), encoding="utf-8")
    monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: [{
        "key": 1, "species": "Ejemplo especie", "year": 2025, "decimalLongitude": -4.72,
        "decimalLatitude": 41.65, "coordinateUncertaintyInMeters": 10,
    }])
    salida = cribar(Point(-4.72, 41.65).buffer(0.001), 1000, ruta)
    registro = salida["ocurrencias"]["features"][0]["properties"]
    assert registro["region_aproximada"] == "PENINSULA"
    assert registro["estatus_legal"] == []
    assert registro["estatus_pendiente"] == ["INVASORA"]
    assert registro["prioridad"] == "revision"


@pytest.mark.parametrize("ambito", [None, {"incluye": ["CANARIAS"], "excluye": []}])
def test_ambito_estructurado_sin_texto_no_se_aplica_automaticamente(tmp_path, monkeypatch, ambito):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({"version": "1", "especies": [
        {"nombre_cientifico": "Ejemplo especie", "estatus": ["VULNERABLE", "INVASORA"], "ambito": ambito},
    ]}), encoding="utf-8")
    monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: [{
        "key": 1, "species": "Ejemplo especie", "year": 2025, "decimalLongitude": -4.72,
        "decimalLatitude": 41.65, "coordinateUncertaintyInMeters": 10,
    }])
    salida = cribar(Point(-4.72, 41.65).buffer(0.001), 1000, ruta)
    especie = salida["especies"][0]
    assert especie["estatus_legal"] == []
    assert especie["estatus_pendiente"] == ["VULNERABLE", "INVASORA"]
    assert especie["coincidencias_legales"][0]["ambito_normalizado"] == ambito


@pytest.mark.parametrize("extra", [
    {"especies": [{"nombre_cientifico": "Ejemplo especie", "estatus": ["LESRPE"],
                   "poblaciones": [{"poblacion": "Canarias", "estatus": "LESRPE", "ambito": []}]}]},
    {"taxones_superiores": [{"rango": "genero", "nombre": "Ejemplo", "estatus": ["INVASORA"],
                             "ambito": "Canarias", "ambito_normalizado": {"incluye": ["OTRA"], "excluye": []}}]},
])
def test_catalogo_rechaza_ambito_invalido_en_poblacion_o_superior(tmp_path, extra):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({"version": "1", "especies": [], **extra}), encoding="utf-8")
    with pytest.raises(ErrorCribado, match="Ámbito territorial"):
        cargar_catalogo(ruta)


def test_modelo_exportacion_conserva_ambitos_estructurados():
    ambito = {"incluye": ["CANARIAS"], "excluye": []}
    coincidencia = CoincidenciaExportacion.model_validate({
        "rango": "especie", "estatus": ["VULNERABLE"], "estado": "pendiente_revision",
        "ambito_normalizado": ambito,
        "poblaciones": [{"poblacion": "Canarias", "estatus": "VULNERABLE", "ambito": ambito}],
    }).model_dump()
    assert coincidencia["ambito_normalizado"] == ambito
    assert coincidencia["poblaciones"][0]["ambito"] == ambito

import json

import pytest
from shapely import transform
from shapely.geometry import Point, Polygon

from cribado.servicio import ErrorCribado, cargar_catalogo, consultar_gbif, cribar, preparar_geometria, parcela_catastro


def test_buffer_es_metrico_en_canarias_y_peninsula():
    for lon, lat in [(-3.7, 40.4), (-16.2, 28.5)]:
        parcela = Point(lon, lat).buffer(0.001)
        metrica, buffer, ida, epsg = preparar_geometria(parcela, 1000)
        borde = transform(buffer, ida, interleaved=False).boundary
        assert borde.distance(metrica) == pytest.approx(1000, rel=0.002)
        assert epsg == (32628 if lat < 30 else 25830)


def test_catalogo_rechaza_estatus_y_duplicados(tmp_path):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({"version": "1", "especies": [
        {"speciesKey": 1, "estatus": ["LESRPE"]},
        {"speciesKey": 1, "estatus": ["INVASORA"]},
    ]}), encoding="utf-8")
    with pytest.raises(ErrorCribado, match="duplicado"):
        cargar_catalogo(ruta)


class Respuesta:
    def __init__(self, contenido):
        self.contenido = contenido
        self.content = contenido if isinstance(contenido, bytes) else b""

    def raise_for_status(self):
        pass

    def json(self):
        return self.contenido


def test_catastro_interpreta_latitud_longitud_y_agujeros():
    xml = b"""<root xmlns:cp="http://inspire.ec.europa.eu/schemas/cp/4.0"
      xmlns:gml="http://www.opengis.net/gml/3.2"><cp:CadastralParcel>
      <gml:PolygonPatch><gml:exterior><gml:LinearRing><gml:posList>
      40 -4 40 -3 41 -3 41 -4 40 -4
      </gml:posList></gml:LinearRing></gml:exterior></gml:PolygonPatch>
      </cp:CadastralParcel></root>"""

    class Sesion:
        def get(self, url, params, timeout):
            assert params["refcat"] == "3662001TF3136S"
            return Respuesta(xml)

    parcela = parcela_catastro("3662001TF3136S0001AA", Sesion())
    assert parcela.bounds == (-4, 40, -3, 41)


def test_gbif_pagina_filtra_espacio_y_licencia():
    from datetime import date
    base = {"year": date.today().year, "coordinateUncertaintyInMeters": 10,
            "decimalLatitude": 40.0, "decimalLongitude": -3.0}
    consultas = []

    class Sesion:
        def get(self, url, params, timeout):
            consultas.append(params.copy())
            if params["license"] == "CC0_1_0" and params["offset"] == 0:
                return Respuesta({"endOfRecords": False, "results": [
                    {**base, "key": 1, "license": "http://creativecommons.org/publicdomain/zero/1.0/legalcode"},
                    {**base, "key": 2, "decimalLongitude": -2, "license": "CC0_1_0"},
                    {**base, "key": 3, "license": "CC_BY_NC_4_0"},
                ]})
            return Respuesta({"endOfRecords": True, "results": []})

    buffer = Polygon([(-3.1, 39.9), (-2.9, 39.9), (-2.9, 40.1), (-3.1, 40.1)])
    resultado = consultar_gbif(buffer, sesion=Sesion())
    assert [r["key"] for r in resultado] == [1]
    assert [c["offset"] for c in consultas] == [0, 3, 0]
    assert all(c["hasGeospatialIssue"] == "false" and c["country"] == "ES" for c in consultas)


def test_cribado_resume_distancias_e_incertidumbre(tmp_path, monkeypatch):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({"version": "revisada", "especies": [
        {"speciesKey": 42, "estatus": ["VULNERABLE", "LESRPE"]},
    ]}), encoding="utf-8")
    registros = [
        {"key": 1, "speciesKey": 42, "species": "Ejemplo especie", "year": 2024,
         "decimalLongitude": -3.0, "decimalLatitude": 40.0, "coordinateUncertaintyInMeters": 10},
        {"key": 2, "speciesKey": 42, "species": "Ejemplo especie", "year": 2025,
         "decimalLongitude": -3.002, "decimalLatitude": 40.0, "coordinateUncertaintyInMeters": 30},
    ]
    monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: registros)
    salida = cribar(Point(-3, 40).buffer(0.001), 1000, ruta)
    especie = salida["especies"][0]
    assert especie["registros"] == 2
    assert especie["prioridad"] == "critica"
    assert especie["distancia_minima_m"] == 0
    assert especie["incertidumbre_media_m"] == 20
    assert especie["ultima_observacion"] == "2025"
    assert len(salida["ocurrencias"]["features"]) == 2


def test_catalogo_antiguo_mantiene_el_resumen_de_la_primera_cita(tmp_path, monkeypatch):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({"version": "1", "especies": [
        {"nombre_cientifico": "Primero especie", "estatus": ["LESRPE"]},
        {"nombre_cientifico": "Segundo especie", "estatus": ["INVASORA"]},
    ]}), encoding="utf-8")
    base = {"speciesKey": 1, "year": 2025, "decimalLongitude": -3.0, "decimalLatitude": 40.0,
            "coordinateUncertaintyInMeters": 10}
    monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: [
        {**base, "key": 1, "species": "Primero especie"},
        {**base, "key": 2, "species": "Segundo especie"},
    ])
    salida = cribar(Point(-3, 40).buffer(0.001), 1000, ruta)
    assert salida["especies"][0]["estatus_legal"] == ["LESRPE"]
    assert salida["especies"][0]["prioridad"] == "protegida"
    assert salida["ocurrencias"]["features"][1]["properties"]["estatus_legal"] == ["INVASORA"]


def test_catalogo_ampliado_separa_poblaciones_ambitos_y_taxones_superiores(tmp_path, monkeypatch):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({
        "version": "real", "fuente": "MITECO",
        "especies": [
            {"nombre_cientifico": "Ejemplo especie", "estatus": ["VULNERABLE", "INVASORA"],
             "poblaciones": [{"poblacion": "Canarias", "estatus": "VULNERABLE"}],
             "ambito_invasora": "Excepto Canarias", "origen": "MITECO", "taxon_id_mite": 12},
            {"nombre_cientifico": "Otra especie", "estatus": ["LESRPE", "INVASORA"],
             "ambito_invasora": "Canarias"},
        ],
        "taxones_superiores": [
            {"rango": "genero", "nombre": "Ejemplo", "estatus": ["INVASORA"],
             "nota": "Excepto Ejemplo especie", "texto_original": "Ejemplo spp. (excepto Ejemplo especie)"},
            {"rango": "familia", "nombre": "Ejemplidae", "estatus": ["INVASORA"], "ambito": "Canarias"},
        ],
    }), encoding="utf-8")
    base = {"year": 2025, "decimalLongitude": -3.0, "decimalLatitude": 40.0,
            "coordinateUncertaintyInMeters": 10}
    registros = [
        {**base, "key": 1, "speciesKey": 1, "species": "Ejemplo especie",
         "genus": "EJEMPLO", "family": "Ejemplidae"},
        {**base, "key": 2, "speciesKey": 2, "species": "Otra especie",
         "genus": "Otra", "family": "Otraidae"},
    ]
    monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: registros)
    salida = cribar(Point(-3, 40).buffer(0.001), 1000, ruta)
    primera, segunda = salida["especies"]
    assert primera["estatus_legal"] == []
    assert primera["estatus_pendiente"] == ["VULNERABLE", "INVASORA"]
    assert primera["prioridad"] == "revision"
    assert {c["rango"] for c in primera["coincidencias_legales"]} == {"especie", "genero", "familia"}
    assert any(c.get("nota") == "Excepto Ejemplo especie" for c in primera["coincidencias_legales"])
    assert segunda["estatus_legal"] == ["LESRPE"]
    assert segunda["estatus_pendiente"] == ["INVASORA"]
    assert segunda["prioridad"] == "protegida"
    assert salida["catalogo_metadata"]["fuente"] == "MITECO"
    assert salida["registros_taxonomia_incompleta"] == 0


def test_catalogo_superior_agrupa_citas_y_avisa_taxonomia_incompleta(tmp_path, monkeypatch):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({
        "version": "1", "especies": [],
        "taxones_superiores": [{"rango": "genero", "nombre": "Ejemplo", "estatus": ["INVASORA"]}],
    }), encoding="utf-8")
    base = {"speciesKey": 1, "species": "Ejemplo especie", "year": 2025,
            "decimalLongitude": -3.0, "decimalLatitude": 40.0, "coordinateUncertaintyInMeters": 10}
    monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: [
        {**base, "key": 1}, {**base, "key": 2, "genus": "Ejemplo"},
    ])
    salida = cribar(Point(-3, 40).buffer(0.001), 1000, ruta)
    especie = salida["especies"][0]
    assert especie["estatus_legal"] == []
    assert especie["estatus_pendiente"] == ["INVASORA"]
    assert especie["prioridad"] == "revision"
    assert especie["taxonomia_incompleta"]
    assert salida["registros_taxonomia_incompleta"] == 1
    assert salida["ocurrencias"]["features"][0]["properties"]["prioridad"] == "general"
    assert salida["ocurrencias"]["features"][1]["properties"]["prioridad"] == "revision"


@pytest.mark.parametrize("extra", [
    {"taxones_superiores": [{"rango": "orden", "nombre": "Ejemplo", "estatus": ["INVASORA"]}]},
    {"taxones_superiores": [{"rango": "genero", "nombre": "Ejemplo", "estatus": ["OTRO"]}]},
    {"especies": [{"nombre_cientifico": "Ejemplo especie", "estatus": ["LESRPE"],
                   "poblaciones": [{"poblacion": "Canarias", "estatus": "OTRO"}]}]},
])
def test_catalogo_ampliado_rechaza_datos_invalidos(tmp_path, extra):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({"version": "1", "especies": [], **extra}), encoding="utf-8")
    with pytest.raises(ErrorCribado):
        cargar_catalogo(ruta)


def test_consultar_gbif_conserva_genero_y_familia():
    from datetime import date
    registro = {"key": 1, "genus": "Ejemplo", "family": "Ejemplidae", "year": date.today().year,
                "coordinateUncertaintyInMeters": 10, "decimalLatitude": 40, "decimalLongitude": -3,
                "license": "CC0_1_0"}

    class Sesion:
        def get(self, url, params, timeout):
            return Respuesta({"endOfRecords": True, "results": [registro]})

    resultado = consultar_gbif(Point(-3, 40).buffer(0.01), sesion=Sesion())
    assert resultado[0]["genus"] == "Ejemplo"
    assert resultado[0]["family"] == "Ejemplidae"

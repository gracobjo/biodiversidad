import json

import pytest
from shapely.geometry import Point

from cribado.servicio import ErrorCribado, cargar_catalogo, cribar


CANARIAS = {"incluye": ["CANARIAS"], "excluye": []}
EXCEPTO_CANARIAS = {"incluye": [], "excluye": ["CANARIAS"]}
PENINSULA = {"incluye": ["PENINSULA"], "excluye": []}
POSICIONES = {"CANARIAS": (-16.25, 28.47), "BALEARES": (2.65, 39.57), "PENINSULA": (-4.72, 41.65)}


@pytest.fixture
def analizar(tmp_path, monkeypatch):
    def ejecutar(especies, superiores, fila, region="PENINSULA"):
        lon, lat = POSICIONES[region]
        ruta = tmp_path / "catalogo.json"
        ruta.write_text(json.dumps({
            "version": "fixture", "modo_cruce": "territorial_preliminar_v1",
            "especies": especies, "taxones_superiores": superiores,
        }), encoding="utf-8")
        base = {"key": 1, "year": 2025, "decimalLongitude": lon, "decimalLatitude": lat,
                "coordinateUncertaintyInMeters": 10}
        monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: [{**base, **fila}])
        salida = cribar(Point(lon, lat).buffer(0.001), 1000, ruta)
        return salida["especies"][0], salida["ocurrencias"]["features"][0]["properties"]

    return ejecutar


@pytest.mark.parametrize("fila", [
    {"species": "Otro nombre", "speciesKey": 123},
    {"species": "LYNX PARDINUS"},
])
def test_coincidencia_por_clave_o_nombre(analizar, fila):
    especie, cita = analizar([{"speciesKey": 123, "nombre_cientifico": "Lynx pardinus",
                               "estatus": ["EN_PELIGRO"]}], [], fila)
    assert especie["estatus_legal"] == ["EN_PELIGRO"]
    assert cita["prioridad"] == "critica"
    assert cita["via_catalogo"] == "especie"


@pytest.mark.parametrize(("nombre", "ambito", "region", "aplicado", "fuera"), [
    ("Nicotiana glauca", CANARIAS, "CANARIAS", ["INVASORA"], []),
    ("Nicotiana glauca", CANARIAS, "PENINSULA", [], ["INVASORA"]),
    ("Caulerpa racemosa", EXCEPTO_CANARIAS, "BALEARES", ["INVASORA"], []),
    ("Caulerpa racemosa", EXCEPTO_CANARIAS, "CANARIAS", [], ["INVASORA"]),
])
def test_invasora_por_region(analizar, nombre, ambito, region, aplicado, fuera):
    especie, cita = analizar([{"nombre_cientifico": nombre, "estatus": ["INVASORA"],
                               "ambito_invasora": "texto de ámbito", "ambito": ambito}],
                             [], {"species": nombre}, region)
    assert cita["estatus_legal"] == aplicado
    assert cita["estatus_fuera_ambito"] == fuera
    assert cita["ambito_aplicado"] == region
    assert cita["prioridad"] == ("invasora" if aplicado else "general")
    assert especie["estatus_fuera_ambito"] == fuera


def test_genero_aplicado_y_especie_prevalece(analizar):
    superiores = [{"rango": "genero", "nombre": "Cortaderia", "estatus": ["INVASORA"]}]
    fila = {"species": "Cortaderia selloana", "genus": "Cortaderia"}
    _, cita = analizar([], superiores, fila)
    assert cita["estatus_legal"] == ["INVASORA"]
    assert cita["via_catalogo"] == "genero:Cortaderia"
    _, cita = analizar([{"nombre_cientifico": "Cortaderia selloana", "estatus": ["LESRPE"]}],
                       superiores, fila)
    assert cita["estatus_legal"] == ["LESRPE"]
    assert cita["via_catalogo"] == "especie"
    assert len(cita["coincidencias_legales"]) == 1


def test_excepcion_no_anula_otra_coincidencia_ni_especie_propia(analizar):
    superiores = [
        {"rango": "familia", "nombre": "Sciuridae", "estatus": ["INVASORA"],
         "excepciones": ["Sciurus vulgaris"]},
        {"rango": "genero", "nombre": "Sciurus", "estatus": ["LESRPE"]},
    ]
    fila = {"species": "Sciurus vulgaris", "genus": "Sciurus", "family": "Sciuridae"}
    _, cita = analizar([], superiores, fila)
    assert cita["estatus_legal"] == ["LESRPE"]
    assert {c["estado"] for c in cita["coincidencias_legales"]} == {"excepcion", "aplicada"}
    assert set(cita["vias_catalogo"]) == {"genero:Sciurus", "familia:Sciuridae"}
    _, cita = analizar([{"nombre_cientifico": "Sciurus vulgaris", "estatus": ["VULNERABLE"]}],
                       superiores, fila)
    assert cita["estatus_legal"] == ["VULNERABLE"]
    assert cita["prioridad"] == "critica"


def test_familia_exceptuada_y_no_exceptuada(analizar):
    superiores = [{"rango": "familia", "nombre": "Sciuridae", "estatus": ["INVASORA"],
                    "excepciones": ["Sciurus vulgaris", "Marmota marmota"]}]
    _, exenta = analizar([], superiores, {"species": "Sciurus vulgaris", "family": "Sciuridae"})
    assert exenta["estatus_legal"] == []
    assert exenta["prioridad"] == "general"
    assert exenta["coincidencias_legales"][0]["estado"] == "excepcion"
    _, incluida = analizar([], superiores, {"species": "Callosciurus erythraeus", "family": "Sciuridae"})
    assert incluida["estatus_legal"] == ["INVASORA"]
    assert incluida["via_catalogo"] == "familia:Sciuridae"


def test_lista_manual_y_excepciones_sin_nombre_quedan_pendientes(analizar):
    superiores = [{"rango": "genero", "nombre": "Vespa", "estatus": ["INVASORA"],
                    "requiere_lista_manual": True, "motivo_revision": "Especies no europeas"}]
    _, cita = analizar([], superiores, {"species": "Vespa ejemplo", "genus": "Vespa"})
    assert cita["estatus_legal"] == []
    assert cita["estatus_pendiente"] == ["INVASORA"]
    assert "Especies no europeas" in cita["coincidencias_legales"][0]["motivos"]
    superiores[0] = {"rango": "genero", "nombre": "Vespa", "estatus": ["INVASORA"],
                      "excepciones": ["Vespa ejemplo"]}
    _, cita = analizar([], superiores, {"scientificName": "Vespa ejemplo Autor", "genus": "Vespa"})
    assert cita["estatus_pendiente"] == ["INVASORA"]
    superiores[0].pop("excepciones")
    _, cita = analizar([], superiores, {"scientificName": "Vespa Autor", "genus": "Vespa"})
    assert cita["estatus_legal"] == []
    assert cita["estatus_pendiente"] == ["INVASORA"]


@pytest.mark.parametrize(("region", "legal", "fuera"), [
    ("CANARIAS", "VULNERABLE", "EN_PELIGRO"),
    ("PENINSULA", "EN_PELIGRO", "VULNERABLE"),
])
def test_poblaciones_segun_region(analizar, region, legal, fuera):
    entrada = {"nombre_cientifico": "Diplazium caudatum", "estatus": ["VULNERABLE", "EN_PELIGRO"],
               "poblaciones": [{"poblacion": "Canarias", "estatus": "VULNERABLE", "ambito": CANARIAS},
                               {"poblacion": "Península", "estatus": "EN_PELIGRO", "ambito": PENINSULA}]}
    _, cita = analizar([entrada], [], {"species": "Diplazium caudatum"}, region)
    assert cita["estatus_legal"] == [legal]
    assert cita["estatus_fuera_ambito"] == [fuera]
    assert cita["prioridad"] == "critica"
    _, sin_poblacion = analizar([entrada], [], {"species": "Diplazium caudatum"}, "BALEARES")
    assert sin_poblacion["estatus_legal"] == []
    assert sin_poblacion["estatus_pendiente"] == ["VULNERABLE", "EN_PELIGRO"]


def test_ambito_desconocido_y_nota_no_se_descartan(analizar):
    entrada = {"nombre_cientifico": "Ejemplo especie", "estatus": ["LESRPE", "INVASORA"],
               "ambito_invasora": "Gran Canaria", "ambito": None}
    _, cita = analizar([entrada], [], {"species": "Ejemplo especie"})
    assert cita["estatus_legal"] == ["LESRPE"]
    assert cita["estatus_pendiente"] == ["INVASORA"]
    assert cita["estatus_fuera_ambito"] == []
    entrada.update({"ambito_invasora": "Canarias", "ambito": CANARIAS, "nota": "Verificar norma"})
    _, cita = analizar([entrada], [], {"species": "Ejemplo especie"})
    assert cita["estatus_pendiente"] == ["LESRPE", "INVASORA"]
    assert cita["estatus_fuera_ambito"] == []


def test_incertidumbre_que_cruza_la_caja_queda_pendiente(tmp_path, monkeypatch):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({
        "version": "fixture", "modo_cruce": "territorial_preliminar_v1",
        "especies": [{"nombre_cientifico": "Ejemplo especie", "estatus": ["INVASORA"], "ambito": CANARIAS}],
    }), encoding="utf-8")
    monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: [{
        "key": 1, "year": 2025, "species": "Ejemplo especie", "decimalLongitude": -13.251,
        "decimalLatitude": 28.5, "coordinateUncertaintyInMeters": 1000,
    }])
    salida = cribar(Point(-13.251, 28.5).buffer(0.001), 1000, ruta)
    cita = salida["ocurrencias"]["features"][0]["properties"]
    assert cita["region_aproximada"] == "CANARIAS"
    assert cita["estatus_legal"] == []
    assert cita["estatus_pendiente"] == ["INVASORA"]


def test_subespecie_no_aplica_sin_revision(analizar):
    entrada = {"nombre_cientifico": "Ejemplo especie", "speciesKey": 42, "estatus": ["VULNERABLE"]}
    fila = {"species": "Ejemplo especie", "scientificName": "Ejemplo especie subsp. minor",
            "taxonRank": "SUBSPECIES", "speciesKey": 42}
    _, cita = analizar([entrada], [], fila)
    assert cita["estatus_legal"] == []
    assert cita["estatus_pendiente"] == ["VULNERABLE"]
    _, sin_entrada = analizar([], [], fila)
    assert sin_entrada["estatus_legal"] == []


def test_inclusiones_explicitas_no_extienden_todo_el_genero(analizar):
    superiores = [{"rango": "genero", "nombre": "Cylindropuntia", "estatus": ["INVASORA"],
                   "especies_incluidas": ["Austrocylindropuntia cylindrica"]}]
    _, incluida = analizar([], superiores, {"species": "Austrocylindropuntia cylindrica",
                                            "genus": "Austrocylindropuntia"})
    assert incluida["estatus_legal"] == ["INVASORA"]
    _, no_incluida = analizar([], superiores, {"species": "Austrocylindropuntia distinta",
                                                "genus": "Austrocylindropuntia"})
    assert no_incluida["estatus_legal"] == []
    assert no_incluida["coincidencias_legales"] == []


def test_genero_incluido_con_familia_gbif_distinta_queda_pendiente(analizar):
    superiores = [{"rango": "familia", "nombre": "Ampullariidae", "estatus": ["INVASORA"],
                   "generos_incluidos": ["Pomacea"]}]
    _, incluida = analizar([], superiores, {"species": "Pomacea ejemplo", "genus": "Pomacea"})
    assert incluida["estatus_legal"] == ["INVASORA"]
    assert incluida["via_catalogo"] == "familia:Ampullariidae"
    _, cita = analizar([], superiores, {"species": "Pomacea ejemplo", "genus": "Pomacea", "family": "Otraidae"})
    assert cita["estatus_legal"] == []
    assert cita["estatus_pendiente"] == ["INVASORA"]


@pytest.mark.parametrize("regla", [
    {"excepciones": ["Sciurus vulgaris", "Sciurus vulgaris"]},
    {"excepciones": ["Sciurus"]},
    {"generos_incluidos": ["Vespa orientalis"]},
    {"generos_incluidos": ["Sciurus", "Sciurus"]},
    {"especies_incluidas": ["Sciurus"]},
    {"requiere_lista_manual": "sí"},
])
def test_reglas_superiores_invalidas(tmp_path, regla):
    ruta = tmp_path / "catalogo.json"
    ruta.write_text(json.dumps({"version": "1", "especies": [], "taxones_superiores": [
        {"rango": "familia", "nombre": "Sciuridae", "estatus": ["INVASORA"], **regla},
    ]}), encoding="utf-8")
    with pytest.raises(ErrorCribado, match="Reglas de taxón superior inválidas"):
        cargar_catalogo(ruta)

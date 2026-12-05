"""Conversión del catálogo legal con tablas y GBIF simulados."""

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from requests import ConnectionError
from shapely.geometry import Point

from cribado.servicio import cargar_catalogo, cribar
from herramientas import construir_catalogo as conversor


@pytest.fixture
def tablas(tmp_path, monkeypatch):
    monkeypatch.setattr(conversor, "CORRECCIONES_GBIF", tmp_path / "sin_correcciones.json")
    monkeypatch.setattr(conversor, "CATEGORIAS_PENDIENTES", tmp_path / "sin_categorias.json")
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
    taxonomia.append([9, "Diplazium caudatum", None, None, None, "Canarias", "Vulnerable", None, None])
    taxonomia.append([9, "Diplazium caudatum", None, None, None, "Península", "En peligro de extinción", None, None])
    taxonomia.append([10, "Marina ejemplo", None, None, None, "Mediterráneo", "LESRPE", None, None])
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
    hoja.append(["Fauna", "familia", "Familia Ejemplidae", None, "Canarias y todo el archipiélago balear", None, None, None, None])
    hoja.append(["Flora", "especie", "Otra invasora", None, "Gran Canaria", None, None, None, None])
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


def test_conversion_normaliza_ambitos_y_advierte_desconocidos(tablas, tmp_path):
    _, catalogo, avisos = _ejecutar(tablas, tmp_path)
    especies = {e["nombre_cientifico"]: e for e in catalogo["especies"]}
    assert especies["Invasora ejemplo"]["ambito"] == {"incluye": ["CANARIAS"], "excluye": []}
    assert especies["Otra invasora"]["ambito"] is None
    poblaciones = especies["Diplazium caudatum"]["poblaciones"]
    assert poblaciones == [
        {"poblacion": "Canarias", "estatus": "VULNERABLE",
         "ambito": {"incluye": ["CANARIAS"], "excluye": []}},
        {"poblacion": "Península", "estatus": "EN_PELIGRO",
         "ambito": {"incluye": ["PENINSULA"], "excluye": []}},
    ]
    assert especies["Marina ejemplo"]["poblaciones"][0]["ambito"] is None
    superior = next(t for t in catalogo["taxones_superiores"] if t["nombre"] == "Ejemplidae")
    assert superior["ambito"] == "Canarias y todo el archipiélago balear"
    assert superior["ambito_normalizado"] == {"incluye": ["CANARIAS", "BALEARES"], "excluye": []}
    desconocidos = {a["poblacion"] for a in avisos if a["motivo"] == "AMBITO_NO_NORMALIZABLE"}
    assert desconocidos == {"Mediterráneo", "Gran Canaria"}
    assert all("el motor no filtra" not in a["detalle"].lower()
               for a in avisos if a["motivo"] == "AMBITO_TERRITORIAL")


def test_conversor_cli_directo_sin_pythonpath(tablas, tmp_path):
    entrada, invasoras = tablas
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    resultado = subprocess.run(
        [sys.executable, "-X", "utf8", str(Path("herramientas") / "construir_catalogo.py"), str(entrada),
         "--invasoras", str(invasoras), "--salida", str(tmp_path / "salida.json"),
         "--revision", str(tmp_path / "revision.csv")],
        capture_output=True, text=True, encoding="utf-8", env=env, check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
    assert cargar_catalogo(tmp_path / "salida.json")[0]["especies"]


def test_reglas_curadas_y_cambio_en_fila_del_excel():
    filas, _ = conversor.leer_invasoras(Path("datos") / "catalogos" / "Tabla CEEEI_12112026.xlsx")
    sciuridae = next(f for f in filas if "Familia Sciuridae" in f["nombre"])
    superiores, avisos = [], []
    conversor.fusionar_invasoras({}, [sciuridae], None, None, None, avisos, superiores)
    assert superiores[0]["excepciones"] == ["Sciurus vulgaris", "Marmota marmota"]

    superiores, avisos = [], []
    conversor.fusionar_invasoras({}, [{**sciuridae, "obs": "Nueva observación"}],
                                 None, None, None, avisos, superiores)
    assert "excepciones" not in superiores[0]
    assert superiores[0]["requiere_revision_manual"]
    assert {a["motivo"] for a in avisos} >= {"REGLA_SUPERIOR_DESACTUALIZADA", "REQUIERE_REVISION_MANUAL"}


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
    assert catalogo["version"].endswith(" + GBIF")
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


def test_correccion_y_categoria_curadas_conservan_trazabilidad(tablas, tmp_path, monkeypatch):
    entrada, _ = tablas
    libro = load_workbook(entrada)
    libro[conversor.HOJA_TAXONOMIA]["G4"] = None
    libro.save(entrada)
    libro.close()
    correcciones = tmp_path / "correcciones.json"
    correcciones.write_text(json.dumps({"correcciones": [{
        "nombre_excel": "Invasora ejemplo", "nombre_aceptado": "Invasora aceptada",
        "speciesKey": 123, "motivo": "Sinonimia revisada", "fuente": "Fuente taxonómica",
    }]}), encoding="utf-8")
    categorias = tmp_path / "categorias.json"
    categorias.write_text(json.dumps({"categorias": [{
        "id_taxon": 2, "nombre_excel": "Lotus spectabilisSer.", "poblacion": "",
        "estatus": "VULNERABLE", "motivo": "Revisión manual", "fuente": "BOE",
    }]}), encoding="utf-8")
    monkeypatch.setattr(conversor, "CORRECCIONES_GBIF", correcciones)
    monkeypatch.setattr(conversor, "CATEGORIAS_PENDIENTES", categorias)
    salida, catalogo, avisos = _ejecutar(tablas, tmp_path)
    especies = {e["nombre_cientifico"]: e for e in catalogo["especies"]}
    assert especies["Invasora aceptada"]["speciesKey"] == 123
    assert "Sinonimia revisada" in especies["Invasora aceptada"]["nota"]
    assert especies["Lotus spectabilis"]["estatus"] == ["VULNERABLE"]
    assert "Revisión manual" in especies["Lotus spectabilis"]["nota"]
    assert {a["motivo"] for a in avisos} >= {"CORRECCION_GBIF", "CATEGORIA_CURADA"}
    assert not any(a["motivo"] == "SIN_CATEGORIA" and a["id_taxon"] == "2" for a in avisos)
    monkeypatch.setattr("cribado.servicio.consultar_gbif", lambda *args: [{
        "key": 1, "species": "Lotus spectabilis", "year": 2025,
        "decimalLongitude": -3.0, "decimalLatitude": 40.0, "coordinateUncertaintyInMeters": 10,
    }])
    cita = cribar(Point(-3, 40).buffer(0.001), 1000, salida)["ocurrencias"]["features"][0]["properties"]
    assert cita["estatus_legal"] == []
    assert cita["estatus_pendiente"] == ["VULNERABLE"]

    categorias.write_text(json.dumps({"categorias": [{
        "id_taxon": 2, "nombre_excel": "Lotus spectabilisSer.", "poblacion": "Canarias",
        "estatus": "LESRPE", "motivo": "Otra población", "fuente": "BOE",
    }]}), encoding="utf-8")
    _, catalogo, avisos = _ejecutar(tablas, tmp_path)
    assert "Lotus spectabilis" not in {e["nombre_cientifico"] for e in catalogo["especies"]}
    assert any(a["motivo"] == "SIN_CATEGORIA" and a["id_taxon"] == "2" for a in avisos)
    assert any(a["motivo"] == "CATEGORIA_NO_UTILIZADA" and a["id_taxon"] == "2" for a in avisos)


def test_categoria_curada_no_sobrescribe_categoria_existente(tablas, tmp_path, monkeypatch):
    categorias = tmp_path / "categorias.json"
    categorias.write_text(json.dumps({"categorias": [{
        "id_taxon": 2, "nombre_excel": "Lotus spectabilisSer.", "poblacion": "",
        "estatus": "LESRPE", "motivo": "Revisión manual", "fuente": "BOE",
    }]}), encoding="utf-8")
    monkeypatch.setattr(conversor, "CATEGORIAS_PENDIENTES", categorias)
    with pytest.raises(ValueError, match="ya tiene categoría"):
        _ejecutar(tablas, tmp_path)


def test_correccion_por_nombre_exige_coincidencia_exacta(monkeypatch):
    correccion = {"nombre_aceptado": "Ejemplo aceptado"}
    respuestas = []

    def consultar(nombre, cache, sesion):
        respuestas.append(nombre)
        return {"matchType": "FUZZY", "rank": "SPECIES", "speciesKey": 123}

    monkeypatch.setattr(conversor, "consultar_gbif", consultar)
    nombre, clave, pendiente, _ = conversor._resolver_gbif(
        "Ejemplo antiguo", ["Ejemplo antiguo"], correccion, object(), {})
    assert respuestas == ["Ejemplo aceptado"]
    assert (nombre, clave, pendiente) == ("Ejemplo aceptado", None, True)
    nombre, clave, pendiente, _ = conversor._resolver_gbif(
        "Ejemplo antiguo", ["Ejemplo antiguo"], correccion, None, None)
    assert (nombre, clave, pendiente) == ("Ejemplo aceptado", None, False)


@pytest.mark.parametrize(("campo", "entrada"), [
    ("correcciones", {"nombre_excel": "Ejemplo especie", "speciesKey": True, "motivo": "x", "fuente": "x"}),
    ("correcciones", {"nombre_excel": "Ejemplo especie", "nombre_aceptado": "Ejemplo", "motivo": "x", "fuente": "x"}),
    ("categorias", {"id_taxon": 1, "nombre_excel": "Ejemplo especie", "poblacion": "",
                    "estatus": "INVASORA", "motivo": "x", "fuente": "x"}),
])
def test_datos_curados_invalidos_se_rechazan(tmp_path, campo, entrada):
    ruta = tmp_path / "curados.json"
    ruta.write_text(json.dumps({campo: [entrada]}), encoding="utf-8")
    with pytest.raises(ValueError):
        (conversor.cargar_correcciones if campo == "correcciones" else conversor.cargar_categorias)(ruta)


def test_datos_curados_duplicados_se_rechazan(tmp_path):
    ruta = tmp_path / "correcciones.json"
    entrada = {"nombre_excel": "Ejemplo especie", "speciesKey": 123, "motivo": "x", "fuente": "x"}
    ruta.write_text(json.dumps({"correcciones": [entrada, {**entrada, "nombre_excel": "EJEMPLO ESPECIE"}]}),
                    encoding="utf-8")
    with pytest.raises(ValueError, match="duplicada"):
        conversor.cargar_correcciones(ruta)


def test_conversor_conserva_cache_si_gbif_falla(tablas, tmp_path, monkeypatch):
    class Respuesta:
        def raise_for_status(self):
            pass

        def json(self):
            return {"matchType": "NONE"}

    class Sesion:
        def __init__(self):
            self.headers = {}
            self.llamadas = 0

        def get(self, *args, **kwargs):
            self.llamadas += 1
            if self.llamadas > 1:
                raise ConnectionError("sin conexión")
            return Respuesta()

    monkeypatch.setattr("requests.Session", Sesion)
    monkeypatch.setattr(conversor.time, "sleep", lambda _: None)
    cache = tmp_path / "cache.json"
    with pytest.raises(RuntimeError, match="No se pudo consultar GBIF"):
        _ejecutar(tablas, tmp_path, "--gbif", "--cache", str(cache))
    assert json.loads(cache.read_text(encoding="utf-8"))["Carabus (Messocarabus) riffensis"]["matchType"] == "NONE"
    assert not (tmp_path / "catalogo.json").exists()


def test_comparacion_incluye_especies_superiores_y_poblaciones():
    canarias = {"incluye": ["CANARIAS"], "excluye": []}
    anterior = {
        "version": "anterior",
        "especies": [
            {"nombre_cientifico": "Ejemplo especie", "estatus": ["LESRPE", "VULNERABLE"],
             "poblaciones": [{"poblacion": "Canarias", "estatus": "LESRPE", "ambito": canarias}]},
            {"speciesKey": 5, "estatus": ["LESRPE"]},
        ],
        "taxones_superiores": [
            {"rango": "genero", "nombre": "Genera", "estatus": ["INVASORA"], "ambito": "Canarias"},
            {"rango": "familia", "nombre": "Familia", "estatus": ["INVASORA"]},
        ],
    }
    nuevo = {
        "version": "nuevo",
        "especies": [
            {"nombre_cientifico": "EJEMPLO ESPECIE", "estatus": ["LESRPE", "EN_PELIGRO"],
             "poblaciones": [{"poblacion": "Canarias", "estatus": "EN_PELIGRO", "ambito": canarias}]},
            {"nombre_cientifico": "Nueva especie", "estatus": ["INVASORA"]},
        ],
        "taxones_superiores": [
            {"rango": "genero", "nombre": "Genera", "estatus": ["INVASORA"], "ambito": "Baleares"},
            {"rango": "genero", "nombre": "Familia", "estatus": ["INVASORA"]},
        ],
    }
    informe = conversor.comparar_catalogos(anterior, nuevo)
    assert informe["resumen"] == {"alta": 2, "baja": 2, "cambio_categoria": 1, "cambio_ambito": 2}
    cambios = {(c["tipo"], c["rango"], c["nombre"]): c for c in informe["cambios"]}
    assert cambios[("baja", "especie", "speciesKey:5")]["anterior"]["estatus"] == ["LESRPE"]
    assert cambios[("cambio_categoria", "especie", "EJEMPLO ESPECIE")]["nuevo"] == ["EN_PELIGRO", "LESRPE"]
    ambito = cambios[("cambio_ambito", "especie", "EJEMPLO ESPECIE")]
    assert ambito["anterior"]["poblaciones"][0]["estatus"] == "LESRPE"
    assert ambito["nuevo"]["poblaciones"][0]["estatus"] == "EN_PELIGRO"
    assert cambios[("cambio_ambito", "genero", "Genera")]["nuevo"]["texto"] == "Baleares"


def test_comparacion_ignora_orden_y_detecta_ambito_presente():
    especie = {"nombre_cientifico": "Ejemplo especie", "estatus": ["LESRPE", "VULNERABLE"],
               "ambito": {"incluye": ["CANARIAS", "BALEARES"], "excluye": []},
               "poblaciones": [{"poblacion": "Canarias", "estatus": "LESRPE"},
                               {"poblacion": "Baleares", "estatus": "VULNERABLE"}]}
    otra = {**especie, "estatus": list(reversed(especie["estatus"])),
            "ambito": {"incluye": ["BALEARES", "CANARIAS"], "excluye": []},
            "poblaciones": list(reversed(especie["poblaciones"]))}
    anterior = {"version": "1", "especies": [especie]}
    nuevo = {"version": "2", "especies": [otra]}
    assert conversor.comparar_catalogos(anterior, nuevo)["cambios"] == []
    otra.pop("ambito")
    assert conversor.comparar_catalogos(anterior, nuevo)["resumen"]["cambio_ambito"] == 1


def test_cli_comparar_guarda_e_imprime_informe(tablas, tmp_path, capsys):
    _, catalogo, _ = _ejecutar(tablas, tmp_path)
    capsys.readouterr()
    anterior = tmp_path / "anterior.json"
    catalogo["version"] = "anterior"
    catalogo["especies"][0]["estatus"] = ["LESRPE"]
    anterior.write_text(json.dumps(catalogo, ensure_ascii=False), encoding="utf-8")
    contenido_anterior = anterior.read_bytes()
    salida, _, _ = _ejecutar(tablas, tmp_path, "--comparar", str(anterior))
    informe = json.loads(salida.with_suffix(".comparacion.json").read_text(encoding="utf-8"))
    assert informe["version_anterior"] == "anterior"
    assert informe["resumen"] == {"alta": 0, "baja": 0, "cambio_categoria": 1, "cambio_ambito": 0}
    assert informe["cambios"][0]["nombre"] == "Carabus riffensis"
    assert '"cambio_categoria"' in capsys.readouterr().out
    assert anterior.read_bytes() == contenido_anterior


def test_cli_comparar_catalogo_antiguo_sin_campos_opcionales(tablas, tmp_path):
    anterior = tmp_path / "antiguo.json"
    anterior.write_text(json.dumps({
        "version": "antiguo", "especies": [{"nombre_cientifico": "CARABUS RIFFENSIS", "estatus": ["EN_PELIGRO"]}],
    }), encoding="utf-8")
    salida, _, _ = _ejecutar(tablas, tmp_path, "--comparar", str(anterior))
    informe = json.loads(salida.with_suffix(".comparacion.json").read_text(encoding="utf-8"))
    assert informe["resumen"]["baja"] == 0
    assert not any(c["nombre"] == "Carabus riffensis" for c in informe["cambios"])
    assert informe["resumen"]["alta"] > 0


def test_cli_comparar_rechaza_entrada_invalida_y_rutas_solapadas(tablas, tmp_path, capsys):
    entrada, invasoras = tablas
    anterior = tmp_path / "anterior.json"
    anterior.write_text(json.dumps({"version": "1", "especies": [], "taxones_superiores": [
        {"rango": "genero", "nombre": "Genero", "estatus": ["INVASORA"]},
        {"rango": "genero", "nombre": "genero", "estatus": ["INVASORA"]},
    ]}), encoding="utf-8")
    contenido = anterior.read_bytes()
    with pytest.raises(SystemExit) as error:
        conversor.main([str(entrada), "--comparar", str(anterior), "--salida", str(tmp_path / "salida.json")])
    assert error.value.code == 2
    assert "Taxón duplicado al comparar" in capsys.readouterr().err
    assert not (tmp_path / "salida.json").exists()
    with pytest.raises(SystemExit) as error:
        conversor.main([str(entrada), "--invasoras", str(invasoras),
                        "--comparar", str(anterior), "--salida", str(anterior)])
    assert error.value.code == 2
    assert "rutas distintas" in capsys.readouterr().err
    assert anterior.read_bytes() == contenido
    salida = tmp_path / "catalogo.json"
    informe_anterior = salida.with_suffix(".comparacion.json")
    informe_anterior.write_bytes(contenido)
    with pytest.raises(SystemExit) as error:
        conversor.main([str(entrada), "--comparar", str(informe_anterior), "--salida", str(salida)])
    assert error.value.code == 2
    assert "rutas distintas" in capsys.readouterr().err
    assert informe_anterior.read_bytes() == contenido

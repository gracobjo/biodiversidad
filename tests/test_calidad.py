"""Issues, duplicados y coordenadas atípicas, con la muestra de tests/fixtures/calidad.json."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

from exportacion_gbif import exportar_mapa_html
from kpis.atipicos import MOTIVO_LEJOS, MOTIVO_PAIS, listar
from kpis.catalogo_issues import GRAVES, describir, traducir, unir_codigos
from kpis.duplicados import grupos
from kpis.filtros import FiltroKpi
from kpis.issues import por_codigo, por_dataset, por_gravedad
from models import Ocurrencia
from repository import BiodiversidadRepository

_FIXTURA = Path(__file__).parent / "fixtures" / "calidad.json"
_MIGRACION = Path(__file__).resolve().parents[1] / "migraciones" / "001_issues_ocurrencia.py"


def _cargar(sesion) -> tuple[BiodiversidadRepository, dict]:
    datos = json.loads(_FIXTURA.read_text(encoding="utf-8"))
    repo = BiodiversidadRepository(sesion)
    repo.upsert_taxon(datos["taxon"])
    repo.upsert_organizaciones(datos["organizaciones"])
    repo.upsert_datasets(datos["datasets"])
    repo.upsert_ocurrencias(datos["ocurrencias"])
    sesion.expire_all()
    return repo, datos


def test_el_upsert_guarda_los_codigos_separados_por_comas(sesion):
    repo, _datos = _cargar(sesion)
    fila = sesion.get(Ocurrencia, 9101)
    assert fila is not None
    assert fila.issues == "COORDINATE_ROUNDED,TAXON_MATCH_FUZZY"
    assert traducir("ZERO_COORDINATE").gravedad == "grave"
    assert "ZERO_COORDINATE" in GRAVES
    assert "Coordenada redondeada (aviso)" in describir(fila.issues)


def test_la_muestra_real_tambien_rellena_issues(repo, muestra):
    con_issues = next(fila for fila in muestra["ocurrencias"] if fila.get("issues"))
    guardada = repo.session.get(Ocurrencia, con_issues["key"])
    assert guardada is not None
    assert guardada.issues == unir_codigos(con_issues)


def test_issues_por_codigo_gravedad_y_dataset(sesion):
    repo, datos = _cargar(sesion)
    codigos = {fila.codigo: fila.total for fila in por_codigo(repo.session)}
    esperados: dict[str, int] = {}
    for crudo in datos["ocurrencias"]:
        for codigo in set(crudo.get("issues") or []):
            esperados[codigo] = esperados.get(codigo, 0) + 1
    assert codigos == esperados
    gravedades = {fila.gravedad: fila.total for fila in por_gravedad(repo.session)}
    assert gravedades["grave"] == 1
    assert gravedades["aviso"] >= 1
    datasets = por_dataset(repo.session)
    assert datasets[0].titulo == "Trampeos norte"
    assert datasets[0].graves == 1


def test_duplicado_conserva_el_de_menos_incertidumbre_o_el_que_tiene_foto(sesion):
    repo, _datos = _cargar(sesion)
    encontrados = grupos(repo.session)
    assert len(encontrados) == 1
    grupo = encontrados[0]
    assert {miembro.occurrence_key for miembro in grupo.miembros} == {9106, 9107}
    assert grupo.conservado().occurrence_key == 9107
    assert repo.contar_ocurrencias(paises=None, solo_lobo_silvestre=False) == 8
    assert repo.contar_ocurrencias(paises=None, solo_lobo_silvestre=False, excluir_duplicados=True) == 7
    claves = {
        fila.occurrence_key
        for fila in repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, excluir_duplicados=True)
    }
    assert 9107 in claves
    assert 9106 not in claves
    pares = __import__("kpis.duplicados", fromlist=["pares_de_datasets"]).pares_de_datasets(repo.session)
    assert pares[0].dataset_a == "Trampeos norte"
    assert pares[0].dataset_b == "Trampeos sur"
    assert pares[0].grupos == 1


def test_punto_lejano_y_punto_fuera_del_pais_sin_gadm(sesion):
    repo, _datos = _cargar(sesion)
    marcados = {(punto.occurrence_key, punto.motivo) for punto in listar(repo.session)}
    assert (9105, MOTIVO_LEJOS) in marcados
    assert (9108, MOTIVO_PAIS) in marcados
    assert (9101, MOTIVO_LEJOS) not in marcados
    assert repo.contar_ocurrencias(paises=None, solo_lobo_silvestre=False, excluir_graves=True) == 7


def test_el_mapa_pinta_los_atipicos_en_una_capa(tmp_path):
    tabla = pd.DataFrame(
        [
            {
                "occurrence_key": 1,
                "scientificName": "Lynx test",
                "countryCode": "ES",
                "year": 2024,
                "comunidad_gadm": "Madrid",
                "basisOfRecord": "HUMAN_OBSERVATION",
                "decimalLatitude": 40.4,
                "decimalLongitude": -3.7,
                "url_imagen": None,
                "gbif_url": "https://www.gbif.org/occurrence/1",
                "atipico": False,
            },
            {
                "occurrence_key": 2,
                "scientificName": "Lynx test",
                "countryCode": "ES",
                "year": 2024,
                "comunidad_gadm": "Madrid",
                "basisOfRecord": "HUMAN_OBSERVATION",
                "decimalLatitude": 64.0,
                "decimalLongitude": 16.0,
                "url_imagen": None,
                "gbif_url": "https://www.gbif.org/occurrence/2",
                "atipico": True,
            },
        ]
    )
    destino, puntos, _recortado = exportar_mapa_html(tabla, tmp_path / "mapa.html")
    html = destino.read_text(encoding="utf-8")
    assert puntos == 2
    assert "Coordenadas at\\u00edpicas" in html or "Coordenadas atípicas" in html
    assert "#ee9b00" in html
    assert "feature_group" in html
    sin_marca = tabla.drop(columns=["atipico"])
    destino_plano, _, _ = exportar_mapa_html(sin_marca, tmp_path / "mapa_plano.html")
    plano = destino_plano.read_text(encoding="utf-8")
    assert "Coordenadas at" not in plano
    assert "#ee9b00" not in plano


def test_la_migracion_crea_la_columna_y_rellena_desde_el_json():
    spec = importlib.util.spec_from_file_location("migracion_issues", _MIGRACION)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    motor = create_engine("sqlite:///:memory:")
    with motor.begin() as conexion:
        conexion.execute(text("CREATE TABLE ocurrencias (occurrence_key INTEGER PRIMARY KEY, raw_json TEXT)"))
        conexion.execute(
            text("INSERT INTO ocurrencias (occurrence_key, raw_json) VALUES (1, :raw)"),
            {"raw": json.dumps({"issues": ["ZERO_COORDINATE", "ZERO_COORDINATE"]})},
        )
    assert modulo.aplicar(motor) == 1
    with motor.connect() as conexion:
        assert conexion.execute(text("SELECT issues FROM ocurrencias")).scalar() == "ZERO_COORDINATE"
    assert modulo.aplicar(motor) == 0


def test_excluir_graves_entra_en_el_filtro_kpi():
    filtro = FiltroKpi(excluir_graves=True, excluir_duplicados=True)
    assert filtro.excluir_graves is True
    assert filtro.excluir_duplicados is True

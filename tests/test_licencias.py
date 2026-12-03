"""Normalizador, migración 010 e ingesta de la licencia del registro."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from datetime import datetime

from galeria_imagenes import foto_permitida
from kpis.filtros import FiltroKpi, aplicar
from kpis.publicadores import texto_exclusion_licencia
from licencias import normalizar_licencia
from models import Ocurrencia, Taxon
from repository import BiodiversidadRepository
from servicio_ingesta import filas_dwca_a_registros, filas_simple_csv_a_registros

_RUTA = Path(__file__).resolve().parents[1] / "migraciones" / "010_licencia_ocurrencia.py"
_spec = importlib.util.spec_from_file_location("mig010", _RUTA)
_mig = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(_mig)


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("http://creativecommons.org/licenses/by/4.0/legalcode", "CC-BY"),
        ("https://creativecommons.org/licenses/by/4.0/", "CC-BY"),
        ("http://creativecommons.org/licenses/by/3.0/legalcode", "CC-BY"),
        ("https://creativecommons.org/licenses/by/1.0/", "CC-BY"),
        ("http://creativecommons.org/licenses/by-nc/4.0/legalcode", "CC-BY-NC"),
        ("https://creativecommons.org/licenses/by-nc/4.0/", "CC-BY-NC"),
        ("http://creativecommons.org/publicdomain/zero/1.0/legalcode", "CC0"),
        ("https://creativecommons.org/publicdomain/zero/1.0/", "CC0"),
        ("CC_BY_4_0", "CC-BY"),
        ("CC_BY_NC_4_0", "CC-BY-NC"),
        ("CC0_1_0", "CC0"),
        ("CC BY 4.0", "CC-BY"),
        ("cc by-nc 4.0", "CC-BY-NC"),
        ("CC-BY", "CC-BY"),
        ("", "DESCONOCIDA"),
        (None, "DESCONOCIDA"),
        ("UNSPECIFIED", "DESCONOCIDA"),
        ("unsupported", "DESCONOCIDA"),
        ("CC BY-SA 4.0", "OTRA"),
        ("CC BY-ND 4.0", "OTRA"),
        ("CC BY-NC-ND 4.0", "OTRA"),
        ("copyright", "OTRA"),
        ("All rights reserved", "OTRA"),
        ("algo raro", "OTRA"),
    ],
)
def test_normalizar_licencia(valor, esperado):
    assert normalizar_licencia(valor) == esperado


def test_normalizar_no_lanza_con_un_valor_raro():
    assert normalizar_licencia({"no": "es texto"}) == "OTRA"
    assert normalizar_licencia(12) == "OTRA"


def _motor_vacio():
    return create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)


def test_migracion_rellena_desde_raw_json_y_es_idempotente():
    motor = _motor_vacio()
    with motor.begin() as conexion:
        conexion.execute(
            text(
                "CREATE TABLE ocurrencias ("
                "occurrence_key INTEGER PRIMARY KEY, raw_json TEXT, licencia TEXT)"
            )
        )
        conexion.execute(
            text("INSERT INTO ocurrencias (occurrence_key, raw_json, licencia) VALUES (1, :raw, NULL)"),
            {"raw": json.dumps({"license": "http://creativecommons.org/licenses/by/4.0/legalcode"})},
        )
        conexion.execute(
            text("INSERT INTO ocurrencias (occurrence_key, raw_json, licencia) VALUES (2, :raw, NULL)"),
            {"raw": json.dumps({})},
        )
        conexion.execute(
            text("INSERT INTO ocurrencias (occurrence_key, raw_json, licencia) VALUES (3, NULL, NULL)")
        )
    assert _mig.aplicar(motor) == 3
    with motor.connect() as conexion:
        filas = dict(conexion.execute(text("SELECT occurrence_key, licencia FROM ocurrencias")).all())
    assert filas[1] == "CC-BY"
    assert filas[2] == "DESCONOCIDA"
    assert filas[3] == "DESCONOCIDA"
    assert _mig.aplicar(motor) == 0


def test_migracion_crea_la_columna_y_rellena_por_lotes(monkeypatch):
    monkeypatch.setattr(_mig, "LOTE", 2)
    motor = _motor_vacio()
    with motor.begin() as conexion:
        conexion.execute(text("CREATE TABLE ocurrencias (occurrence_key INTEGER PRIMARY KEY, raw_json TEXT)"))
        for clave in range(1, 6):
            conexion.execute(
                text("INSERT INTO ocurrencias (occurrence_key, raw_json) VALUES (:c, :raw)"),
                {"c": clave, "raw": json.dumps({"license": "CC0"})},
            )
    assert _mig.aplicar(motor) == 5
    with motor.connect() as conexion:
        n = conexion.execute(text("SELECT COUNT(*) FROM ocurrencias WHERE licencia = 'CC0'")).scalar()
    assert n == 5
    assert _mig.aplicar(motor) == 0


def test_busqueda_guarda_y_actualiza_la_licencia(sesion: Session):
    repo = BiodiversidadRepository(sesion)
    repo.upsert_ocurrencias(
        [
            {
                "key": 501,
                "scientificName": "Lynx pardinus",
                "license": "https://creativecommons.org/licenses/by/4.0/legalcode",
            }
        ]
    )
    sesion.flush()
    occ = sesion.get(Ocurrencia, 501)
    assert occ is not None
    assert occ.license.endswith("/by/4.0/legalcode")
    assert occ.licencia == "CC-BY"
    repo.upsert_ocurrencias(
        [
            {
                "key": 501,
                "scientificName": "Lynx pardinus",
                "license": "CC_BY_NC_4_0",
            }
        ]
    )
    sesion.flush()
    sesion.refresh(occ)
    assert occ.licencia == "CC-BY-NC"
    assert occ.license == "CC_BY_NC_4_0"


def test_dwca_y_simple_csv_guardan_la_licencia(sesion: Session):
    repo = BiodiversidadRepository(sesion)
    dwca = pd.DataFrame(
        [
            {
                "gbifID": "502",
                "scientificName": "Lynx pardinus",
                "license": "http://creativecommons.org/licenses/by-nc/4.0/",
                "decimalLatitude": "37.1",
                "decimalLongitude": "-6.4",
            }
        ]
    )
    repo.upsert_ocurrencias(filas_dwca_a_registros(dwca))
    simple = pd.DataFrame(
        [
            {
                "gbifID": "503",
                "scientificName": "Lynx pardinus",
                "license": "http://creativecommons.org/publicdomain/zero/1.0/legalcode",
            }
        ]
    )
    repo.upsert_ocurrencias(filas_simple_csv_a_registros(simple))
    sesion.flush()
    assert sesion.get(Ocurrencia, 502).licencia == "CC-BY-NC"
    assert sesion.get(Ocurrencia, 503).licencia == "CC0"
    assert sesion.get(Ocurrencia, 502).raw_json["license"].endswith("/by-nc/4.0/")


def _contar(sesion: Session, filtro: FiltroKpi) -> int:
    return sesion.scalar(aplicar(select(func.count()).select_from(Ocurrencia), sesion, filtro)) or 0


def _cargar_mezcla(sesion: Session) -> None:
    sesion.add(
        Taxon(
            taxon_key=2435261,
            scientific_name="Lynx pardinus",
            canonical_name="Lynx pardinus",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
            iucn_categoria="VU",
        )
    )
    sesion.flush()
    BiodiversidadRepository(sesion).upsert_ocurrencias(
        [
            {"key": 1, "speciesKey": 2435261, "taxonKey": 2435261, "year": 2020, "countryCode": "ES", "license": "CC BY 4.0", "scientificName": "Lynx pardinus"},
            {"key": 2, "speciesKey": 2435261, "taxonKey": 2435261, "year": 2020, "countryCode": "ES", "license": "http://creativecommons.org/publicdomain/zero/1.0/legalcode", "scientificName": "Lynx pardinus"},
            {"key": 3, "speciesKey": 2435261, "taxonKey": 2435261, "year": 2020, "countryCode": "ES", "license": "http://creativecommons.org/licenses/by-nc/4.0/", "scientificName": "Lynx pardinus"},
            {"key": 4, "speciesKey": 2435261, "taxonKey": 2435261, "year": 2020, "countryCode": "ES", "license": "copyright", "scientificName": "Lynx pardinus"},
            {"key": 5, "speciesKey": 2435261, "taxonKey": 2435261, "year": 2020, "countryCode": "ES", "scientificName": "Lynx pardinus"},
            {"key": 6, "speciesKey": 2435261, "taxonKey": 2435261, "year": 2010, "countryCode": "ES", "license": "CC0", "scientificName": "Lynx pardinus"},
            {"key": 7, "speciesKey": 2435261, "taxonKey": 2435261, "year": 2020, "countryCode": "ES", "license": "CC BY 4.0", "specificEpithet": "familiaris", "scientificName": "Canis familiaris"},
            {"key": 8, "speciesKey": 2435261, "taxonKey": 2435261, "year": 2020, "countryCode": "ES", "license": "CC BY 4.0", "issues": ["ZERO_COORDINATE"], "scientificName": "Lynx pardinus"},
            {"key": 9, "speciesKey": 2435261, "taxonKey": 2435261, "year": 2020, "countryCode": "ES", "license": "CC BY-NC 4.0", "scientificName": "Lynx pardinus"},
        ]
    )
    sesion.flush()
    sesion.get(Ocurrencia, 9).retirado_en = datetime(2026, 1, 1)
    sesion.flush()


def test_uso_comercial_deja_solo_cc0_y_cc_by_y_desglosa(sesion: Session):
    _cargar_mezcla(sesion)
    base = FiltroKpi(paises=("ES",), anio_min=2020, anio_max=2020, excluir_retirados=False)
    assert _contar(sesion, base) == 8
    comercial = FiltroKpi(paises=("ES",), anio_min=2020, anio_max=2020, excluir_retirados=False, uso="comercial")
    assert _contar(sesion, comercial) == 4
    assert texto_exclusion_licencia(sesion, comercial) == (
        "Excluidos por licencia: 4 (CC BY-NC: 2, desconocida: 1, otra: 1)"
    )
    assert texto_exclusion_licencia(sesion, base) == ""


def test_uso_comercial_se_combina_con_el_resto_de_filtros(sesion: Session):
    _cargar_mezcla(sesion)
    filtro = FiltroKpi(
        paises=("ES",),
        anio_min=2020,
        anio_max=2020,
        excluir_retirados=True,
        excluir_domesticas=True,
        excluir_graves=True,
        solo_amenazadas=True,
        uso="comercial",
    )
    assert _contar(sesion, filtro) == 2
    assert texto_exclusion_licencia(sesion, filtro) == (
        "Excluidos por licencia: 3 (CC BY-NC: 1, desconocida: 1, otra: 1)"
    )
    assert _contar(sesion, FiltroKpi(paises=("ES",), anio_min=2020, anio_max=2020, uso="todo")) == 7


def test_publicadores_incluye_la_tabla_de_licencias(sesion: Session):
    from kpis.vista import filas_indicador

    _cargar_mezcla(sesion)
    nodos, estado = filas_indicador(
        "publicadores",
        sesion,
        FiltroKpi(paises=("ES",), anio_min=2020, anio_max=2020, excluir_retirados=False, uso="comercial"),
    )
    titulos = [nodo.titulo for nodo in nodos]
    assert "Licencia de los registros" in titulos
    assert "Excluidos por licencia:" in estado


def test_informe_comercial_cita_la_licencia_y_la_tabla(sesion: Session, tmp_path):
    from unittest.mock import patch

    from informes.generar import generar_informe

    _cargar_mezcla(sesion)
    destino = tmp_path / "informe.html"
    with patch("informes.generar.paneles_base64", return_value=[]):
        with patch("informes.generar._mapa_srcdoc", return_value=""):
            with patch("informes.generar.cargar_miniatura", side_effect=RuntimeError("sin red")):
                generar_informe(
                    sesion,
                    FiltroKpi(paises=("ES",), anio_min=2020, anio_max=2020, uso="comercial"),
                    destino=destino,
                )
    html = destino.read_text(encoding="utf-8")
    assert html.count("Licencia de los registros") >= 2
    assert "Datos de GBIF con licencia CC0 o CC BY; se cita a los publicadores como exige la licencia" in html
    assert "CC-BY" in html


def test_exportar_sqlite_uso_comercial(sesion: Session, tmp_path):
    from contextlib import contextmanager

    from herramientas.exportar_sqlite import exportar

    _cargar_mezcla(sesion)

    @contextmanager
    def _origen():
        yield sesion

    destino = tmp_path / "comercial.sqlite"
    resultado = exportar(
        destino,
        [FiltroKpi(paises=("ES",), uso="comercial", excluir_retirados=False)],
        sesion_origen=_origen(),
    )
    assert resultado["registros"] == 5
    motor = create_engine(f"sqlite:///{destino.resolve().as_posix()}")
    with motor.connect() as conexion:
        codigos = {
            fila[0]
            for fila in conexion.execute(text("SELECT DISTINCT licencia FROM ocurrencias")).all()
        }
    assert codigos <= {"CC0", "CC-BY"}
    assert "CC-BY-NC" not in codigos


def test_foto_cc_by_nc_no_se_muestra_en_uso_comercial():
    url = "http://creativecommons.org/licenses/by-nc/4.0/"
    assert foto_permitida(url, "todo") is True
    assert foto_permitida(url, "comercial") is False
    assert foto_permitida("http://creativecommons.org/licenses/by/4.0/", "comercial") is True

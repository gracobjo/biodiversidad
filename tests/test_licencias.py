"""Normalizador, migración 010 e ingesta de la licencia del registro."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from licencias import normalizar_licencia
from models import Ocurrencia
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

"""La URL se elige sin abrir MySQL, y el motor de pruebas es el inyectado."""

from __future__ import annotations

import importlib
import warnings

import pytest

import database
from db_config import url_base_datos, url_mysql


def test_get_engine_es_el_inyectado(motor):
    assert database.get_engine() is motor
    assert database.get_engine().dialect.name == "sqlite"


def test_db_url_de_sqlite_se_resuelve_en_la_raiz(monkeypatch):
    monkeypatch.setenv("DB_URL", "sqlite:///datos/gbif_biodiversidad.sqlite")
    url = url_base_datos()
    assert url.startswith("sqlite:///")
    assert url.endswith("datos/gbif_biodiversidad.sqlite")
    assert ":memory:" not in url


def test_sin_db_url_construye_mysql(monkeypatch):
    monkeypatch.delenv("DB_URL", raising=False)
    monkeypatch.setenv("DB_USER", "ana")
    monkeypatch.setenv("DB_PASSWORD", "p@ss")
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "3306")
    monkeypatch.setenv("DB_NAME", "gbif_biodiversidad")
    url = url_base_datos()
    assert url == url_mysql(
        {"user": "ana", "password": "p@ss", "host": "localhost", "port": "3306", "database": "gbif_biodiversidad"}
    )
    assert url.startswith("mysql+mysqlconnector://ana:p%40ss@localhost:3306/gbif_biodiversidad")


def test_memoria_no_se_reescribe(monkeypatch):
    monkeypatch.setenv("DB_URL", "sqlite:///:memory:")
    assert url_base_datos() == "sqlite:///:memory:"


def test_modulos_sqlite_manual_estan_obsoletos():
    nombres = (
        "db_sqlite_config",
        "gbif_biodiversidad_sqlite",
        "guardar_en_sqlite",
        "consulta_gbif_sqlite",
        "ingesta_gbif_sqlite",
    )
    for nombre in nombres:
        with warnings.catch_warnings(record=True) as avisos:
            warnings.simplefilter("always")
            modulo = importlib.import_module(nombre)
            importlib.reload(modulo)
        assert any(issubclass(aviso.category, DeprecationWarning) for aviso in avisos), nombre


def test_crear_tablas_sobre_el_motor_inyectado():
    from herramientas.crear_bd import crear

    url = crear()
    assert "sqlite" in url
    assert "gbif_biodiversidad" not in url or ":memory:" in url or url.startswith("sqlite")

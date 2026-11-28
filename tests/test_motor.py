"""La URL se elige sin abrir MySQL, y el motor de pruebas es el inyectado."""

from __future__ import annotations

import importlib
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

import database
from db_config import url_base_datos, url_mysql

_RAIZ = Path(__file__).resolve().parents[1]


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


def test_db_url_se_usa_tal_cual(monkeypatch):
    url = "mysql+mysqlconnector://u:p%40%3A%2F@localhost:3306/gbif_biodiversidad?charset=utf8mb4"
    monkeypatch.setenv("DB_URL", url)
    assert url_base_datos() == url


def test_password_escapa_arroba_dos_puntos_y_barra(monkeypatch):
    monkeypatch.delenv("DB_URL", raising=False)
    monkeypatch.setenv("DB_USER", "ana")
    monkeypatch.setenv("DB_PASSWORD", "a@b:c/d")
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "3306")
    monkeypatch.setenv("DB_NAME", "gbif_biodiversidad")
    url = url_base_datos()
    assert "a%40b%3Ac%2Fd" in url
    assert "a@b:c/d" not in url.split("@localhost")[0]


def test_importar_no_conecta_configurar_cambia_destino_y_hay_rollback():
    script = r"""
import sys
from pathlib import Path
sys.path.insert(0, "src")
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
import database
from database import configurar_engine, get_engine, get_session
from models import Base, Taxon

assert database._engine is None

uno = Path("datos") / "_motor_a.sqlite"
dos = Path("datos") / "_motor_b.sqlite"
uno.parent.mkdir(exist_ok=True)
for ruta in (uno, dos):
    if ruta.exists():
        ruta.unlink()

configurar_engine(f"sqlite:///{uno.resolve().as_posix()}")
Base.metadata.create_all(get_engine())
with get_session() as sesion:
    sesion.add(Taxon(taxon_key=1, scientific_name="Uno"))
assert get_engine().url.database.endswith("_motor_a.sqlite")

configurar_engine(f"sqlite:///{dos.resolve().as_posix()}")
Base.metadata.create_all(get_engine())
with get_session() as sesion:
    assert sesion.scalar(select(func.count()).select_from(Taxon)) == 0
try:
    with get_session() as sesion:
        sesion.add(Taxon(taxon_key=2, scientific_name="Dos"))
        raise RuntimeError("corta")
except RuntimeError:
    pass
with get_session() as sesion:
    assert sesion.scalar(select(func.count()).select_from(Taxon)) == 0

configurar_engine(f"sqlite:///{uno.resolve().as_posix()}")
with get_session() as sesion:
    assert sesion.scalar(select(func.count()).select_from(Taxon)) == 1
print("ok")
"""
    try:
        resultado = subprocess.run(
            [sys.executable, "-c", script],
            cwd=_RAIZ,
            capture_output=True,
            text=True,
            check=False,
        )
        assert resultado.returncode == 0, resultado.stderr + resultado.stdout
    finally:
        for nombre in ("_motor_a.sqlite", "_motor_b.sqlite"):
            ruta = _RAIZ / "datos" / nombre
            if ruta.exists():
                ruta.unlink()


def test_crear_tablas_sobre_el_motor_inyectado():
    from herramientas.crear_bd import crear

    url = crear()
    assert "sqlite" in url
    assert "gbif_biodiversidad" not in url or ":memory:" in url or url.startswith("sqlite")

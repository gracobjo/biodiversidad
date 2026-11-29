"""AppTest del cuadro de mando y exportación SQLite de publicación."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from streamlit.testing.v1 import AppTest

from herramientas.exportar_sqlite import exportar
from herramientas.migrar import listar_scripts, pendientes
from kpis.filtros import FiltroKpi
from models import Base, MigracionAplicada, Ocurrencia, Taxon
from repository import BiodiversidadRepository

_RAIZ = Path(__file__).resolve().parents[1]
_FIXTURA = Path(__file__).parent / "fixtures" / "gbif_muestra.json"
_PAGINAS = [
    _RAIZ / "app_web.py",
    _RAIZ / "pages" / "1_Resumen.py",
    _RAIZ / "pages" / "2_Consultar.py",
    _RAIZ / "pages" / "3_Mapa.py",
    _RAIZ / "pages" / "4_Indicadores.py",
    _RAIZ / "pages" / "5_Galeria.py",
    _RAIZ / "pages" / "6_Informe.py",
    _RAIZ / "pages" / "7_Ingestas.py",
]


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _anotar_migraciones(session: Session) -> None:
    for nombre in listar_scripts():
        session.merge(MigracionAplicada(nombre=nombre, aplicada_en=_ahora()))


def _poblar(session: Session, muestra: dict) -> None:
    repo = BiodiversidadRepository(session)
    repo.upsert_taxon(muestra["taxon"])
    repo.upsert_organizaciones(muestra["organizaciones"])
    repo.upsert_datasets(muestra["datasets"])
    repo.upsert_ocurrencias(muestra["ocurrencias"])
    _anotar_migraciones(session)
    session.commit()


@pytest.fixture()
def sqlite_prueba(tmp_path, monkeypatch) -> Path:
    """Base de archivo con la muestra y migraciones anotadas; DB_URL apunta a ella."""
    ruta = tmp_path / "prueba_web.sqlite"
    url = f"sqlite:///{ruta.resolve().as_posix()}"
    motor = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    muestra = json.loads(_FIXTURA.read_text(encoding="utf-8"))
    with Session(motor) as session:
        _poblar(session, muestra)
    motor.dispose()
    monkeypatch.setenv("DB_URL", url)
    # Evita que un secrets.toml local robe la URL en la máquina del desarrollador.
    monkeypatch.setattr(
        "web.arranque.url_conexion",
        lambda: url,
        raising=False,
    )
    def _sin_red(*_a, **_k):
        raise RuntimeError("sin red en pruebas")

    monkeypatch.setattr("galeria_imagenes.cargar_miniatura", _sin_red, raising=False)
    import streamlit as st

    st.cache_data.clear()
    st.cache_resource.clear()
    return ruta


def _limpiar_caches() -> None:
    import streamlit as st

    st.cache_data.clear()
    st.cache_resource.clear()


@pytest.mark.parametrize("script", _PAGINAS, ids=[p.name for p in _PAGINAS])
def test_cada_pagina_carga_sin_excepciones(sqlite_prueba, script):
    _limpiar_caches()
    at = AppTest.from_file(str(script), default_timeout=60)
    at.run()
    assert not at.exception, f"{script}: {at.exception}"


def test_filtro_en_query_params_cambia_el_total(sqlite_prueba):
    _limpiar_caches()
    at = AppTest.from_file(str(_RAIZ / "app_web.py"), default_timeout=60)
    at.run()
    assert not at.exception
    total_sin = at.metric[0].value

    at.query_params["desde"] = "2025"
    at.query_params["hasta"] = "2025"
    at.run()
    assert not at.exception
    total_con = at.metric[0].value
    assert total_con != total_sin


def test_migracion_pendiente_detiene_la_app(tmp_path, monkeypatch):
    ruta = tmp_path / "sin_migrar.sqlite"
    url = f"sqlite:///{ruta.resolve().as_posix()}"
    motor = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    motor.dispose()
    monkeypatch.setenv("DB_URL", url)
    monkeypatch.setattr("web.arranque.url_conexion", lambda: url, raising=False)
    _limpiar_caches()

    at = AppTest.from_file(str(_RAIZ / "app_web.py"), default_timeout=30)
    at.run()
    assert not at.exception
    textos = " ".join(e.value for e in at.error)
    assert "migraciones pendientes" in textos.lower()
    assert "uv run python -m herramientas.migrar" in " ".join(
        c.value for c in at.code
    ) or "herramientas.migrar" in textos


def test_exportar_sqlite_recorte_sin_pendientes_y_app_carga(tmp_path, monkeypatch):
    origen = tmp_path / "origen.sqlite"
    url_origen = f"sqlite:///{origen.resolve().as_posix()}"
    motor = create_engine(url_origen, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    Fabrica = sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)
    muestra = json.loads(_FIXTURA.read_text(encoding="utf-8"))
    with Fabrica() as session:
        _poblar(session, muestra)
        total_origen = session.scalar(select(func.count()).select_from(Ocurrencia)) or 0
        taxon = session.scalar(select(Taxon).limit(1))
        assert taxon is not None
        filtro = FiltroKpi(
            taxon_key=taxon.taxon_key,
            paises=["ES"],
            anio_min=2025,
            anio_max=2025,
            excluir_retirados=False,
        )
        n_filtro = session.scalar(
            select(func.count()).select_from(Ocurrencia).where(
                Ocurrencia.taxon_key == taxon.taxon_key,
                Ocurrencia.year >= 2025,
                Ocurrencia.year <= 2025,
            )
        )
        # exportar abre get_session(); forzamos el origen
        from database import configurar_engine

        configurar_engine(motor)

    destino = tmp_path / "publicado.sqlite"
    resultado = exportar(destino, [filtro], sesion_origen=Fabrica())
    assert resultado["registros"] == n_filtro
    assert resultado["registros"] < total_origen
    assert destino.exists()

    motor_dest = create_engine(f"sqlite:///{destino.resolve().as_posix()}")
    assert pendientes(motor_dest) == []
    with Session(motor_dest) as session:
        n_dest = session.scalar(select(func.count()).select_from(Ocurrencia)) or 0
    assert n_dest == resultado["registros"]
    motor_dest.dispose()
    motor.dispose()

    url_dest = f"sqlite:///{destino.resolve().as_posix()}"
    monkeypatch.setenv("DB_URL", url_dest)
    monkeypatch.setattr("web.arranque.url_conexion", lambda: url_dest, raising=False)
    _limpiar_caches()
    at = AppTest.from_file(str(_RAIZ / "app_web.py"), default_timeout=60)
    at.run()
    assert not at.exception
    assert at.metric[0].value  # hay métrica de registros

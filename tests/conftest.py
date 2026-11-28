"""SQLite en memoria, una transacción por prueba."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import database
from models import Base
from repository import BiodiversidadRepository

_FIXTURA = Path(__file__).parent / "fixtures" / "gbif_muestra.json"


@pytest.fixture(scope="session")
def motor():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    database.configurar_engine(engine)
    Base.metadata.create_all(engine)
    yield engine


@pytest.fixture(autouse=True)
def _aislamiento(motor):
    """Ninguna prueba abre el MySQL de .env."""
    database.configurar_engine(motor)
    yield


@pytest.fixture
def sesion(motor):
    conexion = motor.connect()
    transaccion = conexion.begin()
    sesion_prueba = Session(bind=conexion, autoflush=False, expire_on_commit=False)
    yield sesion_prueba
    sesion_prueba.close()
    if transaccion.is_active:
        transaccion.rollback()
    conexion.close()


@pytest.fixture
def muestra() -> dict:
    return json.loads(_FIXTURA.read_text(encoding="utf-8"))


@pytest.fixture
def repo(sesion, muestra) -> BiodiversidadRepository:
    repositorio = BiodiversidadRepository(sesion)
    repositorio.upsert_taxon(muestra["taxon"])
    repositorio.upsert_organizaciones(muestra["organizaciones"])
    repositorio.upsert_datasets(muestra["datasets"])
    repositorio.upsert_ocurrencias(muestra["ocurrencias"])
    return repositorio

"""Índices de diversidad, Chao1, la curva y los avisos."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from descarga import ambito_cubre, planificar, tamano_pagina
from kpis.diversidad import (
    NOTA_LISTA,
    NOTA_UNA_ESPECIE,
    chao1,
    curva_acumulacion,
    indices_de_registros,
    por_unidad,
)
from kpis.filtros import FiltroKpi
import importlib

from models import Base, Ingesta, Ocurrencia, Taxon
from repository import BiodiversidadRepository

_migracion = importlib.import_module("migraciones.004_ingestas")


def test_shannon_pielou_y_simpson_de_tres_especies():
    # 10, 5 y 5 registros. p = 0,5, 0,25 y 0,25.
    indices = indices_de_registros([10, 5, 5])
    assert round(indices.shannon, 4) == 1.0397
    assert round(indices.pielou, 4) == 0.9464
    assert round(indices.simpson, 4) == 0.6250
    assert round(indices.simpson_inverso, 4) == 2.6667


def test_chao1_con_f2_y_sin_f2():
    assert chao1(10, 4, 2) == pytest.approx(12.0)
    assert chao1(10, 4, 0) == pytest.approx(16.0)
    assert chao1(10, 0, 0) == 10


def test_la_curva_se_repite_con_la_misma_semilla():
    codigos = [1, 2, 1, 3, 2, 1, 4, 3]
    primera = curva_acumulacion(codigos)
    segunda = curva_acumulacion(codigos)
    assert primera.media == segunda.media
    assert primera.bajo == segunda.bajo
    assert primera.muestreo in ("muestreo suficiente", "insuficiente")


def test_el_tope_duro_avisa_y_no_empieza():
    a_traer, aviso = planificar(127_911, 20_000)
    assert a_traer == 0
    assert aviso is not None
    assert "100,000" in aviso or "100.000" in aviso or "100000" in aviso
    assert planificar(4_951, 20_000) == (4_951, None)
    assert tamano_pagina(99_800, 500) == 200
    assert tamano_pagina(0, 20_000) == 300


def test_la_migracion_004_crea_la_tabla_y_la_segunda_pasada_no_cambia_nada():
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    assert _migracion.aplicar(motor) == 1
    assert _migracion.aplicar(motor) == 0
    assert "ingestas" in Base.metadata.tables


def test_avisos_de_una_especie_de_truncado_y_de_lista(sesion):
    _especies(sesion)
    repo = BiodiversidadRepository(sesion)
    filtro = FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024, taxon_keys=(1,))
    una = por_unidad(sesion, filtro, "comunidad")
    assert una.unidades[0].riqueza == 1
    assert una.unidades[0].shannon is None
    assert NOTA_UNA_ESPECIE in una.unidades[0].avisos
    assert una.nota_lista == NOTA_LISTA

    sesion.add(
        Ingesta(
            taxon_key=1,
            filtros={"paises": ["ES"], "year": "2024", "gadm_gid": None, "gadm_nombre": None, "rango": "SPECIES", "nombre": "A a"},
            total_gbif=100,
            descargados=10,
            inicio=datetime(2026, 1, 1),
            fin=datetime(2026, 1, 1),
            estado="truncada",
        )
    )
    sesion.flush()
    todas = FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024)
    assert repo.especies_truncadas(todas) == [(1, "A a")]
    assert (2, "B b") in repo.especies_sin_informacion_de_truncado(todas)
    resultado = por_unidad(sesion, todas, "comunidad")
    assert resultado.nota_lista == NOTA_LISTA
    assert "A a" in resultado.truncadas
    assert resultado.unidades[0].fiable is False


def test_lobo_y_perro_juntos_y_separados(sesion):
    sesion.add(
        Taxon(
            taxon_key=5219173,
            scientific_name="Canis lupus",
            canonical_name="Canis lupus",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
        )
    )
    for clave, epiteto in ((1, "lupus"), (2, "lupus"), (3, "familiaris"), (4, "lupus")):
        sesion.add(
            Ocurrencia(
                occurrence_key=clave,
                taxon_key=5219173,
                species_key=5219173,
                specific_epithet=epiteto,
                country_code="ES",
                year=2024,
                comunidad_gadm="Galicia",
                decimal_latitude=42.1,
                decimal_longitude=-8.1,
                event_date="2024-06-01",
            )
        )
    sesion.flush()
    filtro = FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024)
    juntos = por_unidad(sesion, filtro, "comunidad")
    assert juntos.unidades[0].riqueza == 1
    separados = por_unidad(sesion, FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024, separar_lobo_perro=True), "comunidad")
    assert separados.unidades[0].riqueza == 2
    assert separados.unidades[0].shannon is not None


def test_una_descarga_de_grupo_quita_la_nota_de_lista(sesion):
    _especies(sesion)
    sesion.add(
        Ingesta(
            taxon_key=359,
            filtros={
                "paises": ["ES"],
                "year": "2024",
                "gadm_gid": "ESP.12_1",
                "gadm_nombre": "Galicia",
                "rango": "CLASS",
                "nombre": "Mammalia",
            },
            total_gbif=20,
            descargados=20,
            inicio=datetime(2026, 1, 2),
            fin=datetime(2026, 1, 2),
            estado="completa",
        )
    )
    sesion.flush()
    filtro = FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024, comunidad="Galicia", clase="Mammalia")
    assert por_unidad(sesion, filtro, "provincia").nota_lista is None
    assert ambito_cubre(
        {"paises": ["ES"], "year": "2024", "gadm_nombre": None},
        FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024, comunidad="Galicia"),
    )


def test_la_cuadricula_queda_para_la_fase_6(sesion):
    resultado = por_unidad(sesion, FiltroKpi(), "cuadricula")
    assert resultado.unidades == ()
    assert "Fase 6" in resultado.avisos[0]


def _especies(sesion) -> None:
    for clave, nombre in ((1, "A a"), (2, "B b"), (3, "C c")):
        sesion.add(
            Taxon(
                taxon_key=clave,
                scientific_name=nombre,
                canonical_name=nombre,
                taxon_rank="SPECIES",
                taxonomic_status="ACCEPTED",
                class_name="Mammalia",
            )
        )
    for indice in range(4):
        sesion.add(_occ(100 + indice, 1, "A Coruña"))
    for indice in range(4):
        sesion.add(_occ(200 + indice, 2, "Lugo"))
    for indice in range(4):
        sesion.add(_occ(300 + indice, 3, "Ourense"))
    sesion.flush()


def _occ(clave: int, especie: int, provincia: str) -> Ocurrencia:
    return Ocurrencia(
        occurrence_key=clave,
        taxon_key=especie,
        species_key=especie,
        country_code="ES",
        year=2024,
        comunidad_gadm="Galicia",
        provincia_gadm=provincia,
        decimal_latitude=42.0 + especie / 10,
        decimal_longitude=-8.0,
        event_date=f"2024-05-0{clave % 5 + 1}",
    )

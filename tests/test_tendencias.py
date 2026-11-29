"""Theil-Sen, Mann-Kendall, esfuerzo local y el tema de tendencias."""

from __future__ import annotations

from datetime import datetime

import pytest
import responses
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from gbif_cliente import GBIF_API
from kpis.filtros import FiltroKpi
from kpis.tendencias import (
    NOTA_BASE,
    consultar_esfuerzo_gbif,
    esfuerzo_desde_base,
    guardar_esfuerzo,
    mann_kendall,
    por_tendencia,
    theil_sen,
)
from kpis.vista import filas_indicador
from models import Base, EsfuerzoReferencia, Ocurrencia, Taxon
import importlib

_migracion = importlib.import_module("migraciones.005_esfuerzo_referencia")


def test_theil_sen_recupera_la_pendiente_conocida():
    # y = 2x + 1, con un punto atípico que la mediana ignora.
    xs = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    ys = [1.0, 3.0, 5.0, 7.0, 9.0, 100.0]
    pendiente, intercepto = theil_sen(xs, ys)
    assert pendiente == pytest.approx(2.0, abs=0.05)
    assert intercepto == pytest.approx(1.0, abs=0.5)


def test_mann_kendall_no_es_significativo_en_una_serie_plana():
    # Ruido sin pendiente: la prueba no debe rechazar la hipótesis nula.
    plana = [10.0, 9.5, 10.2, 9.8, 10.1, 9.7, 10.0, 9.9, 10.3, 9.6]
    resultado = mann_kendall(plana)
    assert resultado.p_valor >= 0.05
    assert resultado.tendencia == "sin tendencia significativa"
    assert abs(resultado.pendiente) < 0.2


def test_mann_kendall_detecta_una_serie_creciente():
    creciente = [float(i) for i in range(12)]
    resultado = mann_kendall(creciente)
    assert resultado.p_valor < 0.05
    assert resultado.tendencia == "creciente"
    assert resultado.pendiente == pytest.approx(1.0, abs=0.01)


def test_la_migracion_005_crea_la_tabla_y_la_segunda_pasada_no_cambia_nada():
    from sqlalchemy import inspect

    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    assert _migracion.aplicar(motor) == 1
    assert "esfuerzo_referencia" in inspect(motor).get_table_names()
    assert _migracion.aplicar(motor) == 0


def test_esfuerzo_desde_la_base_y_proporcion_anual(sesion):
    sesion.add(
        Taxon(
            taxon_key=1,
            scientific_name="Lynx pardinus",
            canonical_name="Lynx pardinus",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
            class_name="Mammalia",
        )
    )
    sesion.add(
        Taxon(
            taxon_key=2,
            scientific_name="Canis lupus",
            canonical_name="Canis lupus",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
            class_name="Mammalia",
        )
    )
    for anio, especie, cuantos in ((2018, 1, 2), (2019, 1, 4), (2020, 1, 6), (2018, 2, 8), (2019, 2, 6), (2020, 2, 4)):
        for indice in range(cuantos):
            sesion.add(
                Ocurrencia(
                    occurrence_key=anio * 100 + especie * 10 + indice,
                    taxon_key=especie,
                    species_key=especie,
                    country_code="ES",
                    year=anio,
                    month=6,
                    decimal_latitude=40.0 + indice * 0.01,
                    decimal_longitude=-3.0,
                    life_stage="ADULT" if especie == 1 else None,
                    vitality="DEAD" if especie == 1 and indice == 0 else "ALIVE",
                )
            )
    sesion.flush()
    esfuerzo = esfuerzo_desde_base(sesion, "Mammalia", FiltroKpi(paises=("ES",)))
    assert esfuerzo[("ES", 2018, 6)] == 10
    assert esfuerzo[("ES", 2020, 6)] == 10
    resultado = por_tendencia(sesion, FiltroKpi(paises=("ES",), taxon_keys=(1,), clase="Mammalia"))
    assert resultado.fuente_esfuerzo == "base"
    assert NOTA_BASE in resultado.avisos
    assert [punto.anio for punto in resultado.serie] == [2018, 2019, 2020]
    assert resultado.serie[0].proporcion == pytest.approx(0.2)
    assert resultado.serie[2].proporcion == pytest.approx(0.6)
    assert resultado.tendencia is not None
    assert resultado.tendencia.pendiente > 0
    assert resultado.mes_pico == 6
    assert resultado.fases
    assert resultado.muertos
    assert any(fila.registros == 3 for fila in resultado.muertos)


def test_la_tabla_de_esfuerzo_tiene_prioridad_sobre_la_base(sesion):
    sesion.add(
        Taxon(
            taxon_key=1,
            scientific_name="Lynx pardinus",
            canonical_name="Lynx pardinus",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
            class_name="Mammalia",
        )
    )
    sesion.add(
        Ocurrencia(
            occurrence_key=1,
            taxon_key=1,
            species_key=1,
            country_code="ES",
            year=2019,
            month=3,
            decimal_latitude=40.0,
            decimal_longitude=-3.0,
        )
    )
    guardar_esfuerzo(sesion, "Mammalia", {("ES", 2019, 3): 50})
    sesion.flush()
    resultado = por_tendencia(sesion, FiltroKpi(paises=("ES",), taxon_keys=(1,)))
    assert resultado.fuente_esfuerzo == "gbif"
    assert resultado.serie[0].esfuerzo == 50
    assert resultado.serie[0].proporcion == pytest.approx(0.02)
    assert NOTA_BASE not in resultado.avisos


@responses.activate
def test_consultar_esfuerzo_gbif_cruza_anio_y_mes():
    responses.add(
        responses.GET,
        f"{GBIF_API}/occurrence/search",
        json={
            "facets": [
                {
                    "field": "YEAR",
                    "counts": [{"name": "2019", "count": 100}, {"name": "2020", "count": 200}],
                }
            ]
        },
        status=200,
    )
    responses.add(
        responses.GET,
        f"{GBIF_API}/occurrence/search",
        json={"facets": [{"field": "MONTH", "counts": [{"name": "6", "count": 40}, {"name": "7", "count": 60}]}]},
        status=200,
    )
    responses.add(
        responses.GET,
        f"{GBIF_API}/occurrence/search",
        json={"facets": [{"field": "MONTH", "counts": [{"name": "6", "count": 80}]}]},
        status=200,
    )
    filas = consultar_esfuerzo_gbif(359, "ES", anio_min=2019, anio_max=2020)
    assert filas[("ES", 2019, 6)] == 40
    assert filas[("ES", 2019, 7)] == 60
    assert filas[("ES", 2020, 6)] == 80


def test_el_tema_tendencias_entra_en_la_tabla(sesion):
    sesion.add(
        Taxon(
            taxon_key=1,
            scientific_name="A a",
            canonical_name="A a",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
            class_name="Mammalia",
        )
    )
    sesion.add(
        Ocurrencia(
            occurrence_key=1,
            taxon_key=1,
            species_key=1,
            country_code="ES",
            year=2020,
            month=5,
            decimal_latitude=42.0,
            decimal_longitude=-8.0,
        )
    )
    sesion.flush()
    nodos, estado = filas_indicador("tendencias", sesion, FiltroKpi(paises=("ES",)))
    assert nodos
    assert "1" in estado

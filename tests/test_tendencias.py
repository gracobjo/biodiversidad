"""Theil-Sen, Mann-Kendall, esfuerzo, opción B y fenología circular."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
import responses
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import StaticPool

from gbif_cliente import GBIF_API, GBIF_BACKBONE_DATASET_KEY, GBIF_TAXON_API
from kpis.filtros import FiltroKpi
from kpis.tendencias import (
    FACET_LIMIT,
    NOTA_SERIE_CORTA,
    NOTA_SIN_ESFUERZO,
    actualizar_esfuerzo_gbif,
    consultar_esfuerzo_gbif,
    estadistica_circular,
    guardar_esfuerzo,
    mann_kendall,
    nota_sin_estacionalidad,
    por_tendencia,
    prueba_rayleigh,
    theil_sen,
)
from kpis.vista import filas_indicador
from models import Base, Ingesta, Ocurrencia, Taxon
import importlib

_migracion5 = importlib.import_module("migraciones.005_esfuerzo_referencia")
_migracion6 = importlib.import_module("migraciones.006_esfuerzo_gadm")


def test_theil_sen_recupera_la_pendiente_conocida():
    xs = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    ys = [1.0, 3.0, 5.0, 7.0, 9.0, 100.0]
    pendiente, intercepto = theil_sen(xs, ys)
    assert pendiente == pytest.approx(2.0, abs=0.05)
    assert intercepto == pytest.approx(1.0, abs=0.5)


def test_mann_kendall_no_es_significativo_en_una_serie_plana():
    plana = [10.0, 9.5, 10.2, 9.8, 10.1, 9.7, 10.0, 9.9, 10.3, 9.6]
    resultado = mann_kendall(plana)
    assert resultado.p_valor >= 0.05
    assert resultado.tendencia == "sin tendencia significativa"


def test_mann_kendall_detecta_una_serie_creciente():
    creciente = [float(i) for i in range(12)]
    resultado = mann_kendall(creciente)
    assert resultado.p_valor < 0.05
    assert resultado.tendencia == "creciente"
    assert resultado.pendiente == pytest.approx(1.0, abs=0.01)


def test_mann_kendall_corrige_la_varianza_con_empates():
    # Con empates la varianza baja: el |Z| sube respecto al cálculo sin corrección.
    con_empates = [1.0, 1.0, 1.0, 2.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
    resultado = mann_kendall(con_empates)
    n = len(con_empates)
    s = resultado.s
    var_sin = n * (n - 1) * (2 * n + 5) / 18.0
    from math import sqrt

    z_sin = (s - 1) / sqrt(var_sin) if s > 0 else (s + 1) / sqrt(var_sin)
    assert abs(resultado.z) > abs(z_sin)


def test_estadistica_circular_julio_concentra_y_el_reparto_aplana():
    media_julio, r_julio = estadistica_circular([7] * 40)
    assert r_julio == pytest.approx(1.0, abs=0.01)
    assert media_julio == pytest.approx(7.0, abs=0.05)
    _z, p_julio = prueba_rayleigh(40, float(r_julio or 0.0))
    assert p_julio < 0.05
    _media, r_plano = estadistica_circular(list(range(1, 13)) * 5)
    assert r_plano == pytest.approx(0.0, abs=0.05)


def test_dos_picos_opuestos_no_muestran_direccion_media(sesion, monkeypatch):
    monkeypatch.setenv("FENOLOGIA_MIN_R", "0.25")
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
    # Enero y julio se anulan en el círculo: r bajo.
    clave = 1
    for mes in (1, 7):
        for indice in range(20):
            sesion.add(
                Ocurrencia(
                    occurrence_key=clave,
                    taxon_key=1,
                    species_key=1,
                    country_code="ES",
                    year=2020,
                    month=mes,
                    decimal_latitude=40.0,
                    decimal_longitude=-3.0,
                )
            )
            clave += 1
    sesion.flush()
    resultado = por_tendencia(sesion, FiltroKpi(paises=("ES",), taxon_keys=(1,)))
    assert resultado.concentracion_r is not None
    assert resultado.concentracion_r < 0.25
    assert resultado.direccion_media is None
    assert nota_sin_estacionalidad(resultado.concentracion_r) in resultado.avisos


def test_la_migracion_005_006_y_007_crean_ambito():
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    _migracion7 = importlib.import_module("migraciones.007_esfuerzo_ambito")
    assert _migracion5.aplicar(motor) == 1
    assert _migracion6.aplicar(motor) == 1
    assert _migracion7.aplicar(motor) == 1
    columnas = {col["name"] for col in inspect(motor).get_columns("esfuerzo_referencia")}
    assert "gadm_gid" in columnas
    assert "ambito" in columnas
    assert _migracion7.aplicar(motor) == 0


def test_solo_peninsula_quita_registros_insulares(sesion):
    from kpis.tendencias import es_comunidad_insular

    assert es_comunidad_insular("Islas Canarias")
    assert es_comunidad_insular("Azores")
    assert not es_comunidad_insular("Galicia")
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
    for indice, comunidad in enumerate(("Galicia", "Islas Canarias", "Azores", None)):
        sesion.add(
            Ocurrencia(
                occurrence_key=indice + 1,
                taxon_key=1,
                species_key=1,
                country_code="ES" if comunidad != "Azores" else "PT",
                year=2020,
                month=5,
                decimal_latitude=42.0,
                decimal_longitude=-8.0,
                comunidad_gadm=comunidad,
            )
        )
    sesion.flush()
    resultado = por_tendencia(
        sesion,
        FiltroKpi(paises=("ES", "PT"), taxon_keys=(1,), solo_peninsula=True),
    )
    assert resultado.registros == 2


def test_tendencias_y_fenologia_excluyen_sin_coordenadas(sesion):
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
            month=3,
            decimal_latitude=40.0,
            decimal_longitude=-3.0,
        )
    )
    sesion.add(
        Ocurrencia(
            occurrence_key=2,
            taxon_key=1,
            species_key=1,
            country_code="ES",
            year=2020,
            month=4,
            decimal_latitude=None,
            decimal_longitude=None,
        )
    )
    sesion.flush()
    resultado = por_tendencia(sesion, FiltroKpi(paises=("ES",), taxon_keys=(1,)))
    assert resultado.registros == 1
    assert sum(m.registros for m in resultado.fenologia) == 1


def test_sin_ingesta_de_grupo_no_hay_proporcion(sesion):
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
    for anio in range(2015, 2021):
        sesion.add(
            Ocurrencia(
                occurrence_key=anio,
                taxon_key=1,
                species_key=1,
                country_code="ES",
                year=anio,
                month=6,
                decimal_latitude=40.0,
                decimal_longitude=-3.0,
            )
        )
    sesion.add(
        Ingesta(
            taxon_key=1,
            filtros={"paises": ["ES"], "year": "2015,2020", "rango": "SPECIES", "nombre": "Lynx pardinus"},
            total_gbif=6,
            descargados=6,
            inicio=datetime(2024, 1, 1),
            estado="ok",
        )
    )
    sesion.flush()
    resultado = por_tendencia(sesion, FiltroKpi(paises=("ES",), taxon_keys=(1,), anio_min=2015, anio_max=2020))
    assert resultado.fuente_esfuerzo == "ninguna"
    assert NOTA_SIN_ESFUERZO in resultado.avisos
    assert all(punto.proporcion is None for punto in resultado.serie)
    assert resultado.tendencia_normalizada is None
    assert all(punto.registros >= 1 for punto in resultado.serie)
    assert all(punto.celdas_10km >= 1 for punto in resultado.serie)


def test_serie_corta_no_calcula_pendiente(sesion):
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
    for anio in (2018, 2019, 2020):
        for indice in range(12):
            sesion.add(
                Ocurrencia(
                    occurrence_key=anio * 100 + indice,
                    taxon_key=1,
                    species_key=1,
                    country_code="ES",
                    year=anio,
                    month=indice % 12 + 1,
                    decimal_latitude=40.0,
                    decimal_longitude=-3.0,
                )
            )
    guardar_esfuerzo(sesion, "Mammalia", {( "ES", anio, mes): 100 for anio in (2018, 2019, 2020) for mes in range(1, 13)})
    sesion.flush()
    resultado = por_tendencia(sesion, FiltroKpi(paises=("ES",), taxon_keys=(1,)))
    assert NOTA_SERIE_CORTA in resultado.avisos
    assert resultado.tendencia_bruta is None
    assert resultado.tendencia_normalizada is None


@responses.activate
def test_la_segunda_ejecucion_de_esfuerzo_no_llama_a_la_red(sesion):
    responses.add(
        responses.GET,
        f"{GBIF_TAXON_API}/search/{GBIF_BACKBONE_DATASET_KEY}",
        json={
            "count": 1,
            "results": [
                {
                    "taxonID": "359",
                    "scientificName": "Mammalia",
                    "taxonRank": "CLASS",
                    "taxonomicStatus": "ACCEPTED",
                }
            ],
        },
        status=200,
    )
    for _ in range(3):
        responses.add(
            responses.GET,
            f"{GBIF_API}/occurrence/search",
            json={"facets": [{"field": "MONTH", "counts": [{"name": "6", "count": 10}]}]},
            status=200,
        )
    ahora = datetime(2026, 6, 1)
    primero = actualizar_esfuerzo_gbif(
        sesion, "Mammalia", ["ES"], anio_min=2018, anio_max=2020, ahora=ahora
    )
    assert primero.llamadas == 3
    assert set(primero.anios_consultados) == {2018, 2019, 2020}
    responses.reset()
    segundo = actualizar_esfuerzo_gbif(
        sesion, "Mammalia", ["ES"], anio_min=2018, anio_max=2020, ahora=ahora + timedelta(days=1)
    )
    assert segundo.llamadas == 0
    assert segundo.anios_consultados == ()
    assert set(segundo.anios_en_cache) == {2018, 2019, 2020}
    assert len(responses.calls) == 0


@responses.activate
def test_consultar_esfuerzo_gbif_cruza_anio_y_mes():
    responses.add(
        responses.GET,
        f"{GBIF_API}/occurrence/search",
        json={
            "facets": [
                {"field": "YEAR", "counts": [{"name": "2019", "count": 100}, {"name": "2020", "count": 200}]}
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
    filas, llamadas, _notas = consultar_esfuerzo_gbif(359, "ES", anio_min=2019, anio_max=2020)
    assert llamadas == 3
    assert filas[("ES", 2019, 6)] == 40
    for llamada in responses.calls:
        assert int(llamada.request.params["facetLimit"]) >= 12
        assert int(llamada.request.params["facetLimit"]) >= FACET_LIMIT


@responses.activate
def test_la_peticion_de_esfuerzo_lleva_facet_limit_suficiente():
    """GBIF usa facetLimit=10 por defecto; month necesita ≥12 y year ≥ años pedidos."""
    responses.add(
        responses.GET,
        f"{GBIF_API}/occurrence/search",
        json={
            "facets": [
                {
                    "field": "YEAR",
                    "counts": [{"name": str(anio), "count": 10} for anio in range(2010, 2022)],
                }
            ]
        },
        status=200,
    )
    for _ in range(12):
        responses.add(
            responses.GET,
            f"{GBIF_API}/occurrence/search",
            json={
                "facets": [
                    {
                        "field": "MONTH",
                        "counts": [{"name": str(mes), "count": 1} for mes in range(1, 13)],
                    }
                ]
            },
            status=200,
        )
    filas, llamadas, _notas = consultar_esfuerzo_gbif(359, "ES", anio_min=2010, anio_max=2021)
    assert llamadas == 13
    assert FACET_LIMIT >= 12
    assert FACET_LIMIT >= (2021 - 2010 + 1)
    for llamada in responses.calls:
        limite = int(llamada.request.params["facetLimit"])
        assert limite >= 12
        assert limite >= FACET_LIMIT
    assert all(("ES", anio, 12) in filas for anio in range(2010, 2022))


def test_registro_sin_mes_entra_en_bruta_no_en_normalizada(sesion):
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
    for indice in range(6):
        sesion.add(
            Ocurrencia(
                occurrence_key=indice + 1,
                taxon_key=1,
                species_key=1,
                country_code="ES",
                year=2015 + indice,
                month=6,
                decimal_latitude=40.0,
                decimal_longitude=-3.0,
            )
        )
    sesion.add(
        Ocurrencia(
            occurrence_key=100,
            taxon_key=1,
            species_key=1,
            country_code="ES",
            year=2018,
            month=None,
            decimal_latitude=40.0,
            decimal_longitude=-3.0,
        )
    )
    guardar_esfuerzo(
        sesion,
        "Mammalia",
        {("ES", anio, mes): 100 for anio in range(2015, 2021) for mes in range(1, 13)},
    )
    sesion.flush()
    resultado = por_tendencia(sesion, FiltroKpi(paises=("ES",), taxon_keys=(1,)))
    punto_2018 = next(p for p in resultado.serie if p.anio == 2018)
    assert punto_2018.registros == 2
    assert punto_2018.sin_mes == 1
    assert punto_2018.registros_con_mes == 1
    assert punto_2018.proporcion == pytest.approx(1 / 1200)
    assert resultado.sin_mes == 1
    assert any("sin mes" in aviso for aviso in resultado.avisos)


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
    for indice in range(30):
        sesion.add(
            Ocurrencia(
                occurrence_key=indice + 1,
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
    assert "30" in estado

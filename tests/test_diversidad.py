"""Índices de diversidad, Chao1, la curva y los avisos."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from descarga import ambito_cubre, planificar, tamano_pagina
from kpis.catalogo_domesticas import DOMESTICAS
from kpis.diversidad import (
    NOTA_LISTA,
    NOTA_UNA_ESPECIE,
    chao1,
    curva_acumulacion,
    indices_de_registros,
    intervalo_chao1,
    iso2_de_gadm,
    por_unidad,
    varianza_chao1,
)
from kpis.filtros import FiltroKpi
from kpis.grafico import _diversidad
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


def test_intervalo_de_chao1_contra_el_calculo_a_mano():
    # S=10, f1=4, f2=2.
    # var = 4*3/(2*3) + 4*7²/(4*3²) + 16*2*9/(4*3⁴) = 2 + 49/9 + 8/9 = 25/3.
    # T=2, K=exp(1,96·√ln(1+(25/3)/4)). Inferior = 10+2/K, superior = 10+2·K.
    assert varianza_chao1(10, 4, 2) == pytest.approx(25 / 3)
    estimado, inferior, superior = intervalo_chao1(10, 4, 2)
    assert estimado == pytest.approx(12)
    assert round(inferior, 4) == 10.2499
    assert round(superior, 4) == 26.0062
    assert inferior >= 10

    # f2=0. Chao1=16. var = 4*3/2 + 4*7²/4 − 4⁴/(4*16) = 6 + 49 − 4 = 51.
    # T=6, K=exp(1,96·√ln(1+51/36)).
    assert varianza_chao1(10, 4, 0) == pytest.approx(51)
    estimado0, inf0, sup0 = intervalo_chao1(10, 4, 0)
    assert estimado0 == pytest.approx(16)
    assert round(inf0, 4) == 10.9518
    assert round(sup0, 4) == 47.8222
    assert inf0 >= 10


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
    separados = por_unidad(
        sesion,
        FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024, separar_lobo_perro=True),
        "comunidad",
        min_registros=1,
        min_especies=2,
    )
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


def test_una_unidad_de_borde_no_entra_en_la_tabla(sesion):
    _especies(sesion)
    for indice in range(2):
        sesion.add(
            _occ(
                400 + indice,
                1,
                "Occitanie",
                comunidad="Occitanie",
                raw_json={"gadm": {"level0": {"gid": "FRA"}, "level1": {"name": "Occitanie"}}},
            )
        )
    for indice in range(4):
        fila = sesion.get(Ocurrencia, 100 + indice)
        fila.raw_json = {"gadm": {"level0": {"gid": "ESP"}}}
    sesion.flush()
    resultado = por_unidad(
        sesion,
        FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024),
        "comunidad",
        min_registros=1,
        min_especies=1,
    )
    assert [fila.unidad for fila in resultado.unidades] == ["Galicia"]
    assert resultado.linea_fuera == "2 registros fuera de ES por la coordenada (efecto de borde)"
    assert iso2_de_gadm("ESP") == "ES"
    assert iso2_de_gadm("FRA") == "FR"


def test_un_registro_sin_gadm_no_se_cuenta_como_borde(sesion):
    _especies(sesion)
    sesion.add(_occ(400, 1, "A Coruña", raw_json={"gadm": {"level1": {"name": "Galicia"}}}))
    sesion.add(_occ(401, 1, "", comunidad="", raw_json={"gadm": {"level0": {"gid": "ESP"}}}))
    sesion.flush()
    resultado = por_unidad(
        sesion,
        FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024),
        "comunidad",
        min_registros=1,
        min_especies=1,
    )
    assert "Sin especificar" not in [fila.unidad for fila in resultado.unidades]
    assert resultado.unidades[0].unidad == "Galicia"
    assert resultado.linea_sin_unidad == "1 registros sin comunidad"
    assert resultado.linea_fuera is None


def test_por_debajo_del_umbral_no_hay_indices(sesion, monkeypatch):
    monkeypatch.setenv("DIVERSIDAD_MIN_REGISTROS", "50")
    monkeypatch.setenv("DIVERSIDAD_MIN_ESPECIES", "3")
    _especies(sesion)
    resultado = por_unidad(sesion, FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024), "comunidad")
    unidad = resultado.unidades[0]
    assert unidad.registros == 12
    assert unidad.riqueza == 3
    assert unidad.muestreo == "datos insuficientes"
    assert unidad.chao1 is None
    assert unidad.shannon is None


@pytest.mark.parametrize(("taxon_keys", "riqueza"), [((1,), 1), ((1, 2, 3), 3)])
def test_grafico_muestra_riqueza_sin_chao1(sesion, monkeypatch, taxon_keys, riqueza):
    monkeypatch.setenv("DIVERSIDAD_MIN_REGISTROS", "50")
    monkeypatch.setenv("DIVERSIDAD_MIN_ESPECIES", "3")
    _especies(sesion)
    paneles = dict(_diversidad(sesion, FiltroKpi(taxon_keys=taxon_keys)))
    eje = paneles["Riqueza y Chao1"].axes[0]
    assert [barra.get_width() for barra in eje.patches] == [riqueza]
    assert "Galicia" in eje.get_yticklabels()[0].get_text()
    assert "Chao1 no calculado" in eje.get_yticklabels()[0].get_text()
    eje_curva = paneles["Curvas de acumulación"].axes[0]
    assert len(paneles["Curvas de acumulación"].axes) == 1
    assert "datos insuficientes" in eje_curva.texts[0].get_text().lower()


def test_grafico_muestra_unidades_con_y_sin_chao1(sesion, monkeypatch):
    monkeypatch.setenv("DIVERSIDAD_MIN_REGISTROS", "10")
    monkeypatch.setenv("DIVERSIDAD_MIN_ESPECIES", "3")
    _especies(sesion)
    for indice in range(4):
        sesion.add(_occ(400 + indice, 1, "Madrid", comunidad="Madrid"))
    sesion.flush()
    eje = dict(_diversidad(sesion, FiltroKpi()))["Riqueza y Chao1"].axes[0]
    assert [barra.get_width() for barra in eje.patches] == pytest.approx([3, 1, 3])
    etiquetas = [etiqueta.get_text() for etiqueta in eje.get_yticklabels()]
    assert etiquetas == ["Galicia", "Madrid (Chao1 no calculado)"]


def test_graficos_de_diversidad_sin_unidades(sesion):
    paneles = dict(_diversidad(sesion, FiltroKpi()))
    for figura in paneles.values():
        assert len(figura.axes) == 1
        assert figura.axes[0].texts[0].get_text() == "Sin registros"


def test_la_lista_a_mano_deja_la_curva_en_blanco(sesion):
    _especies(sesion)
    resultado = por_unidad(
        sesion,
        FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024, taxon_keys=(1, 2)),
        "comunidad",
        min_registros=1,
        min_especies=2,
    )
    assert resultado.nota_lista == NOTA_LISTA
    assert resultado.unidades[0].muestreo == "—"
    assert resultado.unidades[0].chao1 is not None


def test_el_jabali_se_queda_y_el_gato_el_cerdo_y_el_perro_salen(sesion):
    assert {nombre for nombre, _motivo in DOMESTICAS} == {
        "Homo sapiens",
        "Felis catus",
        "Bos taurus",
        "Ovis aries",
        "Capra hircus",
        "Equus caballus",
        "Equus asinus",
        "Sus domesticus",
    }
    assert "Sus scrofa" not in {nombre for nombre, _motivo in DOMESTICAS}
    fichas = (
        (1, "Felis catus"),
        (2, "Sus scrofa"),
        (3, "Sus domesticus"),
        (4, "Capreolus capreolus"),
        (5219173, "Canis lupus"),
    )
    for clave, nombre in fichas:
        sesion.add(
            Taxon(
                taxon_key=clave,
                scientific_name=f"{nombre} Linnaeus, 1758",
                canonical_name=nombre,
                taxon_rank="SPECIES",
                taxonomic_status="ACCEPTED",
                class_name="Mammalia",
            )
        )
    sesion.add(
        Taxon(
            taxon_key=99,
            scientific_name="Felis catus catus",
            canonical_name="Felis catus catus",
            taxon_rank="SUBSPECIES",
            taxonomic_status="ACCEPTED",
        )
    )
    for indice, especie, epiteto in (
        (1, 1, "catus"),
        (2, 2, "scrofa"),
        (3, 3, "domesticus"),
        (4, 4, "capreolus"),
        (5, 5219173, "lupus"),
        (6, 5219173, "familiaris"),
    ):
        sesion.add(_occ(indice, especie, "A Coruña", epiteto=epiteto, raw_json={"gadm": {"level0": {"gid": "ESP"}}}))
    sesion.add(
        Ocurrencia(
            occurrence_key=7,
            taxon_key=99,
            species_key=1,
            scientific_name="Felis silvestris catus",
            specific_epithet="catus",
            country_code="ES",
            year=2024,
            comunidad_gadm="Galicia",
            provincia_gadm="A Coruña",
            decimal_latitude=42.2,
            decimal_longitude=-8.2,
            event_date="2024-06-02",
            raw_json={"gadm": {"level0": {"gid": "ESP"}}},
        )
    )
    sesion.flush()
    filtro = FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024, clase="Mammalia")
    con_domesticas = por_unidad(sesion, filtro, "provincia", min_registros=1, min_especies=1)
    sin_domesticas = por_unidad(
        sesion,
        FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024, clase="Mammalia", excluir_domesticas=True),
        "provincia",
        min_registros=1,
        min_especies=1,
    )
    assert con_domesticas.unidades[0].riqueza == 5
    assert sin_domesticas.unidades[0].riqueza == 3
    assert sin_domesticas.unidades[0].registros == 3


def test_la_celda_descarta_la_incertidumbre_por_encima_de_5_km(sesion, monkeypatch):
    monkeypatch.setenv("ESPACIAL_MAX_INCERTIDUMBRE_10KM_M", "5000")
    monkeypatch.setenv("DIVERSIDAD_MIN_REGISTROS_CELDA", "1")
    monkeypatch.setenv("DIVERSIDAD_MIN_ESPECIES_CELDA", "1")
    sesion.add(
        Taxon(
            taxon_key=1,
            scientific_name="A a",
            canonical_name="A a",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
        )
    )
    sesion.add(_occ(1, 1, "A Coruña"))
    lejos = _occ(2, 1, "Lugo")
    lejos.decimal_latitude = 40.0
    lejos.coordinate_uncertainty_m = 8_000
    cerca = _occ(3, 1, "Ourense")
    cerca.decimal_latitude = 41.0
    cerca.coordinate_uncertainty_m = 4_000
    sesion.add(lejos)
    sesion.add(cerca)
    sesion.flush()
    resultado = por_unidad(sesion, FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024), "cuadricula")
    assert len(resultado.unidades) == 2
    assert all(fila.registros == 1 for fila in resultado.unidades)


def test_28_km_no_ocupa_celda_4_km_si_y_sin_incertidumbre_tambien(sesion, monkeypatch):
    monkeypatch.setenv("ESPACIAL_MAX_INCERTIDUMBRE_10KM_M", "5000")
    monkeypatch.setenv("DIVERSIDAD_MIN_REGISTROS_CELDA", "1")
    monkeypatch.setenv("DIVERSIDAD_MIN_ESPECIES_CELDA", "1")
    from espacial import celda_10km, proyectar

    sesion.add(
        Taxon(
            taxon_key=1,
            scientific_name="A a",
            canonical_name="A a",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
        )
    )
    casos = (
        (1, 40.0, -8.0, 28_000),
        (2, 41.0, -7.0, 4_000),
        (3, 42.0, -6.0, None),
    )
    codigos = {}
    for clave, latitud, longitud, incertidumbre in casos:
        fila = _occ(clave, 1, "A Coruña")
        fila.decimal_latitude = latitud
        fila.decimal_longitude = longitud
        fila.coordinate_uncertainty_m = incertidumbre
        sesion.add(fila)
        codigos[incertidumbre] = celda_10km(*proyectar(latitud, longitud))
    sesion.flush()
    assert len(set(codigos.values())) == 3
    resultado = por_unidad(sesion, FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024), "cuadricula")
    ocupadas = {fila.unidad for fila in resultado.unidades}
    assert codigos[28_000] not in ocupadas
    assert codigos[4_000] in ocupadas
    assert codigos[None] in ocupadas
    assert len(ocupadas) == 2


def test_la_cuadricula_agrupa_por_celdas_de_10_km(sesion, monkeypatch):
    monkeypatch.setenv("DIVERSIDAD_MIN_REGISTROS_CELDA", "20")
    monkeypatch.setenv("DIVERSIDAD_MIN_ESPECIES_CELDA", "3")
    _especies(sesion)
    resultado = por_unidad(sesion, FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024), "cuadricula")
    assert resultado.unidades
    assert all(fila.unidad.startswith("10kmE") for fila in resultado.unidades)
    assert all(fila.muestreo == "datos insuficientes" for fila in resultado.unidades)
    con_indice = por_unidad(
        sesion,
        FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024),
        "cuadricula",
        min_registros=1,
        min_especies=1,
    )
    assert any(fila.chao1 is not None or fila.riqueza < 2 for fila in con_indice.unidades)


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


def _occ(
    clave: int,
    especie: int,
    provincia: str,
    comunidad: str = "Galicia",
    epiteto: str | None = None,
    raw_json: dict | None = None,
) -> Ocurrencia:
    return Ocurrencia(
        occurrence_key=clave,
        taxon_key=especie,
        species_key=especie,
        specific_epithet=epiteto,
        country_code="ES",
        year=2024,
        comunidad_gadm=comunidad or None,
        provincia_gadm=provincia or None,
        decimal_latitude=42.0 + (especie % 50) / 10,
        decimal_longitude=-8.0,
        event_date=f"2024-05-0{clave % 5 + 1}",
        raw_json=raw_json,
    )

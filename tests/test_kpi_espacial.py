"""EOO, AOO, exclusiones y la cuadrícula que sale a GeoJSON."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import pytest
from pyproj import Transformer

from espacial import NOTA_MAR, NOTA_UICN
from exportacion_gbif import exportar_mapa_html
from kpis.espacial import geojson_del_filtro, por_especie
from kpis.filtros import FiltroKpi
from kpis.vista import filas_indicador
from models import Dataset, Ingesta, Ocurrencia, Taxon

_A_GRADOS = Transformer.from_crs("EPSG:3035", "EPSG:4326", always_xy=True)
_X0 = 3_200_000
_Y0 = 2_200_000


def _grados(x: float, y: float) -> tuple[float, float]:
    lon, lat = _A_GRADOS.transform(x, y)
    return float(lat), float(lon)


def _cuadrado() -> list[tuple[float, float]]:
    return [
        _grados(_X0 + 100, _Y0 + 100),
        _grados(_X0 + 9_900, _Y0 + 100),
        _grados(_X0 + 9_900, _Y0 + 9_900),
        _grados(_X0 + 100, _Y0 + 9_900),
    ]


def _taxon(sesion, clave: int, nombre: str, estado: str = "ACCEPTED") -> None:
    sesion.add(
        Taxon(
            taxon_key=clave,
            scientific_name=nombre,
            canonical_name=nombre,
            taxon_rank="SPECIES",
            taxonomic_status=estado,
        )
    )


def _occ(
    clave: int,
    especie: int,
    lat: float,
    lon: float,
    year: int = 2017,
    event_date: str | None = "auto",
    **extra,
) -> Ocurrencia:
    if event_date == "auto":
        event_date = f"{year}-06-01"
    return Ocurrencia(
        occurrence_key=clave,
        taxon_key=especie,
        species_key=especie,
        country_code="ES",
        year=year,
        decimal_latitude=lat,
        decimal_longitude=lon,
        comunidad_gadm="Galicia",
        event_date=event_date,
        **extra,
    )


def _filtro(**extra) -> FiltroKpi:
    return FiltroKpi(
        paises=("ES",),
        excluir_domesticas=True,
        excluir_graves=True,
        excluir_duplicados=True,
        excluir_atipicas=False,
        excluir_incertidumbre=True,
        periodo_a_desde=2015,
        periodo_a_hasta=2019,
        periodo_b_desde=2020,
        periodo_b_hasta=2025,
        **extra,
    )


def test_el_cuadrado_y_las_exclusiones_se_cuentan_una_vez(sesion):
    _taxon(sesion, 10, "Lynx pardinus")
    _taxon(sesion, 11, "Lynx pardinus sinonimo", "SYNONYM")
    for indice, (lat, lon) in enumerate(_cuadrado()):
        sesion.add(_occ(indice + 1, 10, lat, lon, event_date=None))
    lat, lon = _cuadrado()[0]
    sesion.add(_occ(20, 10, lat, lon, specific_epithet="familiaris"))
    sesion.add(_occ(21, 10, lat, lon, issues="ZERO_COORDINATE"))
    sesion.add(_occ(22, 10, 41.0, -4.0, coordinate_uncertainty_m=27_600))
    sesion.add(Dataset(dataset_key="a" * 36, title="Uno"))
    sesion.add(Dataset(dataset_key="b" * 36, title="Dos"))
    sesion.add(_occ(23, 10, lat, lon, dataset_key="a" * 36))
    sesion.add(_occ(24, 10, lat, lon, dataset_key="b" * 36))
    lejos = _grados(_X0 + 100, _Y0 + 40_000)
    sesion.add(_occ(30, 10, lejos[0], lejos[1], year=2022))
    for indice, (latitud, longitud) in enumerate(_cuadrado()):
        sesion.add(_occ(40 + indice, 10, latitud, longitud, year=2022))
    sesion.add(_occ(50, 11, lat, lon, year=2017))
    sesion.flush()

    resultado = por_especie(sesion, _filtro(taxon_keys=(10, 11)))
    assert NOTA_UICN in resultado.avisos
    assert len(resultado.especies) == 1
    especie = resultado.especies[0]
    antes, despues = especie.medidas
    assert antes.usados == 5
    assert antes.exclusiones.domesticas == 1
    assert antes.exclusiones.graves == 1
    assert antes.exclusiones.duplicados == 1
    assert antes.exclusiones.incertidumbre == 1
    assert antes.exclusiones.alta == 1
    assert antes.exclusiones.generalizadas == 0
    assert antes.umbral_aoo_m == 2000
    assert antes.umbral_10km_m == 5000
    assert antes.eoo_km2 == pytest.approx(96.04, rel=0.01)
    assert antes.aoo_km2 == 16
    assert antes.celdas_10km == 1
    assert antes.referencia == "CR"
    assert despues.eoo_km2 is not None and despues.eoo_km2 > antes.eoo_km2
    assert especie.variacion_eoo is not None and especie.variacion_eoo > 0
    assert especie.variacion_aoo is not None


def test_cada_medida_usa_su_umbral_y_separa_la_generalizacion(sesion):
    _taxon(sesion, 10, "Lynx pardinus")
    for indice, (lat, lon) in enumerate(_cuadrado()):
        sesion.add(_occ(indice + 1, 10, lat, lon, event_date=None))
    centro = _grados(_X0 + 5_000, _Y0 + 5_000)
    sesion.add(_occ(10, 10, centro[0], centro[1], coordinate_uncertainty_m=3_000, event_date=None))
    sesion.add(
        _occ(
            11,
            10,
            41.0,
            -4.0,
            coordinate_uncertainty_m=28_000,
            raw_json={"informationWithheld": "Coordinate uncertainty increased to 28000m to protect threatened taxon"},
            event_date=None,
        )
    )
    sesion.add(_occ(12, 10, 42.0, -5.0, coordinate_uncertainty_m=7_070, event_date=None))
    esquina = _cuadrado()[0]
    sesion.add(
        _occ(
            13,
            10,
            esquina[0],
            esquina[1],
            coordinate_uncertainty_m=100,
            issues="COORDINATE_UNCERTAINTY",
            event_date=None,
        )
    )
    sesion.flush()
    medida = por_especie(
        sesion,
        FiltroKpi(paises=("ES",), anio_min=2017, anio_max=2017, excluir_incertidumbre=True),
    ).especies[0].medidas[0]
    assert medida.usados == 6
    assert medida.usados_aoo == 5
    assert medida.celdas_10km == 1
    assert medida.aoo_km2 == 16
    assert medida.exclusiones.generalizadas == 1
    assert medida.exclusiones.alta == 1
    assert medida.exclusiones.alta_aoo == 1
    assert medida.eoo_km2 == pytest.approx(96.04, rel=0.01)


def test_mezclar_peninsula_e_islas_avisa_del_mar(sesion):
    _taxon(sesion, 10, "Canis lupus")
    for indice, (lat, lon) in enumerate(((40.4, -3.7), (40.5, -3.6), (28.3, -16.5))):
        sesion.add(_occ(indice + 1, 10, lat, lon, year=2024))
    sesion.flush()
    resultado = por_especie(
        sesion,
        FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024, excluir_domesticas=True),
    )
    assert NOTA_MAR in resultado.avisos
    assert NOTA_MAR in resultado.especies[0].medidas[0].avisos


def test_una_descarga_cortada_marca_el_area_como_no_fiable(sesion):
    _taxon(sesion, 10, "Lynx pardinus")
    lat, lon = _cuadrado()[0]
    sesion.add(_occ(1, 10, lat, lon, year=2024))
    sesion.add(
        Ingesta(
            taxon_key=10,
            filtros={"paises": ["ES"], "year": "2024"},
            total_gbif=100,
            descargados=10,
            inicio=datetime(2024, 1, 1),
            estado="ok",
        )
    )
    sesion.flush()
    resultado = por_especie(sesion, FiltroKpi(paises=("ES",), anio_min=2024, anio_max=2024))
    assert resultado.especies[0].medidas[0].fiable is False


def test_el_geojson_sale_en_grados_con_el_codigo_de_celda(sesion):
    _taxon(sesion, 10, "Lynx pardinus")
    for indice, (lat, lon) in enumerate(_cuadrado()):
        sesion.add(_occ(indice + 1, 10, lat, lon, year=2024))
    sesion.flush()
    documento = geojson_del_filtro(
        sesion,
        FiltroKpi(
            paises=("ES",),
            anio_min=2024,
            anio_max=2024,
            excluir_domesticas=True,
            excluir_graves=True,
            excluir_duplicados=True,
            excluir_atipicas=True,
            excluir_incertidumbre=True,
        ),
    )
    assert documento["type"] == "FeatureCollection"
    assert len(documento["features"]) == 1
    feature = documento["features"][0]
    assert feature["properties"]["codigo"].startswith("10kmE")
    assert feature["properties"]["registros"] == 4
    assert feature["properties"]["especies"] == 1
    lon, lat = feature["geometry"]["coordinates"][0][0]
    assert -180 <= lon <= 180
    assert -90 <= lat <= 90


def test_el_mapa_tiene_las_capas_conmutables(tmp_path):
    cuadrado = _cuadrado()
    tabla = pd.DataFrame(
        {
            "decimalLatitude": [lat for lat, _lon in cuadrado] + [28.3],
            "decimalLongitude": [lon for _lat, lon in cuadrado] + [-16.5],
            "scientificName": ["Lynx pardinus"] * 4 + ["Canis lupus"],
            "nombre_comun": ["lince"] * 4 + ["lobo"],
            "countryCode": ["ES"] * 5,
            "year": [2024] * 5,
            "comunidad_gadm": ["Andalucía"] * 5,
            "basisOfRecord": ["HUMAN_OBSERVATION"] * 5,
            "categoria_iucn": ["EN"] * 5,
        }
    )
    destino, puntos, recortado = exportar_mapa_html(tabla, tmp_path / "mapa.html", especie="Lynx pardinus")
    html = destino.read_text(encoding="utf-8")
    assert puntos == 5
    assert recortado is False
    for capa in ("Mapa de calor", "EOO", "Celdas de 10 km", "Riqueza por celda", "Celdas de 10 km"):
        assert capa in html
    assert "lince" in html
    assert "UICN global: EN" in html


def test_el_mapa_no_dibuja_celdas_con_incertidumbre_de_decenas_de_km(tmp_path, monkeypatch):
    monkeypatch.setenv("ESPACIAL_MAX_INCERTIDUMBRE_10KM_M", "5000")
    cuadrado = _cuadrado()
    tabla = pd.DataFrame(
        {
            "decimalLatitude": [lat for lat, _lon in cuadrado],
            "decimalLongitude": [lon for _lat, lon in cuadrado],
            "scientificName": ["Lynx pardinus"] * 4,
            "coordinateUncertaintyInMeters": [28_000] * 4,
            "countryCode": ["ES"] * 4,
            "year": [2024] * 4,
        }
    )
    destino, _puntos, _recortado = exportar_mapa_html(tabla, tmp_path / "mapa.html")
    html = destino.read_text(encoding="utf-8")
    assert "Mapa de calor" in html
    assert "Celdas de 10 km" not in html
    assert "EOO" not in html


def test_el_tema_espacial_entra_en_la_tabla(sesion):
    _taxon(sesion, 10, "Lynx pardinus")
    lat, lon = _cuadrado()[0]
    sesion.add(_occ(1, 10, lat, lon, year=2024))
    sesion.flush()
    nodos, estado = filas_indicador("espacial", sesion, FiltroKpi(paises=("ES",)))
    assert nodos
    assert "1" in estado

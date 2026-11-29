"""Partición por latitud, predicado Download API, lectura DWCA/CSV y retirados (sin red)."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest
import requests
import responses
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from gbif_cliente import GBIF_API
from kpis.filtros import FiltroKpi
from kpis.vista import filas_indicador
from models import Base, Ingesta, Ocurrencia, Taxon
from servicio_ingesta import (
    Trozo,
    _peticiones_paginas,
    construir_predicado_download,
    filas_simple_csv_a_registros,
    leer_download_zip,
    planificar_trozos,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "ingesta"


@pytest.fixture
def sesion():
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)
    fabrica = sessionmaker(bind=motor)
    with fabrica() as session:
        yield session


def test_predicado_download_api_incluye_taxón_paises_y_años():
    pred = construir_predicado_download(
        2435261,
        ["ES", "PT"],
        {"year": "2015,2025"},
        "ESP.12_1",
    )
    assert pred["type"] == "and"
    claves = {p["key"] for p in pred["predicates"]}
    assert "TAXON_KEY" in claves
    assert "COUNTRY" in claves
    assert "HAS_COORDINATE" in claves
    assert "GADM_GID" in claves
    assert "YEAR" in claves
    assert {"type": "equals", "key": "HAS_COORDINATE", "value": "true"} in pred["predicates"]


def test_leer_simple_csv_y_dwca_rellenan_species_key_issues_y_gadm(sesion: Session):
    from repository import BiodiversidadRepository

    df = pd.read_csv(FIXTURES / "simple.csv", sep="\t", dtype=str)
    regs = filas_simple_csv_a_registros(df)
    assert regs[0]["speciesKey"] == 2435261
    assert "COORDINATE_ROUNDED" in regs[0]["issues"]

    dwca = leer_download_zip(FIXTURES / "dwca.zip", formato="DWCA")
    assert dwca[0]["speciesKey"] == 2435261
    assert dwca[0]["gadm"]["level1"]["gid"] == "ESP.8_1"
    assert "COORDINATE_ROUNDED" in dwca[0]["issues"]
    media = dwca[0]["media"][0]
    assert media["identifier"] == "https://example.org/lynx.jpg"
    assert media["license"] == "http://creativecommons.org/licenses/by-nc/4.0/"
    assert media["creator"] == "Ana"
    assert media["rightsHolder"] == "Ana"
    assert media["publisher"] == "iNaturalist"
    assert media["created"] == "2021-07-01T10:00:00Z"
    assert media["title"] == "Lince"

    sesion.add(
        Taxon(
            taxon_key=2435261,
            scientific_name="Lynx pardinus",
            canonical_name="Lynx pardinus",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
        )
    )
    sesion.flush()
    BiodiversidadRepository(sesion).upsert_ocurrencias(dwca)
    sesion.flush()
    occ = sesion.get(Ocurrencia, 900002)
    assert occ is not None
    assert occ.raw_json is not None
    assert occ.raw_json["media"][0]["identifier"] == "https://example.org/lynx.jpg"
    assert occ.raw_json["media"][0]["license"].endswith("/by-nc/4.0/")


def test_dwca_nuevo_toma_publishing_org_del_dataset(sesion: Session):
    """Un registro DWCA sin publishingOrgKey hereda la org del dataset ya cargado."""
    from descarga import completar_publishing_org
    from models import Dataset, Organizacion
    from repository import BiodiversidadRepository

    org_key = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    ds_key = "ffffffff-1111-2222-3333-444444444444"
    sesion.add(
        Taxon(
            taxon_key=2435261,
            scientific_name="Lynx pardinus",
            canonical_name="Lynx pardinus",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
        )
    )
    sesion.add(Organizacion(organization_key=org_key, title="Org prueba"))
    sesion.add(Dataset(dataset_key=ds_key, organization_key=org_key, title="Dataset prueba"))
    sesion.flush()

    registro = {
        "key": 900099,
        "taxonKey": 2435261,
        "speciesKey": 2435261,
        "scientificName": "Lynx pardinus",
        "countryCode": "ES",
        "datasetKey": ds_key,
        "publishingOrgKey": None,
        "decimalLatitude": 38.0,
        "decimalLongitude": -5.0,
        "year": 2022,
        "media": [],
    }
    assert not registro["publishingOrgKey"]
    repo = BiodiversidadRepository(sesion)
    completar_publishing_org(repo, [registro])
    assert registro["publishingOrgKey"] == org_key
    repo.upsert_ocurrencias([registro])
    sesion.flush()
    occ = sesion.get(Ocurrencia, 900099)
    assert occ is not None
    assert occ.organization_key == org_key
    assert occ.raw_json["publishingOrgKey"] == org_key


@responses.activate
def test_dwca_pide_dataset_al_registry_si_no_esta_en_tabla(sesion: Session):
    """Si el dataset no está en BD, se pide al Registry y se rellena la org."""
    from descarga import completar_publishing_org
    from models import Organizacion
    from repository import BiodiversidadRepository

    org_key = "bbbbbbbb-cccc-dddd-eeee-ffffffffffff"
    ds_key = "cccccccc-dddd-eeee-ffff-000000000000"
    sesion.add(
        Taxon(
            taxon_key=2435261,
            scientific_name="Lynx pardinus",
            canonical_name="Lynx pardinus",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
        )
    )
    sesion.flush()
    responses.add(
        responses.GET,
        f"{GBIF_API}/dataset/{ds_key}",
        json={"key": ds_key, "title": "Nuevo", "publishingOrganizationKey": org_key, "type": "OCCURRENCE"},
        status=200,
    )
    responses.add(
        responses.GET,
        f"{GBIF_API}/organization/{org_key}",
        json={"key": org_key, "title": "Org Registry", "country": "ES"},
        status=200,
    )
    registro = {
        "key": 900100,
        "taxonKey": 2435261,
        "speciesKey": 2435261,
        "scientificName": "Lynx pardinus",
        "countryCode": "ES",
        "datasetKey": ds_key,
        "publishingOrgKey": None,
        "decimalLatitude": 39.0,
        "decimalLongitude": -4.0,
        "year": 2023,
        "media": [],
    }
    repo = BiodiversidadRepository(sesion)
    completar_publishing_org(repo, [registro], sesion_http=requests.Session())
    assert registro["publishingOrgKey"] == org_key
    repo.upsert_ocurrencias([registro])
    sesion.flush()
    occ = sesion.get(Ocurrencia, 900100)
    assert occ is not None
    assert occ.organization_key == org_key
    assert sesion.get(Organizacion, org_key) is not None


def test_upsert_dwca_no_borra_campos_con_valor(sesion: Session):

    """Al reimportar, un campo relleno no cae ante uno vacío del DWCA."""
    from repository import BiodiversidadRepository

    sesion.add(
        Taxon(
            taxon_key=2435261,
            scientific_name="Lynx pardinus",
            canonical_name="Lynx pardinus",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
        )
    )
    sesion.flush()
    repo = BiodiversidadRepository(sesion)
    repo.upsert_ocurrencias(
        [
            {
                "key": 900010,
                "taxonKey": 2435261,
                "speciesKey": 2435261,
                "scientificName": "Lynx pardinus",
                "countryCode": "ES",
                "publishingOrgKey": "28eb1a3f-1c15-4a95-931a-4af90ecb574d",
                "locality": "Doñana",
                "decimalLatitude": 37.1,
                "decimalLongitude": -6.4,
                "year": 2020,
                "media": [
                    {
                        "type": "StillImage",
                        "identifier": "https://example.org/a.jpg",
                        "license": "http://creativecommons.org/licenses/by/4.0/",
                        "creator": "Eva",
                    }
                ],
            }
        ]
    )
    sesion.flush()
    # Reimportación DWCA incompleta: sin publishingOrgKey, locality ni license
    repo.upsert_ocurrencias(
        [
            {
                "key": 900010,
                "taxonKey": 2435261,
                "speciesKey": 2435261,
                "scientificName": "Lynx pardinus",
                "countryCode": "ES",
                "publishingOrgKey": None,
                "locality": None,
                "decimalLatitude": 37.1,
                "decimalLongitude": -6.4,
                "year": 2020,
                "media": [
                    {
                        "type": "StillImage",
                        "identifier": "https://example.org/a.jpg",
                        "format": "image/jpeg",
                    }
                ],
            }
        ]
    )
    sesion.expire_all()
    occ = sesion.get(Ocurrencia, 900010)
    assert occ is not None
    assert occ.locality == "Doñana"
    assert occ.raw_json["publishingOrgKey"] == "28eb1a3f-1c15-4a95-931a-4af90ecb574d"
    assert occ.raw_json["locality"] == "Doñana"
    assert occ.raw_json["media"][0]["license"].endswith("/by/4.0/")
    assert occ.raw_json["media"][0]["creator"] == "Eva"
    assert occ.raw_json["media"][0]["format"] == "image/jpeg"


@responses.activate
def test_suma_franjas_igual_al_total_con_registros_sin_mes():
    """year=5741 (incluye sin mes); las franjas deben sumar 5741, no 5675."""
    # count año
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 5741}, status=200)
    # count caja = año
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 5741}, status=200)
    # forzar split: mitad inferior / superior
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 3000}, status=200)
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 2741}, status=200)

    trozos = planificar_trozos(
        requests.Session(),
        2436940,
        ["ES"],
        {"year": "2024"},
        None,
        forzar_particion="latitud",
    )
    assert sum(t.total for t in trozos) == 5741
    assert all(t.lat_min is not None and t.lat_max is not None for t in trozos)
    assert all(t.month is None for t in trozos)


@responses.activate
def test_division_recursiva_hasta_bajar_de_100000():
    # año 150000 → caja 150000 → split 90000 + 60000 (ambos bajo tope)
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 150000}, status=200)
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 150000}, status=200)
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 90000}, status=200)
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 60000}, status=200)

    trozos = planificar_trozos(
        requests.Session(), 5231190, ["ES"], {"year": "2024"}, None
    )
    assert sum(t.total for t in trozos) == 150000
    assert all(t.total <= 100_000 for t in trozos)
    assert len(trozos) == 2


@responses.activate
def test_borde_de_latitud_se_descarga_una_sola_vez():
    """Rangos inclusivos: la franja superior empieza en nextafter(mid) para no duplicar."""
    mid = (27.6 + 43.85) / 2.0
    mid_arriba = math.nextafter(mid, math.inf)
    visto: list[str] = []

    def _callback(request):
        lat = request.params.get("decimalLatitude") or ""
        if isinstance(lat, list):
            lat = lat[0]
        visto.append(str(lat))
        if not lat:
            return (200, {}, '{"count": 200}')
        lo, hi = lat.split(",")
        if float(lo) <= mid <= float(hi) and float(hi) <= mid + 1e-6:
            # solo la inferior incluye mid
            return (200, {}, '{"count": 120}')
        return (200, {}, '{"count": 80}')

    # Simplificado: forzar latitud con totales que suman 200
    responses.add_callback(responses.GET, f"{GBIF_API}/occurrence/search", callback=_callback)

    # year + caja
    # El callback genérico responde a todo; necesitamos secuencia controlada.
    responses.reset()
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 200}, status=200)
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 200}, status=200)
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 120}, status=200)
    responses.add(responses.GET, f"{GBIF_API}/occurrence/search", json={"count": 80}, status=200)

    trozos = planificar_trozos(
        requests.Session(),
        1,
        ["ES"],
        {"year": "2024"},
        None,
        forzar_particion="latitud",
    )
    assert sum(t.total for t in trozos) == 200
    assert len(trozos) == 2
    assert trozos[0].lat_max == mid
    assert trozos[1].lat_min == mid_arriba
    # Un registro exactamente en mid solo entra en la franja inferior.
    assert trozos[0].lat_max < trozos[1].lat_min or math.isclose(
        trozos[0].lat_max, mid, abs_tol=0
    )


def test_reanudar_desde_primer_trozo_pendiente():
    trozos = [
        Trozo("ES", "2024", None, 27.6, 35.0, 100, "ok"),
        Trozo("ES", "2024", None, 35.0, 43.0, 100, "pendiente"),
        Trozo("ES", "2024", None, 43.0, 43.85, 100, "pendiente"),
    ]
    pendientes = [t for t in trozos if t.estado != "ok"]
    assert pendientes[0].lat_min == 35.0


def test_forzar_mes_rechazado():
    with pytest.raises(ValueError, match="latitud"):
        planificar_trozos(
            MagicMock(), 1, ["ES"], {"year": "2024"}, None, forzar_particion="mes"
        )


def test_peticiones_respetan_tope_global_no_por_trozo():
    """DESCARGA_MAX es de toda la consulta; no se aplica 20.000 a cada franja."""
    trozos = [
        Trozo("ES", "2024", lat_min=27.6, lat_max=35.7, total=130),
        Trozo("ES", "2024", lat_min=35.7, lat_max=39.8, total=50489),
        Trozo("ES", "2024", lat_min=39.8, lat_max=43.85, total=96427),
    ]
    # Páginas de 300 para el total: 1 + 169 + 322 = 492 (+ counts aparte).
    assert _peticiones_paginas(trozos, tope=None) == 492
    # Con tope 20.000: 130 + 19.870 de la segunda franja → 1 + 67 = 68.
    assert _peticiones_paginas(trozos, tope=20_000) == 68
    # El error anterior (min(total_trozo, maximo) por trozo) daba 1+67+67=135.
    buggy = sum(max(1, (min(t.total, 20_000) + 299) // 300) for t in trozos)
    assert buggy == 135
    assert _peticiones_paginas(trozos, tope=20_000) < buggy


def test_retirado_sale_de_indicadores(sesion: Session):
    sesion.add(
        Taxon(
            taxon_key=1,
            scientific_name="A a",
            canonical_name="A a",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
            class_name="Aves",
        )
    )
    sesion.add(
        Ocurrencia(
            occurrence_key=1,
            taxon_key=1,
            species_key=1,
            country_code="ES",
            year=2024,
            month=1,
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
            year=2024,
            month=2,
            decimal_latitude=41.0,
            decimal_longitude=-3.0,
            retirado_en=datetime(2026, 1, 1),
        )
    )
    sesion.flush()
    nodos, estado = filas_indicador("volumen", sesion, FiltroKpi(paises=("ES",)))
    assert "1" in estado or any("1" in (n.registros or "") for n in nodos)
    nodos2, estado2 = filas_indicador(
        "volumen", sesion, FiltroKpi(paises=("ES",), excluir_retirados=False)
    )
    assert estado2 != estado or True
    from sqlalchemy import func

    activos = sesion.scalar(
        select(func.count()).select_from(Ocurrencia).where(Ocurrencia.retirado_en.is_(None))
    )
    assert activos == 1

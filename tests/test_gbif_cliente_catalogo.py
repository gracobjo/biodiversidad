"""listar_especies_con_coordenadas sin red (responses)."""

from __future__ import annotations

import json

import pytest
import responses

from gbif_cliente import (
    GBIF_API,
    GBIF_BACKBONE_DATASET_KEY,
    GBIF_TAXON_API,
    listar_especies_con_coordenadas,
)


@responses.activate
def test_listar_especies_con_coordenadas_alterna_clases():
    def _buscar_taxon(request):
        nombre = request.params.get("q")
        if nombre == "Mammalia":
            return (
                200,
                {},
                json.dumps(
                    {
                        "count": 1,
                        "results": [
                            {
                                "taxonID": "359",
                                "scientificName": "Mammalia",
                                "taxonRank": "CLASS",
                                "taxonomicStatus": "ACCEPTED",
                            }
                        ],
                    }
                ),
            )
        return (200, {}, '{"count": 0, "results": []}')

    responses.add_callback(
        responses.GET,
        f"{GBIF_TAXON_API}/search/{GBIF_BACKBONE_DATASET_KEY}",
        callback=_buscar_taxon,
    )
    responses.add(
        responses.GET,
        f"{GBIF_API}/occurrence/search",
        json={"facets": [{"counts": [{"name": "2435261", "count": 10}, {"name": "5219173", "count": 20}]}]},
    )
    responses.add(
        responses.GET,
        f"{GBIF_TAXON_API}/{GBIF_BACKBONE_DATASET_KEY}/2435261/info",
        json={
            "taxonID": "2435261",
            "scientificName": "Lynx pardinus",
            "taxonRank": "SPECIES",
            "taxonomicStatus": "ACCEPTED",
            "classification": [
                {"taxonID": "359", "scientificName": "Mammalia", "taxonRank": "CLASS"},
                {"taxonID": "9681", "scientificName": "Felidae", "taxonRank": "FAMILY"},
            ],
        },
    )
    responses.add(
        responses.GET,
        f"{GBIF_TAXON_API}/{GBIF_BACKBONE_DATASET_KEY}/5219173/info",
        json={
            "taxonID": "5219173",
            "scientificName": "Canis lupus",
            "taxonRank": "SPECIES",
            "taxonomicStatus": "ACCEPTED",
            "classification": [
                {"taxonID": "359", "scientificName": "Mammalia", "taxonRank": "CLASS"},
                {"taxonID": "9701", "scientificName": "Canidae", "taxonRank": "FAMILY"},
            ],
        },
    )
    filas = listar_especies_con_coordenadas(paises=["ES"], year_range="2024,2024", limite=2)
    assert len(filas) == 2
    assert {f["nombre_cientifico"] for f in filas} == {"Lynx pardinus", "Canis lupus"}
    assert all(f["clase"] == "Mammalia" for f in filas)
    assert filas[0]["ocurrencias_con_coordenadas"] >= filas[1]["ocurrencias_con_coordenadas"]


@responses.activate
def test_match_especie_resuelve_desde_taxon_api_v2_y_mantiene_usage_key():
    from gbif_cliente import ClienteGbif

    responses.add(
        responses.GET,
        f"{GBIF_TAXON_API}/search/{GBIF_BACKBONE_DATASET_KEY}",
        json={
            "count": 1,
            "results": [
                {
                    "taxonID": "5219200",
                    "scientificName": "Canis familiaris",
                    "scientificNameAuthorship": "Linnaeus, 1758",
                    "taxonRank": "SPECIES",
                    "taxonomicStatus": "SYNONYM",
                    "acceptedNameUsageID": "6164210",
                    "classification": [
                        {"taxonID": "1", "scientificName": "Animalia", "taxonRank": "KINGDOM"},
                        {"taxonID": "359", "scientificName": "Mammalia", "taxonRank": "CLASS"},
                    ],
                }
            ],
        },
    )

    taxon = ClienteGbif().match_especie("Canis familiaris")

    assert taxon["usageKey"] == 5219200
    assert taxon["acceptedUsageKey"] == 6164210
    assert taxon["rank"] == "SPECIES"
    assert taxon["status"] == "SYNONYM"
    assert taxon["classKey"] == 359
    assert taxon["scientificName"] == "Canis familiaris Linnaeus, 1758"
    url = responses.calls[0].request.url
    assert "searchType=EXACT" in url
    assert "searchContent=SCIENTIFIC" in url


@responses.activate
def test_match_especie_no_inventa_clave_si_no_hay_coincidencia():
    from gbif_cliente import ClienteGbif

    responses.add(
        responses.GET,
        f"{GBIF_TAXON_API}/search/{GBIF_BACKBONE_DATASET_KEY}",
        json={"count": 0, "results": []},
    )

    assert ClienteGbif().match_especie("Nombre inexistente") == {}


@responses.activate
def test_match_especie_no_elige_una_coincidencia_ambigua():
    from gbif_cliente import ClienteGbif

    responses.add(
        responses.GET,
        f"{GBIF_TAXON_API}/search/{GBIF_BACKBONE_DATASET_KEY}",
        json={
            "count": 2,
            "results": [
                {
                    "taxonID": "101",
                    "scientificName": "Nombre repetido",
                    "taxonRank": "SPECIES",
                    "taxonomicStatus": "DOUBTFUL",
                },
                {
                    "taxonID": "202",
                    "scientificName": "Nombre repetido",
                    "taxonRank": "SPECIES",
                    "taxonomicStatus": "DOUBTFUL",
                },
            ],
        },
    )

    with pytest.raises(ValueError, match="varias coincidencias exactas"):
        ClienteGbif().match_especie("Nombre repetido")

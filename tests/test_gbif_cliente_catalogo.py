"""listar_especies_con_coordenadas sin red (responses)."""

from __future__ import annotations

import responses

from gbif_cliente import GBIF_API, listar_especies_con_coordenadas


@responses.activate
def test_listar_especies_con_coordenadas_alterna_clases():
    def _match(request):
        nombre = request.params.get("name")
        if nombre == "Mammalia":
            return (
                200,
                {},
                '{"usageKey": 359, "rank": "CLASS", "canonicalName": "Mammalia"}',
            )
        return (200, {}, '{"usageKey": null}')

    responses.add_callback(responses.GET, f"{GBIF_API}/species/match", callback=_match)
    responses.add(
        responses.GET,
        f"{GBIF_API}/occurrence/search",
        json={"facets": [{"counts": [{"name": "2435261", "count": 10}, {"name": "5219173", "count": 20}]}]},
    )
    responses.add(
        responses.GET,
        f"{GBIF_API}/species/2435261",
        json={"canonicalName": "Lynx pardinus", "class": "Mammalia", "family": "Felidae"},
    )
    responses.add(
        responses.GET,
        f"{GBIF_API}/species/5219173",
        json={"canonicalName": "Canis lupus", "class": "Mammalia", "family": "Canidae"},
    )

    filas = listar_especies_con_coordenadas(paises=["ES"], year_range="2024,2024", limite=2)
    assert len(filas) == 2
    assert {f["nombre_cientifico"] for f in filas} == {"Lynx pardinus", "Canis lupus"}
    assert all(f["clase"] == "Mammalia" for f in filas)
    assert filas[0]["ocurrencias_con_coordenadas"] >= filas[1]["ocurrencias_con_coordenadas"]

"""Fachada pandas: species_key y registros retirados."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime

import consulta_gbif
from models import Dataset, Organizacion, Ocurrencia, Taxon


def test_cargar_ocurrencias_filtra_por_species_key_y_excluye_retirados(sesion, monkeypatch):
    @contextmanager
    def _sesion_prueba():
        yield sesion

    monkeypatch.setattr(consulta_gbif, "get_session", _sesion_prueba)

    sesion.add_all(
        [
            Taxon(
                taxon_key=999001,
                scientific_name="Lynx pardinus",
                canonical_name="Lynx pardinus",
                taxon_rank="SPECIES",
            ),
            Taxon(
                taxon_key=999002,
                scientific_name="Lynx pardinus subsp.",
                canonical_name="Lynx pardinus subsp.",
                taxon_rank="SUBSPECIES",
            ),
            Organizacion(organization_key="org-consulta-x", title="Org"),
            Dataset(dataset_key="ds-consulta-x", title="DS", organization_key="org-consulta-x"),
        ]
    )
    sesion.flush()
    sesion.add_all(
        [
            Ocurrencia(
                occurrence_key=910001,
                taxon_key=999001,
                species_key=999001,
                dataset_key="ds-consulta-x",
                organization_key="org-consulta-x",
                country_code="ES",
                year=2024,
                scientific_name="Lynx pardinus",
            ),
            Ocurrencia(
                occurrence_key=910002,
                taxon_key=999002,
                species_key=999001,
                dataset_key="ds-consulta-x",
                organization_key="org-consulta-x",
                country_code="ES",
                year=2024,
                scientific_name="Lynx pardinus subsp.",
            ),
            Ocurrencia(
                occurrence_key=910003,
                taxon_key=999001,
                species_key=999001,
                dataset_key="ds-consulta-x",
                organization_key="org-consulta-x",
                country_code="ES",
                year=2024,
                scientific_name="Lynx pardinus",
                retirado_en=datetime(2024, 1, 1),
            ),
        ]
    )
    sesion.flush()

    df = consulta_gbif.cargar_ocurrencias(paises=["ES"], taxon_key=999001, excluir_retirados=True)
    assert set(df["key"].tolist()) == {910001, 910002}
    assert "speciesKey" in df.columns

    df_todos = consulta_gbif.cargar_ocurrencias(paises=["ES"], taxon_key=999001, excluir_retirados=False)
    assert set(df_todos["key"].tolist()) == {910001, 910002, 910003}


def test_consultar_campos_raw_json_usa_json_array_length_en_sqlite(sesion, monkeypatch):
    @contextmanager
    def _sesion_prueba():
        yield sesion

    monkeypatch.setattr(consulta_gbif, "get_session", _sesion_prueba)
    sesion.add_all(
        [
            Ocurrencia(
                occurrence_key=920001,
                year=2024,
                country_code="ES",
                scientific_name="Canis lupus",
                raw_json={"media": [{"identifier": "https://example.test/a.jpg"}], "habitat": "bosque"},
            ),
            Ocurrencia(
                occurrence_key=920002,
                year=2023,
                country_code="ES",
                scientific_name="Canis lupus",
                raw_json={"habitat": "matorral"},
            ),
            Ocurrencia(
                occurrence_key=920003,
                year=2022,
                country_code="ES",
                scientific_name="Canis lupus",
                raw_json={},
            ),
        ]
    )
    sesion.flush()

    df = consulta_gbif.consultar_campos_raw_json(limite=15)
    assert set(df["occurrence_key"].tolist()) == {920001, 920002}
    foto = df.loc[df["occurrence_key"] == 920001].iloc[0]
    assert foto["num_archivos_media"] == 1
    assert foto["habitat_json"] == "bosque"

"""La especie se enlaza por species_key, el sinónimo no sale en las listas y el perro tiene dos formas."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.pool import StaticPool

from herramientas.reparar_taxones import reparar
from kpis.filtros import FiltroKpi
from kpis.taxonomia import lobo_y_perro, por_taxon
from models import Ocurrencia, Taxon
from repository import BiodiversidadRepository, canonical_sin_autor

_MIGRACION = Path(__file__).resolve().parents[1] / "migraciones" / "002_species_key.py"
_LOBO = 5219173
_FAMILIARIS = 5219200
_SUBESPECIE = 6164210


def _registro(**cambios) -> dict:
    base = {
        "kingdom": "Animalia",
        "phylum": "Chordata",
        "class": "Mammalia",
        "order": "Carnivora",
        "family": "Canidae",
        "genus": "Canis",
        "species": "Canis lupus",
        "speciesKey": _LOBO,
        "countryCode": "ES",
        "year": 2024,
        "decimalLatitude": 40.4,
        "decimalLongitude": -3.7,
    }
    base.update(cambios)
    return base


def _cargar(repo: BiodiversidadRepository) -> None:
    repo.upsert_taxon(
        {
            "usageKey": _LOBO,
            "scientificName": "Canis lupus",
            "canonicalName": "Canis lupus",
            "rank": "SPECIES",
            "status": "ACCEPTED",
            "kingdom": "Animalia",
            "family": "Canidae",
            "species": "Canis lupus",
        }
    )
    repo.upsert_ocurrencias(
        [
            _registro(
                key=1,
                taxonKey=_LOBO,
                scientificName="Canis lupus",
                taxonRank="SPECIES",
                taxonomicStatus="ACCEPTED",
                specificEpithet="lupus",
            ),
            _registro(
                key=2,
                taxonKey=_FAMILIARIS,
                scientificName="Canis familiaris",
                taxonRank="SPECIES",
                taxonomicStatus="SYNONYM",
                specificEpithet="familiaris",
            ),
            _registro(
                key=3,
                taxonKey=_SUBESPECIE,
                scientificName="Canis lupus familiaris",
                taxonRank="SUBSPECIES",
                taxonomicStatus="ACCEPTED",
                specificEpithet="lupus",
                infraspecificEpithet="familiaris",
            ),
        ]
    )


def test_filtrar_por_la_especie_incluye_sinonimo_y_subespecie(sesion):
    repo = BiodiversidadRepository(sesion)
    _cargar(repo)
    sesion.expire_all()
    filas = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, taxon_key=_LOBO)
    assert {fila.occurrence_key for fila in filas} == {1, 2, 3}
    assert repo.contar_ocurrencias(paises=None, solo_lobo_silvestre=False) == 3
    solo_lobo = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=True, taxon_key=_LOBO)
    assert {fila.occurrence_key for fila in solo_lobo} == {1}
    reparto = lobo_y_perro(sesion)
    assert reparto.lobo_silvestre == 1
    assert reparto.perro_domestico == 2
    perro_especie = sesion.get(Ocurrencia, 2)
    perro_subespecie = sesion.get(Ocurrencia, 3)
    lobo = sesion.get(Ocurrencia, 1)
    assert perro_especie is not None and perro_especie.es_perro_domestico
    assert perro_subespecie is not None and perro_subespecie.es_perro_domestico
    assert lobo is not None and lobo.es_lobo_silvestre
    assert not lobo.es_perro_domestico


def test_la_lista_tiene_canis_lupus_y_no_el_sinonimo_ni_la_subespecie(sesion):
    repo = BiodiversidadRepository(sesion)
    _cargar(repo)
    sesion.expire_all()
    nombres = [nombre for _clave, nombre in repo.listar_taxones()]
    assert "Canis lupus" in nombres
    assert "Canis familiaris" not in nombres
    assert "Canis lupus familiaris" not in nombres
    con_familia = [nombre for _clave, nombre, _familia in repo.listar_taxones_con_familia()]
    assert con_familia == nombres
    sinonimo = sesion.get(Taxon, _FAMILIARIS)
    assert sinonimo is not None
    assert sinonimo.taxonomic_status == "SYNONYM"


def test_reinsertar_no_duplica_ni_pisa_un_taxon_completo(sesion):
    repo = BiodiversidadRepository(sesion)
    _cargar(repo)
    completo = sesion.get(Taxon, _LOBO)
    assert completo is not None
    assert completo.kingdom == "Animalia"
    assert completo.taxonomic_status == "ACCEPTED"
    antes = sesion.scalar(select(func.count()).select_from(Taxon))
    repo.upsert_ocurrencias(
        [
            _registro(
                key=2,
                taxonKey=_FAMILIARIS,
                scientificName="Canis familiaris pisado",
                taxonRank="SPECIES",
                taxonomicStatus="SYNONYM",
                specificEpithet="familiaris",
                kingdom="Otro",
            )
        ]
    )
    sesion.expire_all()
    assert sesion.scalar(select(func.count()).select_from(Taxon)) == antes
    lobo = sesion.get(Taxon, _LOBO)
    assert lobo is not None
    assert lobo.scientific_name == "Canis lupus"
    assert lobo.kingdom == "Animalia"
    assert lobo.taxonomic_status == "ACCEPTED"
    sinonimo = sesion.get(Taxon, _FAMILIARIS)
    assert sinonimo is not None
    assert sinonimo.scientific_name == "Canis familiaris"


def test_la_ficha_minima_guarda_el_canonical_sin_autor(sesion):
    repo = BiodiversidadRepository(sesion)
    repo.upsert_ocurrencias(
        [
            _registro(
                key=10,
                taxonKey=60,
                speciesKey=61,
                scientificName="Meles meles (Linnaeus, 1758)",
                species="Meles meles",
                genericName="Meles",
                specificEpithet="meles",
                taxonRank="SPECIES",
                taxonomicStatus="ACCEPTED",
            ),
            {
                "key": 11,
                "taxonKey": 70,
                "speciesKey": 70,
                "scientificName": "Talpa occidentalis Cabrera, 1907",
                "taxonRank": "SPECIES",
                "taxonomicStatus": "ACCEPTED",
                "countryCode": "ES",
                "year": 2024,
            },
            _registro(
                key=12,
                taxonKey=80,
                speciesKey=61,
                scientificName="Canis lupus familiaris Linnaeus, 1758",
                genericName="Canis",
                specificEpithet="lupus",
                infraspecificEpithet="familiaris",
                taxonRank="SUBSPECIES",
                taxonomicStatus="ACCEPTED",
            ),
        ]
    )
    sesion.expire_all()
    especie = sesion.get(Taxon, 61)
    sinonimo_de_rango = sesion.get(Taxon, 60)
    topo = sesion.get(Taxon, 70)
    subespecie = sesion.get(Taxon, 80)
    assert especie is not None and especie.canonical_name == "Meles meles"
    assert sinonimo_de_rango is not None and sinonimo_de_rango.canonical_name == "Meles meles"
    assert "Linnaeus" not in (sinonimo_de_rango.canonical_name or "")
    assert topo is not None and topo.canonical_name == "Talpa occidentalis"
    assert subespecie is not None and subespecie.canonical_name == "Canis lupus familiaris"
    assert canonical_sin_autor("Sus scrofa Linnaeus, 1758") == "Sus scrofa"


def test_la_reparacion_rellena_canonical_vacio_sin_pisar_el_que_existe(sesion):
    sesion.add(
        Taxon(
            taxon_key=1,
            scientific_name="Meles meles (Linnaeus, 1758)",
            canonical_name=None,
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
        )
    )
    sesion.add(
        Taxon(
            taxon_key=2,
            scientific_name="Canis lupus",
            canonical_name="Canis lupus",
            taxon_rank="SPECIES",
            taxonomic_status="ACCEPTED",
        )
    )
    sesion.add(
        Ocurrencia(
            occurrence_key=1,
            taxon_key=1,
            species_key=1,
            scientific_name="Meles meles (Linnaeus, 1758)",
            raw_json={
                "taxonKey": 1,
                "speciesKey": 1,
                "scientificName": "Meles meles (Linnaeus, 1758)",
                "species": "Meles meles",
                "genericName": "Meles",
                "specificEpithet": "meles",
            },
        )
    )
    sesion.add(
        Ocurrencia(
            occurrence_key=2,
            taxon_key=2,
            species_key=2,
            scientific_name="Canis lupus",
            raw_json={"taxonKey": 2, "speciesKey": 2, "species": "Canis lupus familiaris"},
        )
    )
    sesion.flush()
    simulado = reparar(sesion, simular=True, migrar=False)
    assert simulado["simulado"] is True
    assert simulado["antes_canonical_vacio"] == 1
    assert simulado["canonical_rellenados"] == 1
    assert sesion.get(Taxon, 1).canonical_name is None
    escrito = reparar(sesion, simular=False, migrar=False)
    sesion.expire_all()
    assert sesion.get(Taxon, 1).canonical_name == "Meles meles"
    assert sesion.get(Taxon, 2).canonical_name == "Canis lupus"
    assert escrito["despues_canonical_vacio"] == 0
    otra = reparar(sesion, simular=False, migrar=False)
    assert otra["canonical_rellenados"] == 0
    assert otra["antes_canonical_vacio"] == 0


def test_el_ranking_separa_lobo_y_perro_y_la_exclusion_deja_solo_el_lobo(sesion):
    repo = BiodiversidadRepository(sesion)
    _cargar(repo)
    sesion.expire_all()
    juntos = {fila.nombre: fila.total for fila in por_taxon(sesion, FiltroKpi())}
    assert juntos["Canis lupus — lobo"] == 1
    assert juntos["Canis lupus familiaris — perro"] == 2
    solo_lobo = por_taxon(sesion, FiltroKpi(excluir_domesticas=True))
    assert [fila.nombre for fila in solo_lobo] == ["Canis lupus — lobo"]
    assert solo_lobo[0].total == 1


def test_la_reparacion_rellena_los_null_y_la_segunda_pasada_no_cambia_nada(sesion):
    crudo = _registro(
        key=9,
        taxonKey=_FAMILIARIS,
        scientificName="Canis familiaris",
        taxonRank="SPECIES",
        taxonomicStatus="SYNONYM",
        specificEpithet="familiaris",
    )
    sesion.add(Ocurrencia(occurrence_key=9, scientific_name="Canis familiaris", raw_json=crudo))
    sesion.flush()
    simulado = reparar(sesion, simular=True, migrar=False)
    assert simulado["simulado"] is True
    assert simulado["taxones_creados"] == 2
    assert sesion.get(Ocurrencia, 9).taxon_key is None
    escrito = reparar(sesion, simular=False, migrar=False)
    sesion.expire_all()
    fila = sesion.get(Ocurrencia, 9)
    assert fila is not None
    assert fila.taxon_key == _FAMILIARIS
    assert fila.species_key == _LOBO
    assert escrito["despues_taxon_null"] == 0
    assert escrito["despues_species_null"] == 0
    otra = reparar(sesion, simular=False, migrar=False)
    assert otra["taxones_creados"] == 0
    assert otra["despues_taxon_null"] == 0
    assert otra["despues_species_null"] == 0


def test_la_migracion_002_se_puede_ejecutar_dos_veces():
    spec = importlib.util.spec_from_file_location("migracion_species_key", _MIGRACION)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with motor.begin() as conexion:
        conexion.execute(text("CREATE TABLE taxones (taxon_key INTEGER PRIMARY KEY)"))
        conexion.execute(text("INSERT INTO taxones (taxon_key) VALUES (5219173)"))
        conexion.execute(
            text("CREATE TABLE ocurrencias (occurrence_key INTEGER PRIMARY KEY, taxon_key INTEGER, raw_json TEXT)")
        )
        conexion.execute(
            text("INSERT INTO ocurrencias (occurrence_key, raw_json) VALUES (1, :raw)"),
            {"raw": json.dumps({"taxonKey": _FAMILIARIS, "speciesKey": _LOBO})},
        )
    assert modulo.aplicar(motor) == 1
    inspector = inspect(motor)
    columnas = {columna["name"] for columna in inspector.get_columns("ocurrencias")}
    indices = {indice["name"] for indice in inspector.get_indexes("ocurrencias")}
    assert "species_key" in columnas
    assert "idx_occ_species" in indices
    ajenas = inspector.get_foreign_keys("ocurrencias")
    assert any(clave.get("constrained_columns") == ["species_key"] for clave in ajenas)
    with motor.connect() as conexion:
        assert conexion.execute(text("SELECT species_key FROM ocurrencias")).scalar() == _LOBO
    assert modulo.aplicar(motor) == 0

"""Cada upsert inserta una vez y, a la segunda, solo toca las columnas previstas."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from models import Dataset, Ocurrencia, Organizacion, Taxon


def test_claves_foraneas_activas(sesion):
    sesion.add(Ocurrencia(occurrence_key=1, taxon_key=999_999_999))
    with pytest.raises(IntegrityError):
        sesion.flush()
    sesion.rollback()


def test_taxon_no_duplica_y_solo_actualiza_lo_previsto(repo, sesion, muestra):
    original = muestra["taxon"]["kingdom"]
    cambiado = {**muestra["taxon"], "scientificName": "Canis lupus actualizado", "kingdom": "Otro", "status": "SYNONYM"}
    repo.upsert_taxon(cambiado)
    sesion.expire_all()
    filas = sesion.scalars(select(Taxon)).all()
    assert len(filas) == 1
    assert filas[0].scientific_name == "Canis lupus actualizado"
    assert filas[0].taxonomic_status == "SYNONYM"
    assert filas[0].kingdom == original


def test_organizacion_no_duplica_y_no_pisa_la_latitud(repo, sesion, muestra):
    primera = muestra["organizaciones"][0]
    repo.upsert_organizaciones([{**primera, "title": "iNaturalist revisado", "latitude": 1.5}])
    sesion.expire_all()
    total = sesion.scalar(select(func.count()).select_from(Organizacion))
    org = sesion.get(Organizacion, primera["key"])
    assert total == 2
    assert org is not None
    assert org.title == "iNaturalist revisado"
    assert org.latitude is None


def test_dataset_no_duplica_y_no_pisa_el_tipo(repo, sesion, muestra):
    primero = muestra["datasets"][0]
    repo.upsert_datasets([{**primero, "license": "CC0", "type": "METADATA"}])
    sesion.expire_all()
    total = sesion.scalar(select(func.count()).select_from(Dataset))
    dataset = sesion.get(Dataset, primero["key"])
    assert total == 2
    assert dataset is not None
    assert dataset.license == "CC0"
    assert dataset.dataset_type == "OCCURRENCE"


def test_ocurrencia_no_duplica_y_no_pisa_la_evidencia(repo, sesion, muestra):
    crudo = next(r for r in muestra["ocurrencias"] if r.get("key") and r.get("basisOfRecord"))
    otra_vez = {**crudo, "vitality": "dead", "basisOfRecord": "FOSSIL_SPECIMEN", "decimalLatitude": 1.25}
    repo.upsert_ocurrencias([otra_vez])
    sesion.expire_all()
    total = sesion.scalar(select(func.count()).select_from(Ocurrencia))
    fila = sesion.get(Ocurrencia, crudo["key"])
    assert total == len(muestra["ocurrencias"])
    assert fila is not None
    assert fila.vitality == "dead"
    assert float(fila.decimal_latitude) == pytest.approx(1.25)
    assert fila.basis_of_record == crudo["basisOfRecord"]


def test_clave_de_catalogo_desconocida_se_deja_vacia(repo, sesion, muestra):
    ajenas = [r for r in muestra["ocurrencias"] if r.get("datasetKey") not in {d["key"] for d in muestra["datasets"]}]
    assert ajenas
    sesion.expire_all()
    for crudo in ajenas:
        fila = sesion.get(Ocurrencia, crudo["key"])
        assert fila is not None
        assert fila.dataset_key is None
        assert fila.raw_json["datasetKey"] == crudo["datasetKey"]

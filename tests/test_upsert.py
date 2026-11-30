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
    fila = sesion.get(Taxon, muestra["taxon"]["usageKey"])
    assert fila is not None
    assert fila.scientific_name == "Canis lupus actualizado"
    assert fila.taxonomic_status == "SYNONYM"
    assert fila.kingdom == original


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


def _total(sesion, modelo) -> int:
    return sesion.scalar(select(func.count()).select_from(modelo)) or 0


def test_upsert_taxon_dos_veces_no_duplica_y_actualiza(repo, sesion, muestra):
    antes = _total(sesion, Taxon)
    repo.upsert_taxon(muestra["taxon"])
    assert _total(sesion, Taxon) == antes
    repo.upsert_taxon({**muestra["taxon"], "scientificName": "Canis lupus revisado"})
    sesion.expire_all()
    guardado = sesion.get(Taxon, muestra["taxon"]["usageKey"])
    assert guardado is not None
    assert guardado.scientific_name == "Canis lupus revisado"


def test_upsert_organizaciones_dos_veces_no_duplica_y_actualiza(repo, sesion, muestra):
    antes = _total(sesion, Organizacion)
    repo.upsert_organizaciones(muestra["organizaciones"])
    assert _total(sesion, Organizacion) == antes
    primera = {**muestra["organizaciones"][0], "title": "Institución revisada"}
    repo.upsert_organizaciones([primera])
    sesion.expire_all()
    guardada = sesion.get(Organizacion, primera["key"])
    assert guardada is not None
    assert guardada.title == "Institución revisada"


def test_upsert_datasets_dos_veces_no_duplica_y_actualiza(repo, sesion, muestra):
    antes = _total(sesion, Dataset)
    repo.upsert_datasets(muestra["datasets"])
    assert _total(sesion, Dataset) == antes
    primero = {**muestra["datasets"][0], "license": "CC-BY"}
    repo.upsert_datasets([primero])
    sesion.expire_all()
    guardado = sesion.get(Dataset, primero["key"])
    assert guardado is not None
    assert guardado.license == "CC-BY"


def test_upsert_ocurrencias_dos_veces_no_duplica_y_actualiza(repo, sesion, muestra):
    antes = _total(sesion, Ocurrencia)
    repo.upsert_ocurrencias(muestra["ocurrencias"])
    assert _total(sesion, Ocurrencia) == antes
    crudo = next(r for r in muestra["ocurrencias"] if r.get("key"))
    repo.upsert_ocurrencias(
        [
            {
                **crudo,
                "vitality": "dead",
                "decimalLatitude": 41.5,
                "decimalLongitude": -3.25,
                "gadm": {"level1": {"name": "Comunidad revisada"}, "level2": {"name": crudo.get("gadm", {}) and (crudo.get("gadm") or {}).get("level2", {}).get("name")}},
                "basisOfRecord": "FOSSIL_SPECIMEN",
            }
        ]
    )
    sesion.expire_all()
    fila = sesion.get(Ocurrencia, crudo["key"])
    assert fila is not None
    assert _total(sesion, Ocurrencia) == antes
    assert fila.vitality == "dead"
    assert fila.comunidad_gadm == "Comunidad revisada"
    assert float(fila.decimal_latitude) == pytest.approx(41.5)
    assert float(fila.decimal_longitude) == pytest.approx(-3.25)
    assert fila.raw_json["vitality"] == "dead"
    assert fila.basis_of_record == crudo.get("basisOfRecord")


def test_soltar_claves_foraneas_desconocidas(repo, sesion):
    repo.upsert_ocurrencias(
        [
            {
                "key": 999_000_001,
                "datasetKey": "00000000-0000-0000-0000-000000000099",
                "scientificName": "Canis lupus",
                "countryCode": "ES",
                "year": 2024,
            }
        ]
    )
    sesion.expire_all()
    fila = sesion.get(Ocurrencia, 999_000_001)
    assert fila is not None
    assert fila.dataset_key is None
    assert fila.country_code == "ES"


def test_clave_de_catalogo_desconocida_se_deja_vacia(repo, sesion, muestra):
    ajenas = [r for r in muestra["ocurrencias"] if r.get("datasetKey") not in {d["key"] for d in muestra["datasets"]}]
    assert ajenas
    sesion.expire_all()
    for crudo in ajenas:
        fila = sesion.get(Ocurrencia, crudo["key"])
        assert fila is not None
        assert fila.dataset_key is None
        assert fila.raw_json["datasetKey"] == crudo["datasetKey"]


def test_eliminar_ocurrencia_existente(repo, sesion, muestra):
    clave = next(r["key"] for r in muestra["ocurrencias"] if r.get("key"))

    assert repo.eliminar_ocurrencia(clave) is True
    sesion.flush()

    assert sesion.get(Ocurrencia, clave) is None


def test_eliminar_ocurrencia_inexistente_no_cambia_datos(repo, sesion):
    total_antes = _total(sesion, Ocurrencia)

    assert repo.eliminar_ocurrencia(999_999_999) is False
    sesion.flush()

    assert _total(sesion, Ocurrencia) == total_antes

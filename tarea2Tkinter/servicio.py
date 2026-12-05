"""Lógica de importación no interactiva, extraída de la aplicación de consola.

La ventana llama a estas funciones desde el hilo de trabajo; ninguna
imprime ni pide datos por teclado.
"""
from __future__ import annotations

from typing import Any

from gbif_client import GBIFClient
from repository import OccurrenceRepository

PAGE_SIZE = 20
MAX_IMPORT_RECORDS = 60


def resolver_clave_aceptada(taxon: dict[str, Any], taxon_key: int) -> int | None:
    """Clave del taxón aceptado, si el filtro exacto puede aplicarse."""
    accepted_id = taxon.get("acceptedNameUsageID")
    if accepted_id is None and taxon.get("taxonomicStatus") == "ACCEPTED":
        accepted_id = taxon_key
    try:
        accepted_key = int(accepted_id)
    except (TypeError, ValueError):
        return None
    return accepted_key if accepted_key > 0 else None


def filtrar_registros_exactos(
    records: list[dict[str, Any]], accepted_key: int
) -> tuple[list[dict[str, Any]], int]:
    """Deja solo los registros cuyo taxón aceptado es la clave elegida."""
    exactos: list[dict[str, Any]] = []
    sin_clave = 0
    for record in records:
        record_key = record.get("acceptedTaxonKey")
        if record_key is None and record.get("taxonomicStatus") == "ACCEPTED":
            record_key = record.get("taxonKey")
        try:
            record_key = int(record_key) if not isinstance(record_key, bool) else 0
        except (TypeError, ValueError):
            record_key = 0
        if record_key <= 0:
            sin_clave += 1
        elif record_key == accepted_key:
            exactos.append(record)
    return exactos, sin_clave


def descargar_ocurrencias(
    client: GBIFClient,
    taxon_key: int,
    *,
    country_code: str,
    year: int | None,
    page_size: int = PAGE_SIZE,
    max_records: int = MAX_IMPORT_RECORDS,
) -> tuple[int, list[dict[str, Any]]]:
    """Recorre páginas hasta el total disponible o el máximo de importación."""
    if not 1 <= page_size <= 300:
        raise ValueError("El tamaño de página debe estar entre 1 y 300.")
    if max_records < 1:
        raise ValueError("El máximo de importación debe ser positivo.")
    first_page = client.search_occurrences(
        taxon_key,
        country_code=country_code,
        year=year,
        limit=min(page_size, max_records),
        offset=0,
    )
    total = first_page["count"]
    target = min(total, max_records)
    first_results = first_page["results"]
    records = [record for record in first_results if isinstance(record, dict)][:target]
    offset = len(first_results)
    while len(records) < target and offset < total:
        page = client.search_occurrences(
            taxon_key,
            country_code=country_code,
            year=year,
            limit=min(page_size, target - len(records)),
            offset=offset,
        )
        page_results = page["results"]
        if not page_results:
            break
        offset += len(page_results)
        records.extend(record for record in page_results if isinstance(record, dict))
        records = records[:target]
    return total, records


def importar_registros(
    session_factory: Any,
    records: list[dict[str, Any]],
    *,
    fallback_taxon_key: int,
    fallback_scientific_name: str,
) -> tuple[list[int], list[int]]:
    """Guarda los registros indicados. Devuelve (guardadas, duplicadas)."""
    saved: list[int] = []
    duplicates: list[int] = []
    with session_factory.begin() as session:
        repository = OccurrenceRepository(session)
        for record in records:
            try:
                occurrence_key = int(record["key"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(
                    "Uno de los resultados de GBIF no tiene una key válida."
                ) from exc
            if repository.get(occurrence_key) is not None:
                duplicates.append(occurrence_key)
                continue
            occurrence = repository.create_from_gbif(
                record,
                fallback_taxon_key=fallback_taxon_key,
                fallback_scientific_name=fallback_scientific_name,
            )
            saved.append(occurrence.occurrence_key)
    return saved, duplicates


def texto_registro(record: dict[str, Any]) -> str:
    """Una línea por registro para la vista previa de la ventana."""
    coords = f"{record.get('decimalLatitude')}, {record.get('decimalLongitude')}"
    return (
        f"key={record.get('key')} | {record.get('scientificName', 'Sin nombre')}"
        f" | {record.get('countryCode', 'sin país')} | {record.get('eventDate', 'sin fecha')}"
        f" | {coords}"
    )

from __future__ import annotations

from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from database import build_engine, initialize_database
from gbif_client import GBIFAPIError, GBIFClient
from repository import OccurrenceRepository

PAGE_SIZE = 20
MAX_IMPORT_RECORDS = 60


def _choose_number(prompt: str, count: int, *, zero_action: str = "cancelar") -> int | None:
    raw = input(prompt).strip()
    if raw == "0":
        return None
    try:
        choice = int(raw)
    except ValueError as exc:
        raise ValueError(f"Escribe un número de la lista o 0 para {zero_action}.") from exc
    if not 1 <= choice <= count:
        raise ValueError(f"Elige un número entre 1 y {count}, o 0 para {zero_action}.")
    return choice - 1


def _choose_multiple_numbers(prompt: str, count: int) -> list[int]:
    raw = input(prompt).strip().casefold()
    if raw == "0":
        return []
    if raw == "todos":
        return list(range(count))

    try:
        selected = [int(value.strip()) for value in raw.split(",")]
    except ValueError as exc:
        raise ValueError("Escribe números separados por comas, 'todos' o 0 para cancelar.") from exc
    if not selected or any(not 1 <= value <= count for value in selected):
        raise ValueError(f"Elige números entre 1 y {count}, 'todos' o 0 para cancelar.")
    return list(dict.fromkeys(value - 1 for value in selected))


def fetch_limited_occurrences(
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


def _choose_taxon(client: GBIFClient, session_factory: sessionmaker) -> dict[str, Any] | None:
    with session_factory() as session:
        names = OccurrenceRepository(session).list_scientific_names()

    scientific_name = None
    if names:
        print("\nNombres científicos guardados en la base local:")
        for index, name in enumerate(names, start=1):
            print(f"{index}. {name}")
        print("0. Escribir otro nombre científico")
        selected = _choose_number(
            "Elige un nombre o 0 para escribir otro: ", len(names),
            zero_action="escribir otro nombre",
        )
        if selected is not None:
            scientific_name = names[selected]
    else:
        print("Todavía no hay nombres científicos en la base local.")
    if scientific_name is None:
        scientific_name = input("Nombre científico (ejemplo: Cervus elaphus): ").strip()
    candidates = client.search_taxa(scientific_name)
    if not candidates:
        print("GBIF no devolvió coincidencias exactas.")
        return None

    print("\nTaxones encontrados en el catálogo de GBIF:")
    for index, candidate in enumerate(candidates, start=1):
        print(
            f"{index}. {candidate.get('scientificName', 'Sin nombre')} "
            f"| {candidate.get('taxonRank', 'rango desconocido')} "
            f"| {candidate.get('taxonomicStatus', 'estado desconocido')} "
            f"| taxonID={candidate['taxonID']}"
        )
    selected_index = _choose_number("Elige el taxón (0 para cancelar): ", len(candidates))
    return candidates[selected_index] if selected_index is not None else None


def _print_occurrence(index: int, record: dict[str, Any]) -> None:
    coords = f"{record.get('decimalLatitude')}, {record.get('decimalLongitude')}"
    accepted_name = record.get("acceptedScientificName")
    accepted_info = (
        f" | nombre aceptado={accepted_name}"
        if accepted_name and accepted_name != record.get("scientificName")
        else ""
    )
    print(
        f"{index}. key={record.get('key')} | {record.get('scientificName', 'Sin nombre')}"
        f"{accepted_info}"
        f" | {record.get('countryCode', 'sin país')} | {record.get('eventDate', 'sin fecha')} "
        f"| coordenadas={coords}"
    )


def import_occurrences(client: GBIFClient, session_factory: sessionmaker) -> None:
    taxon = _choose_taxon(client, session_factory)
    if taxon is None:
        print("Importación cancelada.")
        return

    try:
        taxon_key = int(taxon["taxonID"])
    except (TypeError, ValueError) as exc:
        raise ValueError("GBIF devolvió un taxonID inválido.") from exc

    print("\nAlcance taxonómico:")
    print("1. Resultados de GBIF, incluidos taxones relacionados y subespecies")
    print("2. Solo el taxón aceptado exacto (excluye subespecies)")
    scope = _choose_number("Elige el alcance (0 para cancelar): ", 2)
    if scope is None:
        print("Importación cancelada.")
        return

    accepted_key = None
    if scope == 1:
        accepted_id = taxon.get("acceptedNameUsageID")
        if accepted_id is None and taxon.get("taxonomicStatus") == "ACCEPTED":
            accepted_id = taxon_key
        try:
            accepted_key = int(accepted_id)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "GBIF no proporcionó una clave de taxón aceptado válida para el filtro exacto."
            ) from exc
        if accepted_key <= 0:
            raise ValueError("La clave del taxón aceptado debe ser positiva.")

    country = input("Código de país [ES]: ").strip().upper() or "ES"
    year_text = input("Año (Enter para cualquier año): ").strip()
    try:
        year = int(year_text) if year_text else None
    except ValueError as exc:
        raise ValueError("El año debe ser un número de cuatro cifras.") from exc

    total, records = fetch_limited_occurrences(
        client,
        accepted_key if accepted_key is not None else taxon_key,
        country_code=country,
        year=year,
    )
    print(
        f"\nGBIF informa de {total:,} resultados; "
        f"se han recuperado {len(records):,} (máximo de esta importación: {MAX_IMPORT_RECORDS})."
    )
    if accepted_key is not None:
        exact_records = []
        missing_key = 0
        for record in records:
            record_key = record.get("acceptedTaxonKey")
            if record_key is None and record.get("taxonomicStatus") == "ACCEPTED":
                record_key = record.get("taxonKey")
            try:
                record_key = int(record_key) if not isinstance(record_key, bool) else 0
            except (TypeError, ValueError):
                record_key = 0
            if record_key <= 0:
                missing_key += 1
            elif record_key == accepted_key:
                exact_records.append(record)
        print(
            f"Filtro exacto: {len(exact_records):,} de {len(records):,} registros recuperados; "
            f"{missing_key:,} sin clave de taxón aceptado comprobable."
        )
        print("El filtro solo se aplica a los registros recuperados, no al total de GBIF.")
        records = exact_records
    if not records:
        print("No hay ocurrencias para esos filtros.")
        return

    for index, record in enumerate(records, start=1):
        _print_occurrence(index, record)
    selected_indexes = _choose_multiple_numbers(
        "Elige números separados por comas, 'todos' o 0 para cancelar: ",
        len(records),
    )
    if not selected_indexes:
        print("Importación cancelada.")
        return

    saved_keys: list[int] = []
    duplicate_keys: list[int] = []
    with session_factory.begin() as session:
        repository = OccurrenceRepository(session)
        for selected_index in selected_indexes:
            record = records[selected_index]
            try:
                occurrence_key = int(record["key"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("Uno de los resultados de GBIF no tiene una key válida.") from exc
            if repository.get(occurrence_key) is not None:
                duplicate_keys.append(occurrence_key)
                continue
            occurrence = repository.create_from_gbif(
                record,
                fallback_taxon_key=taxon_key,
                fallback_scientific_name=str(taxon.get("scientificName") or ""),
            )
            saved_keys.append(occurrence.occurrence_key)

    print(f"Guardadas {len(saved_keys)} ocurrencias: {saved_keys or 'ninguna'}.")
    if duplicate_keys:
        print(f"Ya estaban guardadas y se omitieron: {duplicate_keys}.")


def list_occurrences(session_factory: sessionmaker) -> None:
    scientific_name = input("Filtrar por nombre científico (Enter para omitir): ").strip() or None
    country = input("Filtrar por país ISO (Enter para omitir): ").strip().upper() or None
    year_text = input("Filtrar por año (Enter para omitir): ").strip()
    try:
        year = int(year_text) if year_text else None
    except ValueError as exc:
        raise ValueError("El año debe ser un número de cuatro cifras.") from exc

    with session_factory() as session:
        occurrences = OccurrenceRepository(session).list(
            scientific_name=scientific_name,
            country_code=country,
            year=year,
        )
    if not occurrences:
        print("Todavía no hay ocurrencias guardadas.")
        return
    print(f"\nOcurrencias locales ({len(occurrences)}):")
    for index, occurrence in enumerate(occurrences, start=1):
        _print_occurrence(
            index,
            {
                "key": occurrence.occurrence_key,
                "scientificName": occurrence.scientific_name,
                "countryCode": occurrence.country_code or "—",
                "eventDate": occurrence.event_date or "—",
                "decimalLatitude": occurrence.decimal_latitude,
                "decimalLongitude": occurrence.decimal_longitude,
            },
        )
        print(
            f"   Revisión: {occurrence.review_status} | "
            f"Nota local: {occurrence.notes or '—'}"
        )


def show_occurrence(session_factory: sessionmaker) -> None:
    key = int(input("Clave GBIF de la ocurrencia: ").strip())
    with session_factory() as session:
        occurrence = OccurrenceRepository(session).get(key)
    if occurrence is None:
        print(f"No existe la ocurrencia {key} en la base local.")
        return

    print(f"\nOcurrencia: {occurrence.occurrence_key}")
    print(f"Nombre científico: {occurrence.scientific_name}")
    print(f"Taxon key: {occurrence.taxon_key}")
    print(f"País: {occurrence.country_code or '—'}")
    print(f"Fecha: {occurrence.event_date or '—'}")
    print(f"Año: {occurrence.year or '—'}")
    print(f"Coordenadas: {occurrence.decimal_latitude}, {occurrence.decimal_longitude}")
    print(f"Dataset: {occurrence.dataset_key or '—'}")
    print(f"URL GBIF: {occurrence.gbif_url}")
    print(f"Estado de revisión: {occurrence.review_status}")
    print(f"Nota local: {occurrence.notes or '—'}")


def edit_notes(session_factory: sessionmaker) -> None:
    key = int(input("Clave GBIF de la ocurrencia: ").strip())
    notes = input("Nueva nota local (deja vacío para borrarla): ")
    with session_factory.begin() as session:
        occurrence = OccurrenceRepository(session).update_notes(key, notes)
    print(f"Nota actualizada para la ocurrencia {occurrence.occurrence_key}.")


def update_review_status(session_factory: sessionmaker) -> None:
    key = int(input("Clave GBIF de la ocurrencia: ").strip())
    print("Estados: 1. pending  2. reviewed  3. discarded")
    choice = input("Nuevo estado: ").strip()
    statuses = {"1": "pending", "2": "reviewed", "3": "discarded"}
    status = statuses.get(choice)
    if status is None:
        raise ValueError("Elige 1, 2 o 3.")
    with session_factory.begin() as session:
        occurrence = OccurrenceRepository(session).update_review_status(key, status)
    print(f"Estado actualizado a {occurrence.review_status}.")


def delete_occurrence(session_factory: sessionmaker) -> None:
    key = int(input("Clave GBIF de la ocurrencia: ").strip())
    confirmation = input(
        f"¿Borrar la copia local de {key}? No se borra nada en GBIF (s/N): "
    ).strip().casefold()
    if confirmation != "s":
        print("Borrado cancelado.")
        return
    with session_factory.begin() as session:
        OccurrenceRepository(session).delete(key)
    print(f"Borrada la copia local de la ocurrencia {key}.")


def main() -> None:
    engine = build_engine()
    initialize_database(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    client = GBIFClient()

    actions = {
        "1": ("Consultar GBIF e importar varias ocurrencias", lambda: import_occurrences(client, session_factory)),
        "2": ("Buscar/listar ocurrencias locales", lambda: list_occurrences(session_factory)),
        "3": ("Leer el detalle de una ocurrencia", lambda: show_occurrence(session_factory)),
        "4": ("Actualizar la nota local", lambda: edit_notes(session_factory)),
        "5": ("Cambiar el estado de revisión", lambda: update_review_status(session_factory)),
        "6": ("Borrar una ocurrencia local", lambda: delete_occurrence(session_factory)),
    }

    try:
        while True:
            print("\n=== Tarea 2: biodiversidad y GBIF ===")
            for key, (label, _) in actions.items():
                print(f"{key}. {label}")
            print("0. Salir")
            choice = input("Opción: ").strip()
            if choice == "0":
                break
            action = actions.get(choice)
            if action is None:
                print("Opción no válida.")
                continue
            try:
                action[1]()
            except GBIFAPIError as exc:
                print(f"Error de GBIF: {exc}")
            except (ValueError, LookupError) as exc:
                print(f"No se pudo completar la operación: {exc}")
            except SQLAlchemyError as exc:
                print(f"Error de base de datos: {exc}")
    finally:
        client.close()
        engine.dispose()


if __name__ == "__main__":
    main()

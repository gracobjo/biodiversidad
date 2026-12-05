from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Occurrence

REVIEW_STATUSES = ("pending", "reviewed", "discarded")


class OccurrenceRepository:
    """Operaciones CRUD de ocurrencias guardadas localmente."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_from_gbif(
        self,
        record: dict[str, Any],
        *,
        fallback_taxon_key: int,
        fallback_scientific_name: str,
    ) -> Occurrence:
        raw_key = record.get("key")
        try:
            occurrence_key = int(raw_key)
        except (TypeError, ValueError) as exc:
            raise ValueError("El registro de GBIF no contiene una key numérica válida.") from exc
        if occurrence_key <= 0:
            raise ValueError("La clave de ocurrencia debe ser positiva.")
        if self.session.get(Occurrence, occurrence_key) is not None:
            raise ValueError(f"La ocurrencia {occurrence_key} ya existe en la base local.")

        raw_taxon_key = record.get("taxonKey") or record.get("acceptedTaxonKey")
        try:
            taxon_key = int(raw_taxon_key) if raw_taxon_key is not None else fallback_taxon_key
            year = int(record["year"]) if record.get("year") not in (None, "") else None
            latitude = (
                float(record["decimalLatitude"])
                if record.get("decimalLatitude") not in (None, "")
                else None
            )
            longitude = (
                float(record["decimalLongitude"])
                if record.get("decimalLongitude") not in (None, "")
                else None
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("GBIF devolvió un valor numérico inválido en el registro.") from exc

        scientific_name = (
            record.get("scientificName") or record.get("acceptedScientificName")
            or fallback_scientific_name
        )
        if not isinstance(scientific_name, str) or not scientific_name.strip():
            raise ValueError("El registro no contiene un nombre científico.")

        occurrence = Occurrence(
            occurrence_key=occurrence_key,
            taxon_key=taxon_key,
            scientific_name=scientific_name.strip(),
            country_code=record.get("countryCode"),
            event_date=record.get("eventDate"),
            year=year,
            decimal_latitude=latitude,
            decimal_longitude=longitude,
            dataset_key=record.get("datasetKey"),
            gbif_url=f"https://www.gbif.org/occurrence/{occurrence_key}",
            notes="",
            raw_json=record,
        )
        self.session.add(occurrence)
        self.session.flush()
        return occurrence

    def get(self, occurrence_key: int) -> Occurrence | None:
        return self.session.get(Occurrence, occurrence_key)

    def list_scientific_names(self) -> list[str]:
        statement = (
            select(Occurrence.scientific_name)
            .distinct()
            .order_by(func.lower(Occurrence.scientific_name), Occurrence.scientific_name)
        )
        return list(self.session.scalars(statement))

    def list(
        self,
        limit: int = 50,
        *,
        scientific_name: str | None = None,
        country_code: str | None = None,
        year: int | None = None,
    ) -> list[Occurrence]:
        if not 1 <= limit <= 500:
            raise ValueError("El límite local debe estar entre 1 y 500.")
        statement = select(Occurrence)
        if scientific_name and scientific_name.strip():
            statement = statement.where(
                Occurrence.scientific_name.ilike(f"%{scientific_name.strip()}%")
            )
        if country_code and country_code.strip():
            country = country_code.strip().upper()
            if len(country) != 2 or not country.isascii() or not country.isalpha():
                raise ValueError("El país debe ser un código ISO de dos letras, por ejemplo ES.")
            statement = statement.where(Occurrence.country_code == country)
        if year is not None:
            if not 1000 <= year <= 9999:
                raise ValueError("El año debe tener cuatro cifras.")
            statement = statement.where(Occurrence.year == year)
        statement = statement.order_by(
            Occurrence.created_at.desc(),
            Occurrence.occurrence_key.desc(),
        ).limit(limit)
        return list(self.session.scalars(statement))

    def update_notes(self, occurrence_key: int, notes: str) -> Occurrence:
        occurrence = self.get(occurrence_key)
        if occurrence is None:
            raise LookupError(f"No existe la ocurrencia {occurrence_key} en la base local.")
        occurrence.notes = notes
        self.session.flush()
        return occurrence

    def update_review_status(self, occurrence_key: int, status: str) -> Occurrence:
        if status not in REVIEW_STATUSES:
            allowed = ", ".join(REVIEW_STATUSES)
            raise ValueError(f"Estado de revisión inválido. Valores permitidos: {allowed}.")
        occurrence = self.get(occurrence_key)
        if occurrence is None:
            raise LookupError(f"No existe la ocurrencia {occurrence_key} en la base local.")
        occurrence.review_status = status
        self.session.flush()
        return occurrence

    def delete(self, occurrence_key: int) -> None:
        occurrence = self.get(occurrence_key)
        if occurrence is None:
            raise LookupError(f"No existe la ocurrencia {occurrence_key} en la base local.")
        self.session.delete(occurrence)
        self.session.flush()

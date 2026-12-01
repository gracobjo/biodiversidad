from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

import requests
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import (
    _choose_multiple_numbers,
    fetch_limited_occurrences,
    import_occurrences,
)
from database import initialize_database
from gbif_client import GBIFAPIError, GBIFClient
from models import Base
from repository import OccurrenceRepository


class OccurrenceRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)

    def tearDown(self) -> None:
        self.engine.dispose()

    def sample_record(self, **updates) -> dict:
        record = {
            "key": 123456789,
            "taxonKey": 2440958,
            "scientificName": "Cervus elaphus",
            "countryCode": "ES",
            "eventDate": "2024-05-10",
            "year": 2024,
            "decimalLatitude": 40.4,
            "decimalLongitude": -3.7,
            "datasetKey": "11111111-2222-3333-4444-555555555555",
        }
        record.update(updates)
        return record

    def test_create_read_update_delete(self) -> None:
        with self.session_factory.begin() as session:
            created = OccurrenceRepository(session).create_from_gbif(
                self.sample_record(),
                fallback_taxon_key=2440958,
                fallback_scientific_name="Cervus elaphus",
            )
            self.assertEqual(created.occurrence_key, 123456789)

        with self.session_factory() as session:
            repository = OccurrenceRepository(session)
            found = repository.get(123456789)
            self.assertIsNotNone(found)
            self.assertEqual(found.scientific_name, "Cervus elaphus")
            self.assertEqual(found.review_status, "pending")
            self.assertEqual(len(repository.list()), 1)

        with self.session_factory.begin() as session:
            updated = OccurrenceRepository(session).update_notes(
                123456789,
                "Revisar localización",
            )
            self.assertEqual(updated.notes, "Revisar localización")

        with self.session_factory.begin() as session:
            updated = OccurrenceRepository(session).update_review_status(
                123456789,
                "reviewed",
            )
            self.assertEqual(updated.review_status, "reviewed")

        with self.session_factory.begin() as session:
            OccurrenceRepository(session).delete(123456789)

        with self.session_factory() as session:
            self.assertIsNone(OccurrenceRepository(session).get(123456789))

    def test_list_filters_by_scientific_name_country_and_year(self) -> None:
        records = [
            self.sample_record(),
            self.sample_record(
                key=123456790,
                taxonKey=5219173,
                scientificName="Canis lupus",
                year=2023,
            ),
            self.sample_record(
                key=123456791,
                countryCode="PT",
            ),
        ]
        with self.session_factory.begin() as session:
            repository = OccurrenceRepository(session)
            for record in records:
                repository.create_from_gbif(
                    record,
                    fallback_taxon_key=2440958,
                    fallback_scientific_name="Cervus elaphus",
                )

        with self.session_factory() as session:
            filtered = OccurrenceRepository(session).list(
                scientific_name="cervus",
                country_code="es",
                year=2024,
            )
        self.assertEqual([row.occurrence_key for row in filtered], [123456789])

    def test_invalid_review_status_is_rejected(self) -> None:
        with self.session_factory.begin() as session:
            repository = OccurrenceRepository(session)
            repository.create_from_gbif(
                self.sample_record(),
                fallback_taxon_key=2440958,
                fallback_scientific_name="Cervus elaphus",
            )
            with self.assertRaisesRegex(ValueError, "pending, reviewed, discarded"):
                repository.update_review_status(123456789, "unknown")

    def test_invalid_gbif_record_does_not_create_a_row(self) -> None:
        with self.session_factory.begin() as session:
            repository = OccurrenceRepository(session)
            with self.assertRaisesRegex(ValueError, "valor numérico inválido"):
                repository.create_from_gbif(
                    self.sample_record(decimalLatitude="north"),
                    fallback_taxon_key=2440958,
                    fallback_scientific_name="Cervus elaphus",
                )
            self.assertEqual(repository.list(), [])

    def test_api_failure_during_import_does_not_create_a_row(self) -> None:
        class FailingGBIFClient:
            def search_taxa(self, scientific_name):
                if not scientific_name:
                    raise AssertionError("El nombre científico debería haberse solicitado.")
                return [{"taxonID": "2440958", "scientificName": "Cervus elaphus"}]

            def search_occurrences(self, taxon_key, **params):
                if taxon_key != 2440958 or params.get("country_code") != "ES":
                    raise AssertionError("La petición debería incluir el taxón y el país elegidos.")
                raise GBIFAPIError("Servicio temporalmente no disponible")

        with patch("builtins.input", side_effect=["Cervus elaphus", "1", "ES", "2024"]):
            with self.assertRaises(GBIFAPIError):
                import_occurrences(FailingGBIFClient(), self.session_factory)

        with self.session_factory() as session:
            self.assertEqual(OccurrenceRepository(session).list(), [])

    def test_import_flow_saves_multiple_selected_occurrences(self) -> None:
        class FakeGBIFClient:
            def search_taxa(self, scientific_name):
                if scientific_name != "Cervus elaphus":
                    raise AssertionError("Se esperaba buscar Cervus elaphus.")
                return [{"taxonID": "2440958", "scientificName": "Cervus elaphus"}]

            def search_occurrences(self, taxon_key, **params):
                if taxon_key != 2440958 or params.get("country_code") != "ES":
                    raise AssertionError("La consulta debe usar el taxón y país seleccionados.")
                return {
                    "count": 3,
                    "results": [
                        {
                            "key": key,
                            "taxonKey": taxon_key,
                            "scientificName": "Cervus elaphus",
                            "countryCode": params["country_code"],
                        }
                        for key in (2001, 2002, 2003)
                    ],
                }

        with patch(
            "builtins.input",
            side_effect=["Cervus elaphus", "1", "ES", "", "1, 2, 3"],
        ):
            import_occurrences(FakeGBIFClient(), self.session_factory)

        with self.session_factory() as session:
            rows = OccurrenceRepository(session).list()
        self.assertEqual({row.occurrence_key for row in rows}, {2001, 2002, 2003})

    def test_create_rejects_duplicate_occurrence_key(self) -> None:
        with self.session_factory.begin() as session:
            repository = OccurrenceRepository(session)
            repository.create_from_gbif(
                self.sample_record(),
                fallback_taxon_key=2440958,
                fallback_scientific_name="Cervus elaphus",
            )

        with self.session_factory.begin() as session:
            with self.assertRaisesRegex(ValueError, "ya existe"):
                OccurrenceRepository(session).create_from_gbif(
                    self.sample_record(),
                    fallback_taxon_key=2440958,
                    fallback_scientific_name="Cervus elaphus",
                )

    def test_update_and_delete_report_missing_record(self) -> None:
        with self.session_factory.begin() as session:
            repository = OccurrenceRepository(session)
            with self.assertRaises(LookupError):
                repository.update_notes(999, "nota")
            with self.assertRaises(LookupError):
                repository.delete(999)


class GBIFClientTests(unittest.TestCase):
    def test_taxon_search_uses_exact_scientific_name(self) -> None:
        http = Mock()
        response = Mock()
        response.json.return_value = {"results": [{"taxonID": "2440958"}]}
        http.get.return_value = response
        client = GBIFClient(http=http)

        results = client.search_taxa("Cervus elaphus")

        self.assertEqual(results, [{"taxonID": "2440958"}])
        params = http.get.call_args.kwargs["params"]
        self.assertEqual(params["searchType"], "EXACT")
        self.assertEqual(params["searchContent"], "SCIENTIFIC")
        self.assertEqual(params["q"], "Cervus elaphus")
        client.close()

    def test_occurrence_search_applies_country_year_and_coordinate_filters(self) -> None:
        http = Mock()
        response = Mock()
        response.json.return_value = {"count": 1, "results": [{"key": 123}]}
        http.get.return_value = response
        client = GBIFClient(http=http)

        page = client.search_occurrences(2440958, country_code="es", year=2024)

        self.assertEqual(page["count"], 1)
        params = http.get.call_args.kwargs["params"]
        self.assertEqual(params["taxonKey"], 2440958)
        self.assertEqual(params["country"], "ES")
        self.assertEqual(params["year"], 2024)
        self.assertEqual(params["hasCoordinate"], "true")
        self.assertEqual(params["offset"], 0)
        client.close()

    def test_occurrence_search_sends_requested_offset(self) -> None:
        http = Mock()
        response = Mock()
        response.json.return_value = {"count": 51, "results": [{"key": 101}]}
        http.get.return_value = response
        client = GBIFClient(http=http)

        client.search_occurrences(2440958, offset=20)

        self.assertEqual(http.get.call_args.kwargs["params"]["offset"], 20)
        client.close()

    def test_http_errors_are_reported_as_gbif_errors(self) -> None:
        http = Mock()
        response = Mock()
        response.raise_for_status.side_effect = requests.HTTPError("503 Service Unavailable")
        http.get.return_value = response
        client = GBIFClient(http=http)

        with self.assertRaisesRegex(GBIFAPIError, "Falló la petición a GBIF"):
            client.search_taxa("Cervus elaphus")
        client.close()

    def test_unexpected_json_shape_is_reported(self) -> None:
        http = Mock()
        response = Mock()
        response.json.return_value = ["not", "an", "object"]
        http.get.return_value = response
        client = GBIFClient(http=http)

        with self.assertRaisesRegex(GBIFAPIError, "formato inesperado"):
            client.search_taxa("Cervus elaphus")
        client.close()

    def test_occurrence_response_requires_a_valid_count(self) -> None:
        http = Mock()
        response = Mock()
        response.json.return_value = {"results": []}
        http.get.return_value = response
        client = GBIFClient(http=http)

        with self.assertRaisesRegex(GBIFAPIError, "count válido"):
            client.search_occurrences(2440958)
        client.close()


class PaginationTests(unittest.TestCase):
    def test_fetch_respects_page_size_and_total_import_cap(self) -> None:
        class FakeGBIFClient:
            def __init__(self) -> None:
                self.calls = []

            def search_occurrences(self, taxon_key, **params):
                self.calls.append({
                    "taxon_key": taxon_key,
                    "country_code": params["country_code"],
                    "year": params["year"],
                    "limit": params["limit"],
                    "offset": params["offset"],
                })
                limit = params["limit"]
                offset = params["offset"]
                results = [
                    {"key": offset + index + 1}
                    for index in range(min(limit, 100 - offset))
                ]
                return {"count": 100, "results": results}

        client = FakeGBIFClient()
        total, records = fetch_limited_occurrences(
            client,
            2440958,
            country_code="ES",
            year=2024,
            page_size=20,
            max_records=45,
        )

        self.assertEqual(total, 100)
        self.assertEqual(len(records), 45)
        self.assertEqual(
            client.calls,
            [
                {"taxon_key": 2440958, "country_code": "ES", "year": 2024, "limit": 20, "offset": 0},
                {"taxon_key": 2440958, "country_code": "ES", "year": 2024, "limit": 20, "offset": 20},
                {"taxon_key": 2440958, "country_code": "ES", "year": 2024, "limit": 5, "offset": 40},
            ],
        )


class CLISelectionTests(unittest.TestCase):
    def test_multiple_selection_accepts_indexes_all_and_cancel(self) -> None:
        with patch("builtins.input", return_value="1, 3, 1"):
            self.assertEqual(_choose_multiple_numbers("elige: ", 3), [0, 2])
        with patch("builtins.input", return_value="todos"):
            self.assertEqual(_choose_multiple_numbers("elige: ", 3), [0, 1, 2])
        with patch("builtins.input", return_value="0"):
            self.assertEqual(_choose_multiple_numbers("elige: ", 3), [])


class DatabaseMigrationTests(unittest.TestCase):
    def test_existing_database_gets_review_status_without_losing_rows(self) -> None:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        try:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "CREATE TABLE occurrences ("
                        "occurrence_key BIGINT PRIMARY KEY, "
                        "taxon_key INTEGER, "
                        "scientific_name VARCHAR(255) NOT NULL, "
                        "country_code VARCHAR(2), "
                        "event_date VARCHAR(50), "
                        "year INTEGER, "
                        "decimal_latitude FLOAT, "
                        "decimal_longitude FLOAT, "
                        "dataset_key VARCHAR(36), "
                        "gbif_url VARCHAR(255) NOT NULL, "
                        "notes TEXT NOT NULL DEFAULT '', "
                        "raw_json JSON NOT NULL, "
                        "created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                    )
                )
                connection.execute(
                    text(
                        "INSERT INTO occurrences "
                        "(occurrence_key, scientific_name, gbif_url, raw_json) "
                        "VALUES (123, 'Cervus elaphus', 'https://www.gbif.org/occurrence/123', '{}')"
                    )
                )

            initialize_database(engine)

            columns = {column["name"] for column in inspect(engine).get_columns("occurrences")}
            with engine.connect() as connection:
                status = connection.execute(
                    text("SELECT review_status FROM occurrences WHERE occurrence_key = 123")
                ).scalar_one()
            self.assertIn("review_status", columns)
            self.assertEqual(status, "pending")
        finally:
            engine.dispose()

if __name__ == "__main__":
    unittest.main()

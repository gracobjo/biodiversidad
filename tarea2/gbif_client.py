from __future__ import annotations

from typing import Any

import os

import requests

try:
    # Usa el almacén de certificados del sistema (útil tras proxies corporativos).
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass


GBIF_API = "https://api.gbif.org/v1"
GBIF_TAXON_API = "https://api.gbif.org/v2/taxon"
GBIF_BACKBONE_DATASET_KEY = "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"


class GBIFAPIError(RuntimeError):
    """Error legible al consultar la API de GBIF."""


class GBIFClient:
    def __init__(self, http: requests.Session | None = None, timeout: float = 30) -> None:
        self.http = http or requests.Session()
        self.http.headers.update(
            {"User-Agent": "Tarea2-Biodiversidad/1.0", "Accept": "application/json"}
        )
        ca_bundle = os.environ.get("GBIF_CA_BUNDLE")
        if ca_bundle:
            self.http.verify = ca_bundle
        self.timeout = timeout

    def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self.http.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:
            raise GBIFAPIError(f"Falló la petición a GBIF: {exc}") from exc

        if not isinstance(payload, dict):
            raise GBIFAPIError("GBIF devolvió una respuesta JSON con formato inesperado.")
        return payload

    def search_taxa(self, scientific_name: str) -> list[dict[str, Any]]:
        """Busca coincidencias exactas de un nombre científico en el Backbone."""
        name = scientific_name.strip()
        if not name:
            raise ValueError("Escribe un nombre científico.")

        payload = self._get_json(
            f"{GBIF_TAXON_API}/search/{GBIF_BACKBONE_DATASET_KEY}",
            {
                "q": name,
                "searchType": "EXACT",
                "searchContent": "SCIENTIFIC",
                "limit": 10,
            },
        )
        results = payload.get("results")
        if not isinstance(results, list):
            raise GBIFAPIError("La respuesta de búsqueda taxonómica no contiene results.")
        return [
            item
            for item in results
            if isinstance(item, dict) and item.get("taxonID") is not None
        ]

    def search_occurrences(
        self,
        taxon_key: int,
        *,
        country_code: str = "ES",
        year: int | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Devuelve una página de ocurrencias con coordenadas (máximo GBIF: 300)."""
        if taxon_key <= 0:
            raise ValueError("La clave taxonómica debe ser un entero positivo.")
        if not 1 <= limit <= 300:
            raise ValueError("El límite debe estar entre 1 y 300.")
        if offset < 0:
            raise ValueError("El offset no puede ser negativo.")

        country = country_code.strip().upper()
        if len(country) != 2 or not country.isascii() or not country.isalpha():
            raise ValueError("El país debe ser un código ISO de dos letras, por ejemplo ES.")

        params: dict[str, Any] = {
            "taxonKey": taxon_key,
            "country": country,
            "hasCoordinate": "true",
            "limit": limit,
            "offset": offset,
        }
        if year is not None:
            if not 1000 <= year <= 9999:
                raise ValueError("El año debe tener cuatro cifras.")
            params["year"] = year

        payload = self._get_json(f"{GBIF_API}/occurrence/search", params)
        if not isinstance(payload.get("results"), list):
            raise GBIFAPIError("La respuesta de ocurrencias no contiene results.")
        count = payload.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise GBIFAPIError("La respuesta de ocurrencias no contiene un count válido.")
        return payload

    def close(self) -> None:
        self.http.close()

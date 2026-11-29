"""Llamadas a la API de GBIF, con una sesión que reintenta los fallos transitorios.

La categoría IUCN que devuelve GBIF es la global. No es la del Catálogo Español
de Especies Amenazadas.
"""

from __future__ import annotations

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

GBIF_API = "https://api.gbif.org/v1"
IDIOMAS_VERNACULOS = frozenset({"spa", "cat", "glg", "eus", "por"})
CATEGORIAS_UICN = frozenset({"EX", "EW", "CR", "EN", "VU", "NT", "LC", "DD", "NE"})
_CODIGO_DE_CATEGORIA = {
    "EXTINCT": "EX",
    "EXTINCT_IN_THE_WILD": "EW",
    "CRITICALLY_ENDANGERED": "CR",
    "ENDANGERED": "EN",
    "VULNERABLE": "VU",
    "NEAR_THREATENED": "NT",
    "LEAST_CONCERN": "LC",
    "DATA_DEFICIENT": "DD",
    "NOT_EVALUATED": "NE",
}


def crear_sesion(reintentos: int = 5, espera: float = 0.8) -> requests.Session:
    """Sesión GET con reintentos ante 429 y errores 5xx."""
    sesion = requests.Session()
    sesion.headers.update({"User-Agent": "BiodiversidadGBIF/1.0", "Accept": "application/json"})
    reintento = Retry(
        total=reintentos,
        backoff_factor=espera,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    sesion.mount("https://", HTTPAdapter(max_retries=reintento))
    return sesion


def codigo_iucn(payload: dict | list | None) -> str:
    """Lee `code` o, si falta, `category`. Vacío o desconocido es NE.

    La respuesta de GET /v1/species/{key}/iucnRedListCategory es un objeto
    con `code` (LC, CR...) y `category` (LEAST_CONCERN, CRITICALLY_ENDANGERED...).
    """
    if not isinstance(payload, dict) or not payload:
        return "NE"
    codigo = str(payload.get("code") or "").strip().upper()
    if codigo in CATEGORIAS_UICN:
        return codigo
    categoria = str(payload.get("category") or "").strip().upper()
    return _CODIGO_DE_CATEGORIA.get(categoria, "NE")


def elegir_nombre_comun_es(nombres: list[dict]) -> str | None:
    """El primer nombre en español con preferred, o el que más fuentes repiten."""
    espanol = [
        fila
        for fila in nombres
        if str(fila.get("language") or "").lower() == "spa" and str(fila.get("vernacularName") or "").strip()
    ]
    for fila in espanol:
        if fila.get("preferred") is True:
            return str(fila["vernacularName"]).strip()
    if not espanol:
        return None
    fuentes: dict[str, set[str]] = {}
    orden: list[str] = []
    for fila in espanol:
        nombre = str(fila["vernacularName"]).strip()
        if nombre not in fuentes:
            fuentes[nombre] = set()
            orden.append(nombre)
        fuente = str(fila.get("source") or "").strip() or "Sin fuente"
        fuentes[nombre].add(fuente)
    return max(orden, key=lambda nombre: (len(fuentes[nombre]), -orden.index(nombre)))


class ClienteGbif:
    """Cliente de las tres lecturas de especie que usa la ingesta y el enriquecimiento."""

    def __init__(self, sesion: requests.Session | None = None, timeout: float = 30) -> None:
        self.sesion = sesion or crear_sesion()
        self.timeout = timeout
        self.llamadas = 0
        self.sesion.hooks["response"].append(self._contar_respuesta)

    def _contar_respuesta(self, _respuesta: requests.Response, *_args: object, **_kwargs: object) -> None:
        self.llamadas += 1

    def match_especie(self, nombre: str) -> dict:
        """GET /v1/species/match?name=."""
        respuesta = self.sesion.get(
            f"{GBIF_API}/species/match",
            params={"name": nombre},
            timeout=self.timeout,
        )
        respuesta.raise_for_status()
        datos = respuesta.json()
        return datos if isinstance(datos, dict) else {}

    def iucn(self, taxon_key: int) -> str:
        """Categoría global. 404 o cuerpo vacío devuelven NE."""
        respuesta = self.sesion.get(
            f"{GBIF_API}/species/{int(taxon_key)}/iucnRedListCategory",
            timeout=self.timeout,
        )
        if respuesta.status_code == 404:
            return "NE"
        respuesta.raise_for_status()
        if not respuesta.content or not respuesta.text.strip():
            return "NE"
        return codigo_iucn(respuesta.json())

    def vernaculos(self, taxon_key: int) -> list[dict]:
        """Nombres en español, catalán, gallego, euskera y portugués, página a página."""
        offset = 0
        limite = 300
        guardados: list[dict] = []
        while offset < 20000:
            respuesta = self.sesion.get(
                f"{GBIF_API}/species/{int(taxon_key)}/vernacularNames",
                params={"limit": limite, "offset": offset},
                timeout=self.timeout,
            )
            respuesta.raise_for_status()
            pagina = respuesta.json()
            if not isinstance(pagina, dict):
                break
            resultados = pagina.get("results") or []
            for fila in resultados:
                if not isinstance(fila, dict):
                    continue
                idioma = str(fila.get("language") or "").lower()
                if idioma in IDIOMAS_VERNACULOS and str(fila.get("vernacularName") or "").strip():
                    guardados.append(fila)
            if pagina.get("endOfRecords", True) or not resultados:
                break
            offset += int(pagina.get("limit") or limite)
        return guardados

"""Miniaturas GBIF: URL del servicio de imágenes, caché en disco y licencias."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from db_config import BASE_DIR

CARPETA_CACHE = BASE_DIR / "datos" / "cache_imagenes"
TAMANO_MINIATURA = 200


def md5_url(url: str) -> str:
    return hashlib.md5(url.encode("utf-8")).hexdigest()


def url_miniatura_gbif(occurrence_key: int, identifier: str, ancho: int = TAMANO_MINIATURA) -> str:
    """Servicio Thumbor de GBIF: /v1/image/cache/{ancho}x/occurrence/{id}/media/{md5}."""
    digest = md5_url(identifier)
    return f"https://api.gbif.org/v1/image/cache/{ancho}x/occurrence/{occurrence_key}/media/{digest}"


def ruta_cache(clave: str) -> Path:
    CARPETA_CACHE.mkdir(parents=True, exist_ok=True)
    nombre = md5_url(clave) if "://" in clave or ":" in clave else clave
    return CARPETA_CACHE / f"{nombre}.jpg"


def medias_still(raw_json: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not raw_json:
        return []
    media = raw_json.get("media") or []
    if not isinstance(media, list):
        return []
    salida = []
    for item in media:
        if not isinstance(item, dict):
            continue
        tipo = str(item.get("type") or "").strip()
        if tipo and tipo != "StillImage":
            continue
        identificador = (item.get("identifier") or item.get("references") or "").strip()
        if identificador.startswith("http"):
            salida.append(item)
    return salida


def licencia_incrustable(licencia: str | None) -> bool:
    """Solo CC0, CC BY y CC BY-NC (sin ND ni «todos los derechos reservados»)."""
    n = (licencia or "").strip().lower()
    if not n:
        return False
    if "all rights reserved" in n or "todos los derechos" in n:
        return False
    compact = n.replace("_", "-").replace(" ", "")
    if "by-nc-nd" in compact or "by-nd" in compact or "ccbyncnd" in compact:
        return False
    if "cc0" in compact or "publicdomain" in compact or "/publicdomain/" in n:
        return True
    if "by-nc" in compact or "/licenses/by-nc/" in n:
        return True
    if "cc-by" in compact or "ccby" in compact or "/licenses/by/" in n:
        return True
    return False


def autor_media(item: dict[str, Any]) -> str:
    return (
        (item.get("creator") or item.get("rightsHolder") or item.get("publisher") or "").strip()
        or "Autor no indicado"
    )


def foto_permitida(licencia: str | None, uso: str = "todo") -> bool:
    """La regla de incrustar no cambia. En uso comercial, CC BY-NC tampoco se muestra."""
    if not licencia_incrustable(licencia):
        return False
    if uso == "comercial":
        from licencias import normalizar_licencia

        return normalizar_licencia(licencia) in {"CC0", "CC-BY"}
    return True


def licencia_media(item: dict[str, Any]) -> str:
    return (item.get("license") or item.get("licence") or "").strip() or "Licencia no indicada"


def cargar_miniatura(
    occurrence_key: int,
    identifier: str,
    *,
    sesion: requests.Session | None = None,
    forzar: bool = False,
) -> Path:
    """Descarga miniatura (caché GBIF o original) y la guarda en datos/cache_imagenes/."""
    destino = ruta_cache(f"{occurrence_key}:{identifier}")
    if destino.exists() and destino.stat().st_size > 0 and not forzar:
        return destino
    http = sesion or requests.Session()
    ultimo_error: Exception | None = None
    for url in (url_miniatura_gbif(occurrence_key, identifier), identifier):
        try:
            respuesta = http.get(url, timeout=40)
            if respuesta.status_code != 200 or not respuesta.content:
                continue
            imagen = Image.open(io.BytesIO(respuesta.content)).convert("RGB")
            imagen.thumbnail((TAMANO_MINIATURA, TAMANO_MINIATURA))
            destino.parent.mkdir(parents=True, exist_ok=True)
            imagen.save(destino, format="JPEG", quality=85)
            return destino
        except Exception as exc:  # noqa: BLE001
            ultimo_error = exc
    if ultimo_error:
        raise RuntimeError(f"No se pudo cargar la miniatura: {ultimo_error}") from ultimo_error
    raise RuntimeError("No se pudo cargar la miniatura.")

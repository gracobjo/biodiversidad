"""Nombre visible y color de la categoría global de la UICN."""

from __future__ import annotations

from typing import Any

NOTA_UICN = "Categoría global de la UICN, no la del Catálogo Español de Especies Amenazadas."
COLORES_UICN = {
    "CR": ("#d00000", "white"),
    "EN": ("#e85d04", "white"),
    "VU": ("#ffba08", "#1a1a1a"),
    "NT": ("#95d5b2", "#1a1a1a"),
    "LC": ("#2d6a4f", "white"),
}


def categoria_heredada(
    species_key: int | None,
    taxon_key: int | None,
    fichas_por_clave: dict[int, tuple[str, str | None, str | None]],
) -> str | None:
    """Categoría de la especie. Una subespecie o un sinónimo usa `species_key`."""
    clave = species_key if species_key is not None else taxon_key
    if clave is None:
        return None
    ficha = fichas_por_clave.get(int(clave))
    if not ficha:
        return None
    return ficha[2]


def etiqueta_especie(nombre: str, comun: str | None) -> str:
    """«Canis lupus — lobo». Sin nombre común, solo el científico."""
    comun = (comun or "").strip()
    if not comun:
        return nombre
    return f"{nombre} — {comun}"


def pintar_etiqueta_uicn(etiqueta: Any, categoria: str | None) -> None:
    """Pinta CR, EN, VU, NT y LC. El resto, si viene, queda en gris."""
    codigo = (categoria or "").strip().upper()
    if codigo in COLORES_UICN:
        fondo, texto = COLORES_UICN[codigo]
        etiqueta.configure(text=codigo, bg=fondo, fg=texto)
        return
    if codigo:
        etiqueta.configure(text=codigo, bg="#e9ecef", fg="#333333")
        return
    etiqueta.configure(text="", bg="#f0f0f0", fg="#333333")

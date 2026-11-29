"""Nombre visible y color de la categoría global de la UICN."""

from __future__ import annotations

from typing import Any

NOTA_UICN = "Categoría global de la UICN, no la del Catálogo Español de Especies Amenazadas."

# Orden de amenaza habitual en la Lista Roja (tras la expansión de UICN).
DESCRIPCIONES_UICN: dict[str, str] = {
    "UICN": "Unión Internacional para la Conservación de la Naturaleza",
    "EX": "Extinto",
    "EW": "Extinto en estado silvestre",
    "CR": "En peligro crítico",
    "EN": "En peligro",
    "VU": "Vulnerable",
    "NT": "Casi amenazado",
    "LC": "Preocupación menor",
    "DD": "Datos insuficientes",
    "NE": "No evaluado",
}

COLORES_UICN = {
    "CR": ("#d00000", "white"),
    "EN": ("#e85d04", "white"),
    "VU": ("#ffba08", "#1a1a1a"),
    "NT": ("#95d5b2", "#1a1a1a"),
    "LC": ("#2d6a4f", "white"),
}

_ORDEN_LEYENDA = ("UICN", "CR", "EN", "VU", "NT", "LC", "DD", "NE", "EX", "EW")


def leyenda_uicn(*, con_nota: bool = True) -> str:
    """Texto para la GUI: UICN y el significado de cada código."""
    partes = [f"{codigo}: {DESCRIPCIONES_UICN[codigo]}" for codigo in _ORDEN_LEYENDA]
    texto = " · ".join(partes)
    if con_nota:
        return f"{texto}. {NOTA_UICN}"
    return texto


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

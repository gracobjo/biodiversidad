"""Miniaturas StillImage con caché en disco."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st

from galeria_imagenes import cargar_miniatura
from web.datos import fotos_galeria
from web.sesion import preparar
from web.filtros import barra_lateral, clave_cache, kwargs_ocurrencias


def _licencia_corta(texto: str | None) -> str:
    bajo = (texto or "").lower()
    for codigo, etiqueta in (
        ("by-nc-nd", "CC BY-NC-ND"),
        ("by-nc-sa", "CC BY-NC-SA"),
        ("by-nc", "CC BY-NC"),
        ("by-nd", "CC BY-ND"),
        ("by-sa", "CC BY-SA"),
        ("cc0", "CC0"),
        ("/by/", "CC BY"),
    ):
        if codigo in bajo:
            return etiqueta
    return texto or "licencia no indicada"


preparar()
st.title("Galería")

filtro = barra_lateral()
clave = clave_cache(filtro)
kwargs = kwargs_ocurrencias(filtro)
fotos, omitidas_nc = fotos_galeria(clave, kwargs, limite=300)
nota = f"{len(fotos)} fotos en la muestra del filtro."
if omitidas_nc:
    nota += f" Fotos omitidas por licencia CC BY-NC: {omitidas_nc}."
st.caption(nota)

tamano = 48
paginas = max(1, (len(fotos) + tamano - 1) // tamano)
pagina = st.number_input("Página", min_value=1, max_value=paginas, value=1, step=1)
lote = fotos[(pagina - 1) * tamano : pagina * tamano]

rejilla = st.container(horizontal=True, wrap=True)
for item in lote:
    nombre = item["nombre"] or "registro sin nombre"
    autor = item["autor"] or "autor no indicado"
    with rejilla, st.container(width=220, border=True):
        try:
            ruta = cargar_miniatura(item["key"], item["identifier"])
            st.image(str(ruta), width="stretch", alt=f"Foto de {nombre}, {autor}")
        except Exception:
            st.caption(f"Miniatura no disponible de {nombre}")
        st.caption(f"{nombre}\n{autor} · {_licencia_corta(item['licencia'])}")
        st.markdown(
            f"[Ficha de {nombre} en GBIF]({item['gbif_url']}) · "
            f"[Foto original de {nombre}]({item['identifier']})"
        )


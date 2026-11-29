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

st.set_page_config(page_title="Galería", layout="wide")

preparar()
st.title("Galería")

filtro = barra_lateral()
clave = clave_cache(filtro)
kwargs = kwargs_ocurrencias(filtro)
fotos = fotos_galeria(clave, kwargs, limite=300)
st.caption(f"{len(fotos)} fotos StillImage en la muestra del filtro.")

tamano = 48
paginas = max(1, (len(fotos) + tamano - 1) // tamano)
pagina = st.number_input("Página", min_value=1, max_value=paginas, value=1, step=1)
lote = fotos[(pagina - 1) * tamano : pagina * tamano]

cols = st.columns(6)
for i, item in enumerate(lote):
    with cols[i % 6]:
        try:
            ruta = cargar_miniatura(item["key"], item["identifier"])
            st.image(str(ruta), use_container_width=True)
        except Exception:
            st.write("(sin miniatura)")
        st.caption(f"{item['nombre'] or ''}\n{item['autor']} · {item['licencia']}")
        st.markdown(f"[GBIF]({item['gbif_url']}) · [original]({item['identifier']})")


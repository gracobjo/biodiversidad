"""Cuadro de mando Streamlit (solo lectura).

    uv run streamlit run app_web.py
"""

from __future__ import annotations

import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parent
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st

from gui.comun import destino_en_uso
from web.datos import catalogo_web, contar_filtrado, metricas_resumen
from web.filtros import barra_lateral, clave_cache, kwargs_ocurrencias
from web.sesion import preparar

st.set_page_config(
    page_title="Biodiversidad GBIF",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="expanded",
)

preparar()

st.title("Biodiversidad GBIF")
st.caption(
    f"Cuadro de mando en solo lectura · {destino_en_uso()}. "
    "Las ingestas siguen en la ventana Tkinter y en la CLI."
)

filtro = barra_lateral()
clave = clave_cache(filtro)
kwargs = kwargs_ocurrencias(filtro)
cat = catalogo_web()
metricas = metricas_resumen(clave, kwargs)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Registros (filtro)", f"{metricas['registros']:,}")
c2.metric("Especies (muestra)", f"{metricas['especies_muestra']:,}")
c3.metric("Base · ocurrencias", f"{cat['conteos']['ocurrencias']:,}")
c4.metric("Base · datasets", f"{cat['conteos']['datasets']:,}")

st.markdown(
    """
Usa el menú de la izquierda para abrir **Resumen**, **Consultar**, **Mapa**,
**Indicadores**, **Galería** e **Informe**. Los filtros de la barra lateral
se guardan en la URL (`query_params`) para compartir una vista concreta.
"""
)

total_filtro = contar_filtrado(clave, kwargs)
st.info(f"Con los filtros actuales hay **{total_filtro:,}** registros.")

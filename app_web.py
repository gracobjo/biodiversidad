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

from web.sesion import preparar

st.set_page_config(
    page_title="Biodiversidad GBIF",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="auto",
)

preparar()

pagina = st.navigation(
    [
        st.Page("pages/0_Inicio.py", title="Inicio", default=True),
        st.Page("pages/1_Resumen.py", title="Resumen", url_path="Resumen"),
        st.Page("pages/2_Consultar.py", title="Consultar", url_path="Consultar"),
        st.Page("pages/3_Mapa.py", title="Mapa", url_path="Mapa"),
        st.Page("pages/4_Indicadores.py", title="Indicadores", url_path="Indicadores"),
        st.Page("pages/5_Galeria.py", title="Galería", url_path="Galeria"),
        st.Page("pages/6_Informe.py", title="Informe", url_path="Informe"),
        st.Page("pages/7_Ingestas.py", title="Ingestas", url_path="Ingestas"),
    ]
)
pagina.run()

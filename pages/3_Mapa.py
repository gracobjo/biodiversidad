"""Mapa Folium con las capas de la Fase 6."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st
from streamlit_folium import st_folium

from exportacion_gbif import construir_mapa_folium
from web.datos import tabla_mapa
from web.sesion import preparar
from web.filtros import barra_lateral, clave_cache, kwargs_ocurrencias

preparar()
st.title("Mapa")

filtro = barra_lateral()
clave = clave_cache(filtro)
kwargs = kwargs_ocurrencias(filtro)
df = tabla_mapa(clave, kwargs, limite=2500)

if df.empty or "decimalLatitude" not in df.columns:
    st.warning("No hay coordenadas con este filtro.")
else:
    try:
        mapa, pintados, recortado = construir_mapa_folium(df)
    except ValueError as exc:
        st.error(str(exc))
    else:
        nota = f"Mapa del filtro: {pintados:,} puntos agrupados. Se pueden encender el calor, la extensión y las celdas de 10 km."
        if recortado:
            nota += " Como máximo se dibujan 2.500 puntos."
        st.caption(nota)
        st_folium(mapa, width=None, height=640, returned_objects=[])


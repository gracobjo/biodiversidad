"""Portada del cuadro de mando."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st

from gui.comun import destino_en_uso
from web.datos import catalogo_web, contar_filtrado, metricas_resumen
from web.filtros import barra_lateral, clave_cache, kwargs_ocurrencias
from web.sesion import preparar

preparar()

st.title("Biodiversidad GBIF")
st.caption(f"Solo lectura · {destino_en_uso()}")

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

total_filtro = contar_filtrado(clave, kwargs)
st.info(f"Con los filtros de la barra lateral hay {total_filtro:,} registros.")

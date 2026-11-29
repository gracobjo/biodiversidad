"""Métricas clave del filtro actual."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st

from gui.comun import destino_en_uso
from web.datos import catalogo_web, metricas_resumen
from web.sesion import preparar
from web.filtros import barra_lateral, clave_cache, kwargs_ocurrencias

st.set_page_config(page_title="Resumen", layout="wide")

preparar()
st.title("Resumen")
st.caption(destino_en_uso())

filtro = barra_lateral()
clave = clave_cache(filtro)
kwargs = kwargs_ocurrencias(filtro)
m = metricas_resumen(clave, kwargs)
cat = catalogo_web()

a, b, c, d = st.columns(4)
a.metric("Registros filtrados", f"{m['registros']:,}")
b.metric("Especies (hasta 5.000)", f"{m['especies_muestra']:,}")
c.metric("Con foto (muestra)", f"{m['con_foto_muestra']:,}")
d.metric("Con coordenadas (muestra)", f"{m['con_coords_muestra']:,}")

st.subheader("Tamaño de la base")
t1, t2, t3, t4 = st.columns(4)
t1.metric("Ocurrencias", f"{cat['conteos']['ocurrencias']:,}")
t2.metric("Taxones", f"{cat['conteos']['taxones']:,}")
t3.metric("Datasets", f"{cat['conteos']['datasets']:,}")
t4.metric("Organizaciones", f"{cat['conteos']['organizaciones']:,}")

st.caption(
    f"La muestra de especies/foto/coordenadas usa hasta {m['muestra']:,} registros del filtro."
)


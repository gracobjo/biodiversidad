"""Selector de tema y las mismas figuras que la GUI."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st

from kpis.grafico import figuras_indicador
from kpis.vista import TEMAS, filas_indicador
from web.sesion import preparar
from web.filtros import barra_lateral
from web.sesion import sesion_bd

st.set_page_config(page_title="Indicadores", layout="wide")

preparar()
st.title("Indicadores")

filtro = barra_lateral()
etiquetas = {clave: titulo for clave, titulo in TEMAS}
tema = st.selectbox("Tema", list(etiquetas), format_func=lambda c: etiquetas[c])

with st.spinner("Calculando…"):
    with sesion_bd() as session:
        nodos, estado = filas_indicador(tema, session, filtro)
        paneles = figuras_indicador(tema, session, filtro)

st.caption(estado)

filas_tabla = []
for nodo in nodos:
    filas_tabla.append(
        {
            "Indicador": nodo.titulo,
            "Detalle": nodo.detalle,
            "Registros": nodo.registros,
            "%": nodo.porcentaje,
        }
    )
    for hijo in nodo.hijos:
        filas_tabla.append(
            {
                "Indicador": f" · {hijo.titulo}",
                "Detalle": hijo.detalle,
                "Registros": hijo.registros,
                "%": hijo.porcentaje,
            }
        )
if filas_tabla:
    st.dataframe(filas_tabla, use_container_width=True, hide_index=True)

for titulo, figura in paneles:
    st.subheader(titulo)
    st.pyplot(figura, clear_figure=True)


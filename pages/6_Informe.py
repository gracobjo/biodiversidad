"""Genera el HTML del informe y ofrece descarga."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st

from informes.generar import generar_informe
from web.sesion import preparar
from web.filtros import barra_lateral
from web.sesion import sesion_bd

st.set_page_config(page_title="Informe", layout="wide")

preparar()
st.title("Informe")
st.caption("Mismo generador que la GUI (`src/informes/`). Solo lectura sobre la base.")

filtro = barra_lateral()

if st.button("Generar informe HTML", type="primary"):
    with st.spinner("Generando informe…"):
        with sesion_bd() as session:
            resultado = generar_informe(session, filtro)
    ruta: Path = resultado["html"]
    st.success(
        f"{resultado['registros']:,} registros · "
        f"{resultado['fotos_incrustadas']} fotos incrustadas · "
        f"{resultado['fotos_enlazadas']} enlazadas"
    )
    html = ruta.read_bytes()
    st.download_button(
        "Descargar HTML",
        data=html,
        file_name=ruta.name,
        mime="text/html",
    )
    if resultado.get("csv"):
        csv_ruta: Path = resultado["csv"]
        st.download_button(
            "Descargar CSV de conjunto derivado",
            data=csv_ruta.read_bytes(),
            file_name=csv_ruta.name,
            mime="text/csv",
        )
    if resultado.get("citas_doi"):
        for cita in resultado["citas_doi"]:
            st.write(cita)


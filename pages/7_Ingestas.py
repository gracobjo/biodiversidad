"""Historial de ingestas (solo lectura)."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st

from informes.citas import citas_doi
from models import Ingesta
from servicio_ingesta import listar_ingestas
from web.sesion import preparar, sesion_bd

st.set_page_config(page_title="Ingestas", layout="wide")

preparar()
st.title("Ingestas")
st.caption("Historial de descargas. Solo lectura: no se lanza ninguna ingesta desde la web.")

filas = listar_ingestas(sesion_bd, limite=200)
if not filas:
    st.info("No hay ingestas registradas en esta base.")
    st.stop()

citas_map: dict[int, str] = {}
for f in filas:
    if not f.get("doi"):
        continue
    textos = citas_doi(
        [
            Ingesta(
                id=f["id"],
                taxon_key=f["taxon_key"],
                doi=f["doi"],
                inicio=f["inicio"],
                fin=f["fin"],
            )
        ]
    )
    if textos:
        citas_map[f["id"]] = textos[0]

for f in filas:
    fecha = f["fin"] or f["inicio"]
    fecha_txt = fecha.isoformat(sep=" ", timespec="seconds") if hasattr(fecha, "isoformat") else str(fecha or "—")
    filtros = f.get("filtros") or {}
    filtros_txt = ", ".join(f"{k}={v}" for k, v in filtros.items() if v not in (None, "", []))
    with st.expander(f"#{f['id']} · {f.get('nombre') or f['taxon_key']} · {fecha_txt}"):
        st.write(
            {
                "Fecha": fecha_txt,
                "Filtros": filtros_txt or "—",
                "Método": f.get("metodo") or "—",
                "Registros": f.get("descargados"),
                "Estado": f.get("estado"),
                "DOI": f.get("doi") or "—",
            }
        )
        cita = citas_map.get(f["id"])
        if cita:
            st.markdown(f"**Cita:** {cita}")

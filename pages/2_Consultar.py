"""Tabla paginada y descarga CSV."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import pandas as pd
import streamlit as st

from web.datos import contar_filtrado, pagina_ocurrencias
from web.filtros import barra_lateral, clave_cache, kwargs_ocurrencias
from web.sesion import preparar

preparar()
st.title("Consultar")

filtro = barra_lateral()
clave = clave_cache(filtro)
kwargs = kwargs_ocurrencias(filtro)
total = contar_filtrado(clave, kwargs)

tamano = st.selectbox("Filas por página", [25, 50, 100, 200], index=1)
paginas = max(1, (total + tamano - 1) // tamano)
pagina = st.number_input("Página", min_value=1, max_value=paginas, value=1, step=1)
offset = (pagina - 1) * tamano

filas = pagina_ocurrencias(clave, kwargs, tamano, offset)
df = pd.DataFrame(filas)
st.caption(f"{total:,} registros · página {pagina} de {paginas} · desde el registro {offset + 1}")

if df.empty:
    st.warning("No hay registros con este filtro.")
else:
    st.dataframe(
        df,
        width="stretch",
        hide_index=True,
        alt="Ocurrencias de esta página",
        column_config={
            "gbif_url": st.column_config.LinkColumn(),
            "url_imagen": st.column_config.LinkColumn(),
        },
    )
    csv = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Descargar CSV de esta página",
        data=csv,
        file_name="consulta_gbif.csv",
        mime="text/csv",
    )
    if total > tamano:
        # CSV de hasta 5.000 del filtro
        if st.button("Preparar CSV ampliado (máx. 5.000)"):
            ampliado = pagina_ocurrencias(clave, kwargs, 5000, 0)
            st.download_button(
                "Descargar CSV ampliado",
                data=pd.DataFrame(ampliado).to_csv(index=False).encode("utf-8"),
                file_name="consulta_gbif_ampliada.csv",
                mime="text/csv",
            )

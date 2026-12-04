"""Portada del cuadro de mando."""

from __future__ import annotations

import os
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
from web.cribado_local import ErrorArranque, GestorCribado, abrir_navegador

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


@st.cache_resource
def gestor_cribado() -> GestorCribado:
    return GestorCribado()


st.subheader("Cribado ambiental preliminar")
st.caption("Inicia el cribado en este ordenador, independientemente de los datos del cuadro de mando.")
if st.get_option("server.address") not in {"127.0.0.1", "localhost", "::1"}:
    st.warning(
        "El arranque automático solo está disponible con Streamlit vinculado a localhost. "
        "Reinicie con: uv run streamlit run app_web.py --server.address 127.0.0.1"
    )
else:
    gestor = gestor_cribado()
    archivo_catalogo = st.file_uploader(
        "Selecciona el catálogo legal JSON",
        type=["json"],
        key="cribado_catalogo",
        help="El catálogo debe estar revisado; uno vacío solo sirve para pruebas.",
    )
    if os.environ.get("CRIBADO_CATALOGO"):
        st.caption("Si no seleccionas un archivo, se utilizará el catálogo configurado en CRIBADO_CATALOGO.")
    if st.button("Iniciar y abrir cribado", key="iniciar_cribado"):
        try:
            with st.spinner("Iniciando los servicios locales del cribado..."):
                if archivo_catalogo is not None:
                    url = gestor.iniciar_archivo(archivo_catalogo.getvalue())
                elif os.environ.get("CRIBADO_CATALOGO"):
                    url = gestor.iniciar(os.environ["CRIBADO_CATALOGO"])
                else:
                    raise ErrorArranque("Seleccione un catálogo legal JSON.")
            st.session_state["cribado_iniciado"] = True
            try:
                abierto = abrir_navegador(url)
            except OSError as error:
                abierto = False
                st.warning(f"No se pudo abrir el navegador: {error}")
            if not abierto:
                st.warning("No se pudo abrir el navegador automáticamente; use el enlace siguiente.")
        except ErrorArranque as error:
            st.error(str(error))
    url = gestor.url()
    if url:
        st.link_button("Abrir cribado ambiental", url)
        if st.button("Detener cribado", key="detener_cribado"):
            gestor.detener()
            st.session_state["cribado_iniciado"] = False
            st.rerun()
    elif st.session_state.get("cribado_iniciado", False):
        st.warning("El cribado se ha detenido; vuelva a iniciarlo.")

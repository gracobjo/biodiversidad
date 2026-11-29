"""Conexión (secrets → .env) y freno si faltan migraciones."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from herramientas.migrar import COMANDO, pendientes


def url_conexion() -> str:
    """DB_URL desde st.secrets si existe; si no, desde .env / piezas MySQL."""
    try:
        if "DB_URL" in st.secrets and str(st.secrets["DB_URL"]).strip():
            return str(st.secrets["DB_URL"]).strip()
    except Exception:
        pass
    from db_config import url_base_datos

    return url_base_datos()


def _resolver_url(url: str) -> str:
    if not url.startswith("sqlite:"):
        return url
    from db_config import _resolver_sqlite

    if "?" in url:
        base, qs = url.split("?", 1)
        return f"{_resolver_sqlite(base)}?{qs}"
    return _resolver_sqlite(url)


def configurar_y_comprobar() -> None:
    """Fija el motor y detiene la app si hay migraciones pendientes."""
    from database import configurar_engine, get_engine

    configurar_engine(_resolver_url(url_conexion()))
    faltan = pendientes(get_engine())
    if faltan:
        st.error(
            "Hay migraciones pendientes: "
            + ", ".join(faltan)
            + ". La app no continúa hasta aplicarlas."
        )
        st.code(COMANDO, language="bash")
        st.stop()

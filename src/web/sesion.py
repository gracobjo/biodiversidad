"""Motor y sesión para Streamlit. Solo lectura: no lanza ingestas."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

_RAIZ = Path(__file__).resolve().parents[2]
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))


def preparar() -> None:
    """Configura la URL (secrets/.env) y frena si faltan migraciones."""
    from web.arranque import configurar_y_comprobar

    configurar_y_comprobar()


@st.cache_resource
def motor():
    """Un solo engine por proceso Streamlit (tras preparar())."""
    from database import get_engine

    return get_engine()


def sesion_bd():
    """Context manager de sesión ligado al engine en caché."""
    from database import get_session

    motor()
    return get_session()

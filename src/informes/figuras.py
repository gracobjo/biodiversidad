"""Figuras matplotlib → PNG en base64 para el informe."""

from __future__ import annotations

import base64
import io

from matplotlib.figure import Figure
from sqlalchemy.orm import Session

from kpis.filtros import FiltroKpi
from kpis.grafico import figuras_indicador


def figura_a_base64(figura: Figure) -> str:
    buffer = io.BytesIO()
    figura.savefig(buffer, format="png", bbox_inches="tight", dpi=120)
    buffer.seek(0)
    return base64.b64encode(buffer.read()).decode("ascii")


def paneles_base64(tema: str, session: Session, filtro: FiltroKpi) -> list[tuple[str, str]]:
    salida: list[tuple[str, str]] = []
    for titulo, figura in figuras_indicador(tema, session, filtro):
        try:
            salida.append((titulo, figura_a_base64(figura)))
        finally:
            import matplotlib.pyplot as plt

            plt.close(figura)
    return salida

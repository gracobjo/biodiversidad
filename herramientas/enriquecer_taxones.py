"""Pide a GBIF la categoría UICN global y los nombres comunes de los taxones ya guardados.

Salta los enriquecidos hace menos de 30 días. `--forzar` los vuelve a pedir.

    uv run python -m herramientas.enriquecer_taxones
    uv run python -m herramientas.enriquecer_taxones --forzar
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parent.parent
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import requests
from sqlalchemy import select

from database import get_session
from gbif_cliente import ClienteGbif
from models import Taxon
from repository import BiodiversidadRepository


def enriquecer(forzar: bool = False) -> dict[str, int]:
    """Un taxón por transacción. Un fallo HTTP no borra lo ya guardado."""
    cliente = ClienteGbif()
    with get_session() as session:
        claves = [int(clave) for clave in session.scalars(select(Taxon.taxon_key))]
    hechos = saltados = fallidos = 0
    for clave in claves:
        try:
            with get_session() as session:
                if BiodiversidadRepository(session).enriquecer_taxon(clave, cliente, forzar=forzar):
                    hechos += 1
                else:
                    saltados += 1
        except requests.RequestException:
            fallidos += 1
    return {"enriquecidos": hechos, "saltados": saltados, "fallidos": fallidos}


def main() -> None:
    parser = argparse.ArgumentParser(description="Enriquece los taxones guardados con UICN y nombres comunes.")
    parser.add_argument("--forzar", action="store_true", help="Vuelve a pedir los enriquecidos hace menos de 30 días.")
    args = parser.parse_args()
    resumen = enriquecer(forzar=args.forzar)
    print(
        f"Enriquecidos: {resumen['enriquecidos']}. "
        f"Saltados: {resumen['saltados']}. "
        f"Fallidos: {resumen['fallidos']}."
    )


if __name__ == "__main__":
    main()

"""Rellena esfuerzo_referencia con las facetas de GBIF.

Desde la raíz:

    uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES,PT --desde 2015 --hasta 2025
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parent.parent
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from database import get_session
from kpis.tendencias import actualizar_esfuerzo_gbif


def main() -> None:
    parser = argparse.ArgumentParser(description="Consulta a GBIF el esfuerzo del grupo de referencia.")
    parser.add_argument("--clase", required=True, help="Nombre de la clase, por ejemplo Mammalia.")
    parser.add_argument("--paises", default="ES", help="Códigos ISO separados por comas.")
    parser.add_argument("--desde", type=int, default=None)
    parser.add_argument("--hasta", type=int, default=None)
    args = parser.parse_args()
    paises = [parte.strip().upper() for parte in args.paises.split(",") if parte.strip()]
    with get_session() as session:
        tocadas = actualizar_esfuerzo_gbif(
            session,
            args.clase.strip(),
            paises,
            anio_min=args.desde,
            anio_max=args.hasta,
        )
        session.commit()
    print(f"Esfuerzo de {args.clase}: {tocadas} filas en esfuerzo_referencia.")


if __name__ == "__main__":
    main()

"""Elimina una ocurrencia de la base local por su clave GBIF.

    uv run python -m herramientas.eliminar_ocurrencia --clave 123456789
    uv run python -m herramientas.eliminar_ocurrencia --clave 123456789 --si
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
from repository import BiodiversidadRepository


def main() -> int:
    parser = argparse.ArgumentParser(description="Elimina una ocurrencia de la base local.")
    parser.add_argument("--clave", type=int, required=True, help="Clave GBIF de la ocurrencia.")
    parser.add_argument("--si", action="store_true", help="Confirma el borrado sin preguntar.")
    args = parser.parse_args()

    if not args.si:
        respuesta = input(f"¿Eliminar la ocurrencia {args.clave} de la base local? [s/N] ").strip().lower()
        if respuesta not in {"s", "si", "sí"}:
            print("Operación cancelada; no se ha eliminado ningún registro.")
            return 0

    with get_session() as session:
        eliminada = BiodiversidadRepository(session).eliminar_ocurrencia(args.clave)

    if not eliminada:
        print(f"No existe una ocurrencia con la clave {args.clave}.")
        return 1

    print(f"Ocurrencia {args.clave} eliminada de la base local.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Marca ocurrencias que ya no están en GBIF para una ingesta.

    uv run python -m herramientas.comprobar_retirados --ingesta 12
    uv run python -m herramientas.comprobar_retirados --ingesta 12 --simular
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parent.parent
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import truststore

truststore.inject_into_ssl()

from database import get_session
from gbif_cliente import crear_sesion
from servicio_ingesta import marcar_retirados


def main() -> None:
    parser = argparse.ArgumentParser(description="Marca registros retirados de GBIF.")
    parser.add_argument("--ingesta", type=int, required=True)
    parser.add_argument("--simular", action="store_true")
    args = parser.parse_args()
    resumen = marcar_retirados(
        get_session,
        args.ingesta,
        sesion_http=crear_sesion(),
        simular=args.simular,
        on_log=print,
    )
    print(
        f"{'Simulación: ' if args.simular else ''}"
        f"locales {resumen['locales']}, actuales {resumen['actuales']}, "
        f"retirados {resumen['retirados']}."
    )


if __name__ == "__main__":
    main()

"""Rellena esfuerzo_referencia con las facetas de GBIF.

Desde la raíz:

    uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES,PT --desde 2015 --hasta 2025
    uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES --comunidad ESP.12_1 --desde 2024 --hasta 2024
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
from descarga import listar_gadm_nivel1, resolver_gadm
from gbif_cliente import crear_sesion
from kpis.tendencias import actualizar_esfuerzo_gbif


def main() -> None:
    parser = argparse.ArgumentParser(description="Consulta a GBIF el esfuerzo del grupo de referencia.")
    parser.add_argument("--clase", required=True, help="Nombre de la clase, por ejemplo Mammalia.")
    parser.add_argument("--paises", default="ES", help="Códigos ISO separados por comas.")
    parser.add_argument("--desde", type=int, default=None)
    parser.add_argument("--hasta", type=int, default=None)
    parser.add_argument(
        "--comunidad",
        default="",
        help="Código GADM de nivel 1 (ESP.12_1) o nombre de la comunidad.",
    )
    args = parser.parse_args()
    paises = [parte.strip().upper() for parte in args.paises.split(",") if parte.strip()]
    http = crear_sesion()
    with get_session() as session:
        gadm_gid = None
        gadm_nombre = None
        if args.comunidad.strip():
            conocidos = listar_gadm_nivel1(session)
            gadm_gid, gadm_nombre = resolver_gadm(args.comunidad.strip(), conocidos, http)
            if not gadm_gid:
                raise SystemExit(f"No se reconoce la comunidad «{args.comunidad}».")
            print(f"Comunidad: {gadm_nombre or gadm_gid} ({gadm_gid}).")
        resumen = actualizar_esfuerzo_gbif(
            session,
            args.clase.strip(),
            paises,
            sesion_http=http,
            anio_min=args.desde,
            anio_max=args.hasta,
            gadm_gid=gadm_gid,
        )
        session.commit()
    print(
        f"Esfuerzo de {args.clase}: {resumen.tocadas} filas tocadas, "
        f"{resumen.llamadas} llamadas a GBIF, "
        f"años consultados {list(resumen.anios_consultados) or 'ninguno'}, "
        f"en caché {list(resumen.anios_en_cache) or 'ninguno'}."
    )


if __name__ == "__main__":
    main()
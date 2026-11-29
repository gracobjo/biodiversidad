"""Ingesta avanzada: partición, incremental y Download API.

    uv run python -m herramientas.ingestar --especie "Canis lupus" --paises ES,PT --desde 2020 --hasta 2025 --si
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
from descarga import descarga_max
from gui.comun import filtro_gbif, paises_ingesta
from servicio_ingesta import Estimacion, ejecutar_ingesta


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingesta avanzada de GBIF.")
    parser.add_argument("--especie", required=True)
    parser.add_argument("--paises", default="ES")
    parser.add_argument("--desde", default="")
    parser.add_argument("--hasta", default="")
    parser.add_argument("--comunidad", default="")
    parser.add_argument("--incremental", action="store_true")
    parser.add_argument(
        "--interpretado-desde",
        default=None,
        help="Fecha ISO para lastInterpreted (p. ej. 2026-09-01). Implica incremental.",
    )
    parser.add_argument("--download-api", action="store_true")
    parser.add_argument("--formato", default="dwca", choices=["dwca", "simple_csv"])
    parser.add_argument("--max", type=int, default=None)
    parser.add_argument("--si", action="store_true", help="Confirma aunque se supere el máximo.")
    parser.add_argument("--reanudar", type=int, default=None, help="ID de ingesta cancelada a reanudar.")
    parser.add_argument(
        "--forzar-particion",
        choices=["año", "ano", "mes"],
        default=None,
        help="Parte por año o mes aunque no se pasen los 100.000.",
    )
    args = parser.parse_args()

    def confirmar(est: Estimacion) -> bool:
        if args.si:
            return True
        print(
            f"Total {est.total_gbif:,} > máximo {est.maximo:,} "
            f"(~{est.mb_estimados:.1f} MB). Usa --si para continuar."
        )
        return False

    forzar = args.forzar_particion
    if forzar == "ano":
        forzar = "año"

    resumen = ejecutar_ingesta(
        args.especie.strip(),
        paises_ingesta(args.paises),
        filtro_gbif(args.desde, args.hasta),
        args.max or descarga_max(),
        args.comunidad or None,
        sesion_bd=get_session,
        on_log=print,
        on_progreso=lambda _v, _m, texto: print(texto),
        cancelado=lambda: False,
        confirmar=confirmar,
        incremental=args.incremental or bool(args.interpretado_desde),
        download_api=args.download_api,
        formato=args.formato,
        reanudar_id=args.reanudar,
        forzar_particion=forzar,
        interpretado_desde=args.interpretado_desde,
    )
    print(
        f"Ingesta {resumen.ingesta_id}: {resumen.estado} método={resumen.metodo} "
        f"GBIF {resumen.total_gbif} descargados {resumen.descargados} "
        f"nuevos {resumen.nuevos} actualizados {resumen.actualizados} "
        f"tiempo {resumen.segundos}s"
        + (f" DOI {resumen.doi}" if resumen.doi else "")
    )
    if resumen.aviso:
        print(resumen.aviso)
    if resumen.trozos:
        for i, t in enumerate(resumen.trozos, 1):
            print(
                f"  Trozo {i}: {t.get('pais')} {t.get('year') or ''}"
                f"{('/' + str(t['month'])) if t.get('month') else ''} "
                f"total={t.get('total')} estado={t.get('estado')}"
            )


if __name__ == "__main__":
    main()

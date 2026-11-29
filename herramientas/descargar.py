"""Descarga una especie o un grupo y anota la ingesta.

    uv run python -m herramientas.descargar --especie "Lynx pardinus" --paises ES --desde 2024 --hasta 2024
    uv run python -m herramientas.descargar --especie Mammalia --paises ES --desde 2024 --hasta 2024 --gadm ESP.12_1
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
    parser = argparse.ArgumentParser(description="Descarga ocurrencias de GBIF y anota la ingesta.")
    parser.add_argument("--especie", required=True, help="Especie o grupo: Lynx pardinus, Mammalia, Corvidae.")
    parser.add_argument("--paises", default="ES", help="Códigos separados por comas.")
    parser.add_argument("--desde", default="", help="Año o fecha de inicio.")
    parser.add_argument("--hasta", default="", help="Año o fecha de fin.")
    parser.add_argument("--maximo", type=int, default=None, help="Tope de registros. Por defecto DESCARGA_MAX.")
    parser.add_argument("--gadm", default="", help="Comunidad: nombre o gid de GADM nivel 1.")
    parser.add_argument("--si", action="store_true", help="Confirma si se supera el máximo.")
    args = parser.parse_args()

    def confirmar(est: Estimacion) -> bool:
        return bool(args.si)

    resumen = ejecutar_ingesta(
        args.especie.strip(),
        paises_ingesta(args.paises),
        filtro_gbif(args.desde, args.hasta),
        args.maximo or descarga_max(),
        args.gadm or None,
        sesion_bd=get_session,
        on_log=print,
        on_progreso=lambda _valor, _maximo, _texto: None,
        cancelado=lambda: False,
        confirmar=confirmar,
    )
    print(
        f"Estado: {resumen.estado}. GBIF {resumen.total_gbif}. "
        f"Descargados {resumen.descargados}. Guardados {resumen.guardados}. "
        f"Nuevos {resumen.nuevos}. Actualizados {resumen.actualizados}. "
        f"Especies {resumen.especies}. Tiempo {resumen.segundos} s."
    )
    if resumen.aviso:
        print(resumen.aviso)


if __name__ == "__main__":
    main()

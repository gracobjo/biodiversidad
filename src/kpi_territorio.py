"""Territorio GADM. Desde la carpeta src:

    ..\\.venv\\Scripts\\python.exe kpi_territorio.py
"""

import argparse

from database import get_session
from kpis.filtros import FiltroKpi
from kpis.publicadores import texto_exclusion_licencia
from kpis.salida import conteos, titulo
from kpis.territorio import por_comunidad, por_municipio, por_provincia
from licencias import anadir_argumento_uso


def main() -> None:
    parser = argparse.ArgumentParser(description="Territorio GADM.")
    anadir_argumento_uso(parser)
    args = parser.parse_args()
    filtro = FiltroKpi(uso=args.uso)
    with get_session() as session:
        aviso = texto_exclusion_licencia(session, filtro)
        if aviso:
            print(aviso)
        titulo("Comunidad")
        conteos(por_comunidad(session, filtro))
        titulo("Provincia")
        conteos(por_provincia(session, filtro))
        titulo("Municipio (30 con más registros)")
        conteos(por_municipio(session, filtro))


if __name__ == "__main__":
    main()

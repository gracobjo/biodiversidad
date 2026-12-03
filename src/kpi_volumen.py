"""Volumen de registros. Desde la carpeta src:

    ..\\.venv\\Scripts\\python.exe kpi_volumen.py
"""

import argparse

from database import get_session
from kpis.filtros import FiltroKpi
from kpis.publicadores import texto_exclusion_licencia
from kpis.salida import conteos, titulo
from kpis.volumen import por_anio, por_mes, por_pais, por_pais_y_anio
from licencias import anadir_argumento_uso


def main() -> None:
    parser = argparse.ArgumentParser(description="Volumen de registros.")
    anadir_argumento_uso(parser)
    args = parser.parse_args()
    filtro = FiltroKpi(uso=args.uso)
    with get_session() as session:
        aviso = texto_exclusion_licencia(session, filtro)
        if aviso:
            print(aviso)
        titulo("Registros por país")
        conteos(por_pais(session, filtro))
        titulo("Registros por año")
        conteos(por_anio(session, filtro))
        titulo("Registros por mes")
        conteos(por_mes(session, filtro))
        titulo("País y año")
        for pais, anio, total in por_pais_y_anio(session, filtro):
            print(f"  {pais:<6} {anio or 'sin año':<8} {total:>6}")


if __name__ == "__main__":
    main()

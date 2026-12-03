"""Cobertura de campos. Desde la carpeta src:

    ..\\.venv\\Scripts\\python.exe kpi_cobertura.py
"""

import argparse

from database import get_session
from kpis.cobertura import cobertura_campos
from kpis.filtros import FiltroKpi
from kpis.publicadores import texto_exclusion_licencia
from kpis.salida import titulo
from licencias import anadir_argumento_uso


def main() -> None:
    parser = argparse.ArgumentParser(description="Cobertura de campos.")
    anadir_argumento_uso(parser)
    args = parser.parse_args()
    filtro = FiltroKpi(uso=args.uso)
    with get_session() as session:
        aviso = texto_exclusion_licencia(session, filtro)
        if aviso:
            print(aviso)
        titulo("Campos con valor")
        for campo in cobertura_campos(session, filtro):
            print(f"  {campo.campo:<32} {campo.con_valor:>5} / {campo.total:<5} {campo.porcentaje:>5} %")


if __name__ == "__main__":
    main()

"""Evidencia, vitalidad, sexo, fase vital e individuos. Desde la carpeta src:

    ..\\.venv\\Scripts\\python.exe kpi_evidencia.py
"""

import argparse

from database import get_session
from kpis.evidencia import individuos_declarados, por_evidencia, por_fase_vital, por_sexo, por_vitalidad
from kpis.filtros import FiltroKpi
from kpis.publicadores import texto_exclusion_licencia
from kpis.salida import conteos, titulo
from licencias import anadir_argumento_uso


def main() -> None:
    parser = argparse.ArgumentParser(description="Evidencia de los registros.")
    anadir_argumento_uso(parser)
    args = parser.parse_args()
    filtro = FiltroKpi(uso=args.uso)
    with get_session() as session:
        aviso = texto_exclusion_licencia(session, filtro)
        if aviso:
            print(aviso)
        titulo("Tipo de evidencia")
        conteos(por_evidencia(session, filtro))
        titulo("Vitalidad")
        conteos(por_vitalidad(session, filtro))
        titulo("Sexo")
        conteos(por_sexo(session, filtro))
        titulo("Fase vital")
        conteos(por_fase_vital(session, filtro))
        individuos = individuos_declarados(session, filtro)
        titulo("Individuos declarados")
        print(f"  Con dato: {individuos.registros_con_dato} de {individuos.registros_totales} ({individuos.porcentaje_con_dato} %)")
        print(f"  Suma de individual_count: {individuos.suma_de_individuos}")
        print(f"  Media cuando hay dato: {individuos.media_cuando_hay_dato}")


if __name__ == "__main__":
    main()

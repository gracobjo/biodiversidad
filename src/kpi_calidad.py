"""Foto, hábitat e incertidumbre. Desde la carpeta src:

    ..\\.venv\\Scripts\\python.exe kpi_calidad.py
"""

import argparse

from database import get_session
from kpis.calidad import bandas_incertidumbre, fotos_y_habitat
from kpis.filtros import FiltroKpi
from kpis.publicadores import texto_exclusion_licencia
from kpis.salida import titulo
from licencias import anadir_argumento_uso


def main() -> None:
    parser = argparse.ArgumentParser(description="Calidad de los registros.")
    anadir_argumento_uso(parser)
    args = parser.parse_args()
    filtro = FiltroKpi(uso=args.uso)
    with get_session() as session:
        aviso = texto_exclusion_licencia(session, filtro)
        if aviso:
            print(aviso)
        presencia = fotos_y_habitat(session, filtro)
        titulo("Fotografía y hábitat")
        print(f"  Con fotografía: {presencia.con_fotografia} de {presencia.total} ({presencia.porcentaje_fotografia} %)")
        print(f"  Con hábitat:    {presencia.con_habitat} de {presencia.total} ({presencia.porcentaje_habitat} %)")
        incertidumbre = bandas_incertidumbre(session, filtro)
        titulo("Incertidumbre de la coordenada")
        print(f"  Mediana: {incertidumbre.mediana_metros} m  ({incertidumbre.porcentaje_con_dato} % con dato)")
        for banda in incertidumbre.bandas:
            print(f"  {banda.banda:<22} {banda.total:>6}   {banda.porcentaje:>5} %")


if __name__ == "__main__":
    main()

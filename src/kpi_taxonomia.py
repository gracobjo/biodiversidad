"""Lobo, perro y catálogo. Desde la carpeta src:

    ..\\.venv\\Scripts\\python.exe kpi_taxonomia.py
"""

import argparse

from database import get_session
from kpis.filtros import FiltroKpi
from kpis.publicadores import texto_exclusion_licencia
from kpis.salida import titulo
from kpis.taxonomia import lobo_y_perro, por_taxon, sin_taxon_en_catalogo, taxones_sin_ocurrencias
from licencias import anadir_argumento_uso


def main() -> None:
    parser = argparse.ArgumentParser(description="Taxonomía de los registros.")
    anadir_argumento_uso(parser)
    args = parser.parse_args()
    filtro = FiltroKpi(uso=args.uso)
    with get_session() as session:
        aviso = texto_exclusion_licencia(session, filtro)
        if aviso:
            print(aviso)
        reparto = lobo_y_perro(session, filtro)
        titulo("Lobo, perro y resto")
        print(f"  Lobo silvestre:   {reparto.lobo_silvestre}")
        print(f"  Perro doméstico:  {reparto.perro_domestico} ({reparto.porcentaje_perro()} %)")
        print(f"  Otros:            {reparto.otros}")
        titulo("Registros por ficha")
        for ficha in por_taxon(session, filtro):
            print(f"  {ficha.total:>5}  {ficha.nombre}  ({ficha.taxon_key})")
        titulo("Sin taxón en el catálogo")
        print(f"  {sin_taxon_en_catalogo(session, filtro)} ocurrencias")
        titulo("Fichas sin ocurrencias")
        vacias = taxones_sin_ocurrencias(session)
        if vacias:
            for clave, nombre in vacias:
                print(f"  {clave}  {nombre}")
        else:
            print("  Ninguna")


if __name__ == "__main__":
    main()

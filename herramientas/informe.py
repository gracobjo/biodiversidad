"""Genera un informe HTML (y CSV de conjunto derivado si no hay DOI).

    uv run python -m herramientas.informe --especie "Lynx pardinus" --paises ES,PT --desde 2015 --hasta 2025 --comparar 2015-2019,2020-2025
    uv run python -m herramientas.informe --grupo Mammalia --paises ES --comunidad Galicia --desde 2024 --hasta 2024
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

_RAIZ = Path(__file__).resolve().parent.parent
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import truststore

truststore.inject_into_ssl()

from sqlalchemy import or_, select

from database import get_session
from gui.comun import intervalo, paises_seleccionados
from informes.generar import generar_informe
from kpis.publicadores import texto_exclusion_licencia
from licencias import anadir_argumento_uso
from kpis.filtros import FiltroKpi
from models import Taxon


def _parse_comparar(texto: str | None) -> tuple[tuple[int, int], tuple[int, int]] | None:
    if not texto:
        return None
    partes = [p.strip() for p in texto.split(",") if p.strip()]
    if len(partes) != 2:
        raise SystemExit("--comparar espera dos periodos: 2015-2019,2020-2025")
    periodos = []
    for parte in partes:
        if "-" not in parte:
            raise SystemExit(f"Periodo inválido: {parte}")
        a, b = parte.split("-", 1)
        periodos.append((int(a), int(b)))
    return (periodos[0], periodos[1])


def _resolver_taxon(session, nombre: str) -> Taxon | None:
    return session.scalar(
        select(Taxon).where(
            or_(
                Taxon.canonical_name == nombre,
                Taxon.scientific_name == nombre,
                Taxon.species == nombre,
                Taxon.class_name == nombre,
                Taxon.family == nombre,
            )
        )
    )


def _filtro_desde_args(session, args) -> tuple[FiltroKpi, str]:
    periodo = intervalo(args.desde, args.hasta)
    paises = paises_seleccionados(args.paises)
    comunidad = (args.comunidad or "").strip() or None
    if args.especie and args.grupo:
        raise SystemExit("Usa --especie o --grupo, no los dos.")
    if not args.especie and not args.grupo:
        raise SystemExit("Indica --especie o --grupo.")

    nombre = (args.especie or args.grupo).strip()
    taxon = _resolver_taxon(session, nombre)
    if args.especie:
        if taxon is None:
            from gbif_cliente import GbifCliente

            match = GbifCliente().match_especie(nombre)
            clave = match.get("usageKey")
            if not clave:
                raise SystemExit(f"No se resolvió la especie «{nombre}».")
            return (
                FiltroKpi(
                    paises=paises,
                    comunidad=comunidad,
                    taxon_key=int(clave),
                    anio_min=periodo["anio_min"],
                    anio_max=periodo["anio_max"],
                    fecha_desde=periodo["fecha_desde"],
                    fecha_hasta=periodo["fecha_hasta"],
                ),
                match.get("canonicalName") or nombre,
            )
        rank = (taxon.taxon_rank or "").upper()
        if rank in {"CLASS", "FAMILY", "ORDER", "PHYLUM", "KINGDOM"} and not args.especie:
            pass
        return (
            FiltroKpi(
                paises=paises,
                comunidad=comunidad,
                taxon_key=taxon.taxon_key,
                anio_min=periodo["anio_min"],
                anio_max=periodo["anio_max"],
                fecha_desde=periodo["fecha_desde"],
                fecha_hasta=periodo["fecha_hasta"],
            ),
            taxon.canonical_name or taxon.scientific_name,
        )

    # grupo
    if taxon is not None:
        rank = (taxon.taxon_rank or "").upper()
        if rank == "CLASS" or taxon.class_name == nombre:
            return (
                FiltroKpi(
                    paises=paises,
                    comunidad=comunidad,
                    clase=taxon.class_name or nombre,
                    anio_min=periodo["anio_min"],
                    anio_max=periodo["anio_max"],
                    fecha_desde=periodo["fecha_desde"],
                    fecha_hasta=periodo["fecha_hasta"],
                ),
                taxon.class_name or nombre,
            )
        if rank == "FAMILY" or taxon.family == nombre:
            return (
                FiltroKpi(
                    paises=paises,
                    comunidad=comunidad,
                    familia=taxon.family or nombre,
                    anio_min=periodo["anio_min"],
                    anio_max=periodo["anio_max"],
                    fecha_desde=periodo["fecha_desde"],
                    fecha_hasta=periodo["fecha_hasta"],
                ),
                taxon.family or nombre,
            )
    # Por defecto tratamos el grupo como clase (p. ej. Mammalia)
    return (
        FiltroKpi(
            paises=paises,
            comunidad=comunidad,
            clase=nombre,
            anio_min=periodo["anio_min"],
            anio_max=periodo["anio_max"],
            fecha_desde=periodo["fecha_desde"],
            fecha_hasta=periodo["fecha_hasta"],
        ),
        nombre,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera un informe HTML exportable.")
    parser.add_argument("--especie", default="", help="Nombre científico de una especie.")
    parser.add_argument("--grupo", default="", help="Clase o familia (p. ej. Mammalia).")
    parser.add_argument("--paises", default="ES,PT", help="Códigos ISO separados por comas.")
    parser.add_argument("--comunidad", default="", help="Nombre de comunidad/GADM nivel 1.")
    parser.add_argument("--desde", default="", help="Año o fecha de inicio.")
    parser.add_argument("--hasta", default="", help="Año o fecha de fin.")
    parser.add_argument(
        "--comparar",
        default="",
        help="Dos periodos: 2015-2019,2020-2025",
    )
    parser.add_argument("--salida", default="", help="Ruta del HTML (opcional).")
    anadir_argumento_uso(parser)
    args = parser.parse_args()

    comparar = _parse_comparar(args.comparar or None)
    with get_session() as session:
        filtro, titulo = _filtro_desde_args(session, args)
        filtro = replace(filtro, uso=args.uso)
        aviso = texto_exclusion_licencia(session, filtro)
        if aviso:
            print(aviso)
        destino = Path(args.salida) if args.salida else None
        resultado = generar_informe(
            session,
            filtro,
            titulo=f"Informe — {titulo}",
            destino=destino,
            comparar=comparar,
        )
    print(f"HTML: {resultado['html']} ({resultado['bytes']} bytes)")
    print(f"Registros: {resultado['registros']}")
    print(f"Fotos incrustadas: {resultado['fotos_incrustadas']} · enlazadas: {resultado['fotos_enlazadas']}")
    if resultado["citas_doi"]:
        for cita in resultado["citas_doi"]:
            print(f"Cita: {cita}")
    if resultado["csv"]:
        print(f"CSV derivado: {resultado['csv']}")
    if resultado["tiene_diversidad"]:
        print("Sección Diversidad: sí")


if __name__ == "__main__":
    main()

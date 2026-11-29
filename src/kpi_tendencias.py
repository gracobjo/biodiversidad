"""Tendencias normalizadas y fenología. Desde la raíz:

    uv run python src/kpi_tendencias.py --pais ES --clase Mammalia --desde 2015 --hasta 2024
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from database import get_session
from kpis.filtros import FiltroKpi
from kpis.tendencias import NOTA_ANIO_CURSO, por_tendencia


def _entero(texto: str | None) -> int | None:
    texto = (texto or "").strip()
    if not texto:
        return None
    return int(texto)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serie anual normalizada y fenología.")
    parser.add_argument("--pais", default="")
    parser.add_argument("--desde", default="")
    parser.add_argument("--hasta", default="")
    parser.add_argument("--comunidad", default="")
    parser.add_argument("--clase", default="")
    parser.add_argument("--especie", default="", help="Claves de taxón separadas por comas.")
    args = parser.parse_args()
    paises = tuple(parte.strip().upper() for parte in args.pais.split(",") if parte.strip()) or None
    claves = tuple(int(parte) for parte in args.especie.split(",") if parte.strip()) or None
    filtro = FiltroKpi(
        paises=paises,
        anio_min=_entero(args.desde),
        anio_max=_entero(args.hasta) or _entero(args.desde),
        comunidad=args.comunidad or None,
        clase=args.clase or None,
        taxon_keys=claves,
    )
    with get_session() as session:
        resultado = por_tendencia(session, filtro)
    for aviso in resultado.avisos:
        print(aviso)
    print(f"Clase: {resultado.clase or '—'}  esfuerzo: {resultado.fuente_esfuerzo}")
    if resultado.tendencia is not None:
        t = resultado.tendencia
        print(
            f"Tendencia: pendiente {t.pendiente:.6g}  p={t.p_valor:.4f}  "
            f"{t.tendencia}  (Theil-Sen y Mann-Kendall; {NOTA_ANIO_CURSO})"
        )
    print(f"{'Año':>6} {'brutos':>8} {'esfuerzo':>10} {'proporción':>12} {'celdas':>7}")
    for punto in resultado.serie:
        marca = "*" if punto.en_curso else " "
        prop = "—" if punto.proporcion is None else f"{punto.proporcion:.6g}"
        print(
            f"{punto.anio:6d}{marca} {punto.registros:8d} {punto.esfuerzo:10d} "
            f"{prop:>12} {punto.celdas_10km:7d}"
        )
    if resultado.mes_pico:
        print(f"Mes de máxima actividad: {resultado.mes_pico}")
    print(f"{'Mes':>4} {'brutos':>8} {'esfuerzo':>10} {'proporción':>12}")
    for fila in resultado.fenologia:
        prop = "—" if fila.proporcion is None else f"{fila.proporcion:.6g}"
        print(f"{fila.mes:4d} {fila.registros:8d} {fila.esfuerzo:10d} {prop:>12}")
    if resultado.muertos:
        print("DEAD por mes:")
        for fila in resultado.muertos:
            print(f"  {fila.mes:2d}: {fila.registros}")


if __name__ == "__main__":
    main()

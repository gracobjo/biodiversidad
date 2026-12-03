"""Diversidad por unidad espacial. Desde la raíz:

    uv run python src/kpi_diversidad.py --unidad provincia --pais ES --desde 2024 --hasta 2024 --comunidad Galicia --clase Mammalia
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from database import get_session
from kpis.diversidad import NOTA_REGISTROS, por_unidad, texto_chao
from kpis.filtros import FiltroKpi
from licencias import anadir_argumento_uso


def _entero(texto: str | None) -> int | None:
    texto = (texto or "").strip()
    if not texto:
        return None
    return int(texto)


def main() -> None:
    parser = argparse.ArgumentParser(description="Riqueza, índices y curva de acumulación.")
    parser.add_argument("--unidad", default="comunidad", choices=("comunidad", "provincia", "municipio", "cuadricula"))
    parser.add_argument("--pais", default="", help="Código ISO, o varios separados por comas. Vacío: todos.")
    parser.add_argument("--desde", default="")
    parser.add_argument("--hasta", default="")
    parser.add_argument("--comunidad", default="")
    parser.add_argument("--provincia", default="")
    parser.add_argument("--familia", default="")
    parser.add_argument("--clase", default="")
    parser.add_argument("--especies", default="", help="Claves de taxón separadas por comas. Es una lista a mano.")
    parser.add_argument("--separar-lobo", action="store_true")
    parser.add_argument(
        "--incluir-domesticas",
        action="store_true",
        help="Cuenta también las especies domésticas. Por defecto se excluyen.",
    )
    parser.add_argument("--excluir-graves", action="store_true")
    parser.add_argument("--excluir-duplicados", action="store_true")
    parser.add_argument("--solo-amenazadas", action="store_true")
    parser.add_argument("--umbral", type=float, default=0.01, help="Pendiente del último 10 % por debajo de la cual el muestreo es suficiente.")
    anadir_argumento_uso(parser)
    args = parser.parse_args()
    paises = tuple(parte.strip().upper() for parte in args.pais.split(",") if parte.strip()) or None
    claves = tuple(int(parte) for parte in args.especies.split(",") if parte.strip()) or None
    filtro = FiltroKpi(
        paises=paises,
        anio_min=_entero(args.desde),
        anio_max=_entero(args.hasta) or _entero(args.desde),
        comunidad=args.comunidad or None,
        provincia=args.provincia or None,
        familia=args.familia or None,
        clase=args.clase or None,
        taxon_keys=claves,
        separar_lobo_perro=args.separar_lobo,
        excluir_domesticas=not args.incluir_domesticas,
        excluir_graves=args.excluir_graves,
        excluir_duplicados=args.excluir_duplicados,
        solo_amenazadas=args.solo_amenazadas,
        uso=args.uso,
    )
    with get_session() as session:
        resultado = por_unidad(session, filtro, args.unidad, umbral=args.umbral)
    print(NOTA_REGISTROS)
    for aviso in resultado.avisos:
        if aviso != NOTA_REGISTROS:
            print(aviso)
    if resultado.linea_sin_unidad:
        print(resultado.linea_sin_unidad)
    if resultado.linea_fuera:
        print(resultado.linea_fuera)
    if not resultado.unidades:
        print("Sin unidades.")
        return
    print(f"{'Unidad':<28} {'Reg':>7} {'S':>5} {'Chao1':>24} {'H':>8} {'J':>8} {'Simpson':>8} {'1/D':>8}  Muestreo")
    for fila in resultado.unidades:
        chao = texto_chao(fila.chao1, fila.chao1_inf, fila.chao1_sup)
        print(
            f"{fila.unidad:<28} {fila.registros:7} {fila.riqueza:5} "
            f"{chao:>24} {_n(fila.shannon):>8} {_n(fila.pielou):>8} "
            f"{_n(fila.simpson):>8} {_n(fila.simpson_inverso):>8}  {fila.muestreo}"
            + ("" if fila.fiable else "  no fiables")
        )


def _n(valor: float | None) -> str:
    if valor is None:
        return "—"
    return f"{valor:.3f}"


if __name__ == "__main__":
    main()

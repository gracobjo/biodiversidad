"""EOO, AOO y celdas de 10 km. Desde la raíz:

    uv run python src/kpi_espacial.py --pais ES,PT --periodo-a 2015:2019 --periodo-b 2020:2025 --especie 2435261
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from database import get_session
from espacial import NOTA_UICN
from kpis.espacial import geojson_del_filtro, por_especie
from kpis.filtros import FiltroKpi
from licencias import anadir_argumento_uso


def _entero(texto: str | None) -> int | None:
    texto = (texto or "").strip()
    if not texto:
        return None
    return int(texto)


def _periodo(texto: str) -> tuple[int | None, int | None]:
    texto = (texto or "").strip()
    if not texto:
        return None, None
    if ":" not in texto:
        anio = int(texto)
        return anio, anio
    desde, hasta = texto.split(":", 1)
    return _entero(desde), _entero(hasta)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extensión y ocupación por especie.")
    parser.add_argument("--pais", default="", help="Código ISO, o varios separados por comas.")
    parser.add_argument("--desde", default="")
    parser.add_argument("--hasta", default="")
    parser.add_argument("--periodo-a", default="", help="Año o intervalo inicio:fin, por ejemplo 2015:2019.")
    parser.add_argument("--periodo-b", default="", help="Segundo periodo, por ejemplo 2020:2025.")
    parser.add_argument("--comunidad", default="")
    parser.add_argument("--provincia", default="")
    parser.add_argument("--familia", default="")
    parser.add_argument("--clase", default="")
    parser.add_argument("--especie", default="", help="Clave de taxón. Varias, separadas por comas.")
    parser.add_argument("--incluir-domesticas", action="store_true")
    parser.add_argument("--incluir-graves", action="store_true")
    parser.add_argument("--incluir-duplicados", action="store_true")
    parser.add_argument("--incluir-atipicas", action="store_true")
    parser.add_argument("--incluir-incertidumbre", action="store_true")
    parser.add_argument("--geojson", default="", help="Ruta donde guardar la cuadrícula de 10 km.")
    anadir_argumento_uso(parser)
    args = parser.parse_args()
    paises = tuple(parte.strip().upper() for parte in args.pais.split(",") if parte.strip()) or None
    claves = tuple(int(parte) for parte in args.especie.split(",") if parte.strip()) or None
    desde_a, hasta_a = _periodo(args.periodo_a)
    desde_b, hasta_b = _periodo(args.periodo_b)
    filtro = FiltroKpi(
        paises=paises,
        anio_min=_entero(args.desde),
        anio_max=_entero(args.hasta) or _entero(args.desde),
        comunidad=args.comunidad or None,
        provincia=args.provincia or None,
        familia=args.familia or None,
        clase=args.clase or None,
        taxon_keys=claves,
        excluir_domesticas=not args.incluir_domesticas,
        excluir_graves=not args.incluir_graves,
        excluir_duplicados=not args.incluir_duplicados,
        excluir_atipicas=not args.incluir_atipicas,
        excluir_incertidumbre=not args.incluir_incertidumbre,
        periodo_a_desde=desde_a,
        periodo_a_hasta=hasta_a,
        periodo_b_desde=desde_b,
        periodo_b_hasta=hasta_b,
        uso=args.uso,
    )
    with get_session() as session:
        resultado = por_especie(session, filtro)
        if args.geojson:
            destino = Path(args.geojson)
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(
                json.dumps(geojson_del_filtro(session, filtro), ensure_ascii=False),
                encoding="utf-8",
            )
            print(f"Cuadrícula guardada en {destino}")
    print(NOTA_UICN)
    for aviso in resultado.avisos:
        if aviso != NOTA_UICN:
            print(aviso)
    if not resultado.especies:
        print("Sin especies aceptadas.")
        return
    for especie in resultado.especies:
        marca = "" if all(medida.fiable for medida in especie.medidas) else "  no fiable"
        print(f"{especie.nombre}{marca}")
        for medida in especie.medidas:
            print(
                f"  {medida.etiqueta}: EOO {_n(medida.eoo_km2)} km²{_umbral(medida.umbral_10km_m)}  "
                f"AOO {_n(medida.aoo_km2)} km²{_umbral(medida.umbral_aoo_m)}  "
                f"celdas {medida.celdas_10km}{_umbral(medida.umbral_10km_m)}  "
                f"usados EOO {medida.usados}  usados AOO {medida.usados_aoo}  "
                f"excluidos {medida.exclusiones.total}  "
                f"B {medida.referencia or '—'}"
            )
            exclusiones = medida.exclusiones
            sensibles = exclusiones.generalizadas + exclusiones.generalizadas_aoo
            print(
                "    "
                f"domésticas {exclusiones.domesticas}  graves {exclusiones.graves}  "
                f"duplicados {exclusiones.duplicados}  atípicas {exclusiones.atipicas}  "
                f"{sensibles} con coordenadas generalizadas por ser especie sensible  "
                f"incertidumbre alta {exclusiones.alta}"
                + (f"  solo AOO {exclusiones.alta_aoo}" if exclusiones.alta_aoo else "")
            )
        if len(especie.medidas) > 1:
            print(
                "  variación: "
                f"EOO {_p(especie.variacion_eoo)}  AOO {_p(especie.variacion_aoo)}  "
                f"celdas {_p(especie.variacion_celdas)}"
            )


def _umbral(metros: float | None) -> str:
    if metros is None:
        return ""
    return f" (umbral {metros:.0f} m)"


def _n(valor: float | None) -> str:
    if valor is None:
        return "—"
    return f"{valor:.1f}"


def _p(valor: float | None) -> str:
    if valor is None:
        return "—"
    return f"{valor:+.1f} %"


if __name__ == "__main__":
    main()

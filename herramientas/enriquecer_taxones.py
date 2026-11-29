"""Pide a GBIF la categoría UICN global y los nombres comunes de las especies ya guardadas.

Solo entran rango SPECIES y estado ACCEPTED, o sin estado. Un sinónimo o una
subespecie no genera llamadas: hereda la categoría de su especie. Salta los
enriquecidos hace menos de 30 días. `--forzar` los vuelve a pedir.

    uv run python -m herramientas.enriquecer_taxones
    uv run python -m herramientas.enriquecer_taxones --forzar
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

_RAIZ = Path(__file__).resolve().parent.parent
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import requests
import truststore

from database import get_session
from gbif_cliente import ClienteGbif
from repository import BiodiversidadRepository

truststore.inject_into_ssl()


def enriquecer(forzar: bool = False) -> dict[str, int | float]:
    """Una especie por transacción. Un fallo HTTP no borra lo ya guardado."""
    cliente = ClienteGbif()
    inicio = time.perf_counter()
    with get_session() as session:
        claves = BiodiversidadRepository(session).listar_claves_a_enriquecer()
    hechos = saltados = fallidos = 0
    for clave in claves:
        try:
            with get_session() as session:
                if BiodiversidadRepository(session).enriquecer_taxon(clave, cliente, forzar=forzar):
                    hechos += 1
                else:
                    saltados += 1
        except requests.RequestException:
            fallidos += 1
    return {
        "enriquecidos": hechos,
        "saltados": saltados,
        "fallidos": fallidos,
        "llamadas": cliente.llamadas,
        "segundos": round(time.perf_counter() - inicio, 1),
    }


def recalcular_nombres() -> int:
    """Aplica la regla del nombre español sobre nombres_vernaculos, sin llamar a GBIF."""
    with get_session() as session:
        return BiodiversidadRepository(session).recalcular_nombres_comunes()


def main() -> None:
    parser = argparse.ArgumentParser(description="Enriquece los taxones guardados con UICN y nombres comunes.")
    parser.add_argument("--forzar", action="store_true", help="Vuelve a pedir los enriquecidos hace menos de 30 días.")
    parser.add_argument(
        "--recalcular-nombres",
        action="store_true",
        help="Vuelve a elegir nombre_comun_es con los vernáculos ya guardados, sin llamar a GBIF.",
    )
    args = parser.parse_args()
    if args.recalcular_nombres:
        print(f"Nombres recalculados: {recalcular_nombres()}.")
        return
    resumen = enriquecer(forzar=args.forzar)
    print(
        f"Enriquecidos: {resumen['enriquecidos']}. "
        f"Saltados: {resumen['saltados']}. "
        f"Fallidos: {resumen['fallidos']}. "
        f"Llamadas HTTP: {resumen['llamadas']}. "
        f"Tiempo: {resumen['segundos']} s."
    )


if __name__ == "__main__":
    main()

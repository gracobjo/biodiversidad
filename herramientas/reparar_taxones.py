"""Crea los taxones que faltan y rellena taxon_key, species_key y canonical_name.

Recorre las ocurrencias con alguna de las dos claves vacía, inserta la ficha mínima
que sale de raw_json y rellena las claves. También rellena el canonical_name vacío
de las fichas que ya existen, desde el raw_json de sus ocurrencias, sin pisar
un nombre que ya esté. Se puede ejecutar más de una vez.
Por defecto aplica antes la migración 002.

Desde la raíz del proyecto::

    uv run python -m herramientas.reparar_taxones
    uv run python -m herramientas.reparar_taxones --simular
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

_RAIZ = Path(__file__).resolve().parent.parent
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from models import Ocurrencia, Taxon
from repository import BiodiversidadRepository, claves_taxon_y_especie


def _migracion():
    ruta = _RAIZ / "migraciones" / "002_species_key.py"
    spec = importlib.util.spec_from_file_location("migracion_species_key", ruta)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se encuentra {ruta}")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _json(valor: Any) -> dict | None:
    if isinstance(valor, str):
        try:
            valor = json.loads(valor)
        except json.JSONDecodeError:
            return None
    return valor if isinstance(valor, dict) else None


def _nulos(session: Session) -> tuple[int, int]:
    taxon = session.scalar(select(func.count()).select_from(Ocurrencia).where(Ocurrencia.taxon_key.is_(None))) or 0
    especie = session.scalar(select(func.count()).select_from(Ocurrencia).where(Ocurrencia.species_key.is_(None))) or 0
    return int(taxon), int(especie)


def reparar(session: Session | None = None, simular: bool = False, tamano: int = 1000, migrar: bool = True) -> dict[str, int | bool]:
    """Devuelve los NULL de antes y de después, y cuántos taxones crea. Con simular no escribe."""
    if session is None:
        from database import get_engine, get_session

        if migrar and not simular:
            _migracion().aplicar(get_engine())
        with get_session() as propia:
            return _reparar(propia, simular, tamano)
    if migrar and not simular:
        _migracion().aplicar(session.get_bind())
    return _reparar(session, simular, tamano)


def _reparar(session: Session, simular: bool, tamano: int) -> dict[str, int | bool]:
    antes_taxon, antes_especie = _nulos(session)
    repo = BiodiversidadRepository(session)
    previsto = repo.rellenar_canonical_vacios(simular=True, tamano=tamano)
    consulta = select(Ocurrencia).where(or_(Ocurrencia.taxon_key.is_(None), Ocurrencia.species_key.is_(None)))
    pendientes = list(session.scalars(consulta).all())
    registros = [crudo for fila in pendientes if (crudo := _json(fila.raw_json))]
    if simular:
        propuestas: set[int] = set()
        for registro in registros:
            taxon, especie = claves_taxon_y_especie(registro)
            if taxon is not None:
                propuestas.add(taxon)
            if especie is not None:
                propuestas.add(especie)
        ya: set[int] = set()
        if propuestas:
            ya = set(session.scalars(select(Taxon.taxon_key).where(Taxon.taxon_key.in_(propuestas))).all())
        despues_taxon, despues_especie = antes_taxon, antes_especie
        for fila, registro in ((fila, _json(fila.raw_json)) for fila in pendientes):
            if not registro:
                continue
            taxon, especie = claves_taxon_y_especie(registro)
            if fila.taxon_key is None and taxon is not None:
                despues_taxon -= 1
            if fila.species_key is None and especie is not None:
                despues_especie -= 1
        return _resumen(
            antes_taxon,
            antes_especie,
            despues_taxon,
            despues_especie,
            len(propuestas - ya),
            True,
            previsto,
        )

    creados = 0
    for inicio in range(0, len(pendientes), tamano):
        lote = pendientes[inicio : inicio + tamano]
        crudos = [crudo for fila in lote if (crudo := _json(fila.raw_json))]
        creados += repo.upsert_taxones_desde_ocurrencias(crudos)
        session.flush()
        for fila in lote:
            registro = _json(fila.raw_json)
            if not registro:
                continue
            taxon, especie = claves_taxon_y_especie(registro)
            if fila.taxon_key is None and taxon is not None:
                fila.taxon_key = taxon
            if fila.species_key is None and especie is not None:
                fila.species_key = especie
        session.flush()
    despues_taxon, despues_especie = _nulos(session)
    canonical = repo.rellenar_canonical_vacios(simular=False, tamano=tamano)
    canonical["antes"] = int(previsto["antes"])
    return _resumen(antes_taxon, antes_especie, despues_taxon, despues_especie, creados, False, canonical)


def _resumen(
    antes_taxon: int,
    antes_especie: int,
    despues_taxon: int,
    despues_especie: int,
    creados: int,
    simulado: bool,
    canonical: dict[str, int],
) -> dict[str, int | bool]:
    return {
        "antes_taxon_null": antes_taxon,
        "antes_species_null": antes_especie,
        "despues_taxon_null": despues_taxon,
        "despues_species_null": despues_especie,
        "taxones_creados": creados,
        "simulado": simulado,
        "antes_canonical_vacio": canonical["antes"],
        "despues_canonical_vacio": canonical["despues"],
        "canonical_rellenados": canonical["rellenados"],
    }


def _imprimir(resultado: dict[str, int | bool]) -> None:
    modo = "Simulación, no se ha escrito nada." if resultado["simulado"] else "Reparación escrita."
    print(modo)
    print(f"taxon_key NULL: {resultado['antes_taxon_null']} -> {resultado['despues_taxon_null']}")
    print(f"species_key NULL: {resultado['antes_species_null']} -> {resultado['despues_species_null']}")
    print(f"Taxones creados: {resultado['taxones_creados']}")
    print(
        f"canonical_name vacío: {resultado['antes_canonical_vacio']} -> {resultado['despues_canonical_vacio']}"
    )
    print(f"canonical_name rellenados: {resultado['canonical_rellenados']}")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Rellena taxon_key, species_key y los canonical_name vacíos desde raw_json."
    )
    parser.add_argument("--simular", action="store_true", help="Muestra el resumen sin escribir.")
    args = parser.parse_args()
    _imprimir(reparar(simular=args.simular))


if __name__ == "__main__":
    main()

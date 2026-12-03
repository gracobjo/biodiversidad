"""Añade ocurrencias.licencia (código corto) y la rellena desde raw_json.

El texto original de GBIF no se copia: sigue en raw_json.license.
Se puede ejecutar más de una vez. La segunda pasada no cambia filas ya rellenas.

    uv run python -m herramientas.migrar
"""

from __future__ import annotations

import json

LOTE = 500


def _como_dict(crudo):
    if isinstance(crudo, str):
        try:
            crudo = json.loads(crudo)
        except json.JSONDecodeError:
            return None
    return crudo if isinstance(crudo, dict) else None


def aplicar(motor=None) -> int:
    """Crea la columna si falta y rellena donde licencia es NULL. Devuelve cuántas rellena."""
    from sqlalchemy import inspect, text

    from database import get_engine
    from licencias import licencia_de_raw

    motor = motor or get_engine()
    inspector = inspect(motor)
    if "ocurrencias" not in inspector.get_table_names():
        return 0
    columnas = {columna["name"] for columna in inspector.get_columns("ocurrencias")}
    if "licencia" not in columnas:
        tipo = "VARCHAR(20)" if motor.dialect.name == "mysql" else "TEXT"
        with motor.begin() as conexion:
            conexion.execute(text(f"ALTER TABLE ocurrencias ADD COLUMN licencia {tipo}"))
    indices = {idx["name"] for idx in inspect(motor).get_indexes("ocurrencias")}
    if "idx_occ_licencia" not in indices:
        with motor.begin() as conexion:
            conexion.execute(text("CREATE INDEX idx_occ_licencia ON ocurrencias (licencia)"))

    rellenadas = 0
    while True:
        with motor.begin() as conexion:
            filas = conexion.execute(
                text(
                    "SELECT occurrence_key, raw_json FROM ocurrencias "
                    "WHERE licencia IS NULL LIMIT :lote"
                ),
                {"lote": LOTE},
            ).all()
            if not filas:
                break
            for clave, crudo in filas:
                codigo = licencia_de_raw(_como_dict(crudo))
                conexion.execute(
                    text(
                        "UPDATE ocurrencias SET licencia = :licencia "
                        "WHERE occurrence_key = :clave AND licencia IS NULL"
                    ),
                    {"licencia": codigo, "clave": clave},
                )
                rellenadas += 1
            print(f"Licencias rellenadas: {rellenadas}", flush=True)
    return rellenadas


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    print(f"Filas con licencia rellenada: {aplicar()}")

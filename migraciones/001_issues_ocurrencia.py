"""Añade ocurrencias.issues y la rellena desde raw_json. Se puede ejecutar más de una vez.

Desde la raíz del proyecto:

    uv run python migraciones/001_issues_ocurrencia.py
"""

from __future__ import annotations

import json


def aplicar(motor=None) -> int:
    """Crea la columna si falta y rellena las filas cuyo issues aún está vacío. Devuelve cuántas ha rellenado."""
    from sqlalchemy import inspect, text

    from database import get_engine
    from kpis.catalogo_issues import unir_codigos

    motor = motor or get_engine()
    inspector = inspect(motor)
    if "ocurrencias" not in inspector.get_table_names():
        return 0
    columnas = {columna["name"] for columna in inspector.get_columns("ocurrencias")}
    with motor.begin() as conexion:
        if "issues" not in columnas:
            conexion.execute(text("ALTER TABLE ocurrencias ADD COLUMN issues TEXT"))
        filas = conexion.execute(
            text("SELECT occurrence_key, raw_json FROM ocurrencias WHERE issues IS NULL AND raw_json IS NOT NULL")
        ).all()
        rellenadas = 0
        for clave, crudo in filas:
            if isinstance(crudo, str):
                try:
                    crudo = json.loads(crudo)
                except json.JSONDecodeError:
                    continue
            texto = unir_codigos(crudo if isinstance(crudo, dict) else None)
            if not texto:
                continue
            conexion.execute(
                text("UPDATE ocurrencias SET issues = :issues WHERE occurrence_key = :clave"),
                {"issues": texto, "clave": clave},
            )
            rellenadas += 1
    return rellenadas


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    print(f"Filas con issues rellenados: {aplicar()}")

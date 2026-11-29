"""Amplía ingestas (historial, trozos, DOI) y añade ocurrencias.retirado_en.

Nota: la migración 007 ya existe (esfuerzo ámbito). Esta es la 008 de la Fase 8.

Desde la raíz:

    uv run python -m herramientas.migrar
"""

from __future__ import annotations


def aplicar(motor=None) -> int:
    """Añade columnas nuevas. Devuelve cuántos cambios aplica (0 si ya estaban)."""
    from sqlalchemy import inspect, text

    from database import get_engine

    motor = motor or get_engine()
    tocados = 0
    tablas = set(inspect(motor).get_table_names())
    if "ingestas" in tablas:
        cols = {c["name"] for c in inspect(motor).get_columns("ingestas")}
        nuevas = [
            ("nuevos", "INT NULL" if motor.dialect.name == "mysql" else "INTEGER"),
            ("actualizados", "INT NULL" if motor.dialect.name == "mysql" else "INTEGER"),
            ("mensaje_error", "TEXT NULL" if motor.dialect.name != "mysql" else "TEXT NULL"),
            ("metodo", "VARCHAR(20) NULL" if motor.dialect.name == "mysql" else "TEXT"),
            ("doi", "VARCHAR(120) NULL" if motor.dialect.name == "mysql" else "TEXT"),
            ("trozos", "JSON NULL" if motor.dialect.name == "mysql" else "TEXT"),
        ]
        for nombre, tipo in nuevas:
            if nombre in cols:
                continue
            with motor.begin() as conexion:
                conexion.execute(text(f"ALTER TABLE ingestas ADD COLUMN {nombre} {tipo}"))
            tocados += 1
    if "ocurrencias" in tablas:
        cols = {c["name"] for c in inspect(motor).get_columns("ocurrencias")}
        if "retirado_en" not in cols:
            tipo = "DATETIME NULL" if motor.dialect.name == "mysql" else "TEXT"
            with motor.begin() as conexion:
                conexion.execute(text(f"ALTER TABLE ocurrencias ADD COLUMN retirado_en {tipo}"))
            tocados += 1
    return 1 if tocados else 0

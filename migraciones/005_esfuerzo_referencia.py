"""Crea la tabla esfuerzo_referencia. Se puede ejecutar más de una vez.

Desde la raíz del proyecto:

    uv run python -m herramientas.migrar
"""

from __future__ import annotations


def aplicar(motor=None) -> int:
    """Crea esfuerzo_referencia si falta. Devuelve 1 cuando la crea y 0 si ya estaba."""
    from sqlalchemy import inspect, text

    from database import get_engine

    motor = motor or get_engine()
    if "esfuerzo_referencia" in inspect(motor).get_table_names():
        return 0
    if motor.dialect.name == "mysql":
        ddl = (
            "CREATE TABLE esfuerzo_referencia ("
            "clase VARCHAR(100) NOT NULL, "
            "pais CHAR(2) NOT NULL, "
            "anio INT NOT NULL, "
            "mes INT NOT NULL, "
            "total INT NOT NULL, "
            "consultado_en DATETIME NOT NULL, "
            "PRIMARY KEY (clase, pais, anio, mes), "
            "INDEX idx_esfuerzo_clase_pais (clase, pais)"
            ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
        )
    else:
        ddl = (
            "CREATE TABLE esfuerzo_referencia ("
            "clase TEXT NOT NULL, "
            "pais TEXT NOT NULL, "
            "anio INTEGER NOT NULL, "
            "mes INTEGER NOT NULL, "
            "total INTEGER NOT NULL, "
            "consultado_en TEXT NOT NULL, "
            "PRIMARY KEY (clase, pais, anio, mes)"
            ")"
        )
    with motor.begin() as conexion:
        conexion.execute(text(ddl))
        if motor.dialect.name != "mysql":
            conexion.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_esfuerzo_clase_pais "
                    "ON esfuerzo_referencia (clase, pais)"
                )
            )
    return 1

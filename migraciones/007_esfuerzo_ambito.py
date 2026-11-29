"""Añade ambito a esfuerzo_referencia (completo vs peninsula). Se puede ejecutar más de una vez.

Desde la raíz:

    uv run python -m herramientas.migrar
"""

from __future__ import annotations


def aplicar(motor=None) -> int:
    """Añade la columna ambito a la clave. Devuelve 1 si cambia algo y 0 si ya estaba."""
    from sqlalchemy import inspect, text

    from database import get_engine

    motor = motor or get_engine()
    if "esfuerzo_referencia" not in inspect(motor).get_table_names():
        return 0
    columnas = {col["name"] for col in inspect(motor).get_columns("esfuerzo_referencia")}
    if "ambito" in columnas:
        return 0
    if motor.dialect.name == "mysql":
        with motor.begin() as conexion:
            conexion.execute(
                text(
                    "ALTER TABLE esfuerzo_referencia "
                    "ADD COLUMN ambito VARCHAR(20) NOT NULL DEFAULT 'completo' AFTER gadm_gid"
                )
            )
            conexion.execute(text("ALTER TABLE esfuerzo_referencia DROP PRIMARY KEY"))
            conexion.execute(
                text(
                    "ALTER TABLE esfuerzo_referencia "
                    "ADD PRIMARY KEY (clase, pais, gadm_gid, ambito, anio, mes)"
                )
            )
        return 1
    with motor.begin() as conexion:
        conexion.execute(text("ALTER TABLE esfuerzo_referencia RENAME TO esfuerzo_referencia_old"))
        conexion.execute(
            text(
                "CREATE TABLE esfuerzo_referencia ("
                "clase TEXT NOT NULL, "
                "pais TEXT NOT NULL, "
                "gadm_gid TEXT NOT NULL DEFAULT '', "
                "ambito TEXT NOT NULL DEFAULT 'completo', "
                "anio INTEGER NOT NULL, "
                "mes INTEGER NOT NULL, "
                "total INTEGER NOT NULL, "
                "consultado_en TEXT NOT NULL, "
                "PRIMARY KEY (clase, pais, gadm_gid, ambito, anio, mes)"
                ")"
            )
        )
        conexion.execute(
            text(
                "INSERT INTO esfuerzo_referencia "
                "(clase, pais, gadm_gid, ambito, anio, mes, total, consultado_en) "
                "SELECT clase, pais, gadm_gid, 'completo', anio, mes, total, consultado_en "
                "FROM esfuerzo_referencia_old"
            )
        )
        conexion.execute(text("DROP TABLE esfuerzo_referencia_old"))
        conexion.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_esfuerzo_clase_pais "
                "ON esfuerzo_referencia (clase, pais)"
            )
        )
    return 1

"""Crea la tabla ingestas. Se puede ejecutar más de una vez.

Desde la raíz del proyecto:

    uv run python -m herramientas.migrar
"""

from __future__ import annotations


def aplicar(motor=None) -> int:
    """Crea ingestas si falta. Devuelve 1 cuando la crea y 0 si ya estaba."""
    from sqlalchemy import inspect, text

    from database import get_engine

    motor = motor or get_engine()
    if "ingestas" in inspect(motor).get_table_names():
        return 0
    if motor.dialect.name == "mysql":
        ddl = (
            "CREATE TABLE ingestas ("
            "id INT AUTO_INCREMENT PRIMARY KEY, "
            "taxon_key INT NOT NULL, "
            "filtros JSON NOT NULL, "
            "total_gbif INT NOT NULL, "
            "descargados INT NOT NULL, "
            "inicio DATETIME NOT NULL, "
            "fin DATETIME NULL, "
            "estado VARCHAR(20) NOT NULL, "
            "INDEX idx_ingesta_taxon (taxon_key)"
            ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
        )
    else:
        ddl = (
            "CREATE TABLE ingestas ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "taxon_key INTEGER NOT NULL, "
            "filtros TEXT NOT NULL, "
            "total_gbif INTEGER NOT NULL, "
            "descargados INTEGER NOT NULL, "
            "inicio TEXT NOT NULL, "
            "fin TEXT, "
            "estado TEXT NOT NULL"
            ")"
        )
    with motor.begin() as conexion:
        conexion.execute(text(ddl))
        if motor.dialect.name != "mysql":
            conexion.execute(text("CREATE INDEX IF NOT EXISTS idx_ingesta_taxon ON ingestas (taxon_key)"))
    return 1

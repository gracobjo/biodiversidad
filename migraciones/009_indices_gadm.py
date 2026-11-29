"""Índices GADM para el catálogo web y filtros territoriales.

    uv run python -m herramientas.migrar
"""

from __future__ import annotations


def aplicar(motor=None) -> int:
    """Crea (comunidad_gadm, provincia_gadm) y municipio_gadm. Devuelve cuántos aplica."""
    from sqlalchemy import inspect, text

    from database import get_engine

    motor = motor or get_engine()
    if "ocurrencias" not in set(inspect(motor).get_table_names()):
        return 0
    indices = {idx["name"] for idx in inspect(motor).get_indexes("ocurrencias")}
    tocados = 0
    ddl = []
    if "idx_ocurrencias_comunidad_provincia" not in indices:
        ddl.append(
            "CREATE INDEX idx_ocurrencias_comunidad_provincia "
            "ON ocurrencias (comunidad_gadm, provincia_gadm)"
        )
    if "idx_ocurrencias_municipio_gadm" not in indices:
        ddl.append("CREATE INDEX idx_ocurrencias_municipio_gadm ON ocurrencias (municipio_gadm)")
    for sentencia in ddl:
        with motor.begin() as conexion:
            conexion.execute(text(sentencia))
        tocados += 1
    return tocados

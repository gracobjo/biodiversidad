"""Longitud de una lista dentro de raw_json, en el dialecto de la sesión.

MySQL usa JSON_LENGTH. SQLite no tiene esa función: la equivalente es
json_array_length. El resultado es el mismo para un array JSON.
"""

from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session


def longitud_de_lista(session: Session, columna, ruta: str):
    """Expresión SQL: cuántos elementos tiene el array que hay en `ruta`."""
    if session.get_bind().dialect.name == "sqlite":
        return func.json_array_length(columna, ruta)
    return func.json_length(func.json_extract(columna, ruta))

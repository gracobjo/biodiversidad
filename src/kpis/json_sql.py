"""Longitud de una lista dentro de raw_json, en el dialecto de la sesión.

MySQL usa JSON_LENGTH. SQLite no tiene esa función: la equivalente es
json_array_length. El resultado es el mismo para un array JSON.
"""

from __future__ import annotations

from repository import longitud_de_lista

__all__ = ["longitud_de_lista"]

"""Crea las tablas del ORM en la base de `DB_URL`.

Las columnas, claves e índices de `src/models.py` coinciden con
`docs/schema_gbif_sqlite.sql`. El SQL añade comprobaciones de longitud y
escribe los tipos como TEXT o REAL; `create_all` usa los tipos del ORM
(`CHAR`, `Numeric`, `JSON`). Un archivo creado con el SQL se lee con el ORM,
y al revés, porque los nombres de columna son los mismos. No hace falta
copiar un SQLite antiguo a otro esquema.

Uso, desde la raíz del proyecto::

    uv run python -m herramientas.crear_bd
"""

from __future__ import annotations

import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parent.parent
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from database import get_engine
from models import Base


def crear() -> str:
    """Crea las tablas si no existen y devuelve la URL, sin contraseña."""
    motor = get_engine()
    Base.metadata.create_all(motor)
    return motor.url.render_as_string(hide_password=True)


def main() -> None:
    print(f"Tablas listas en {crear()}")


if __name__ == "__main__":
    main()

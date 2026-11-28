"""Rutas del SQLite que se creaba con sqlite3. Obsoleto: el motor único está en database.py."""

from __future__ import annotations

import warnings
from pathlib import Path

warnings.warn(
    "db_sqlite_config está obsoleto. La conexión sale de DB_URL en db_config.py.",
    DeprecationWarning,
    stacklevel=2,
)

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
RUTA_DB_SQLITE = RAIZ_PROYECTO / "datos" / "gbif_biodiversidad.sqlite"
RUTA_SCHEMA_SQLITE = RAIZ_PROYECTO / "docs" / "schema_gbif_sqlite.sql"
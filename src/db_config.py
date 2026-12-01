"""Lee la conexión desde `.env`, en la raíz del proyecto.

`DB_URL` manda si está definida. Dos ejemplos::

    DB_URL=mysql+mysqlconnector://root:clave@localhost:3306/gbif_biodiversidad?charset=utf8mb4
    DB_URL=sqlite:///datos/gbif_biodiversidad.sqlite

Si no hay `DB_URL`, la URL de MySQL se construye con `DB_HOST`, `DB_PORT`,
`DB_USER`, `DB_PASSWORD` y `DB_NAME`. Si tampoco hay ninguna de ellas, se usa
SQLite en `datos/gbif_biodiversidad.sqlite`. Una ruta SQLite relativa se resuelve
desde la raíz del proyecto, no desde el directorio de trabajo.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy.engine.url import make_url

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SQLITE_POR_DEFECTO = "sqlite:///datos/gbif_biodiversidad.sqlite"

DB_CONFIG: dict[str, str | int] = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "gbif_biodiversidad"),
}


def url_mysql(config: dict | None = None) -> str:
    """URL de MySQL a partir de las piezas. La contraseña se cita."""
    origen = config or {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "database": os.getenv("DB_NAME", "gbif_biodiversidad"),
    }
    usuario = quote_plus(str(origen["user"]))
    password = quote_plus(str(origen["password"]))
    host = origen.get("host", "localhost")
    port = origen.get("port", 3306)
    database = origen["database"]
    return f"mysql+mysqlconnector://{usuario}:{password}@{host}:{port}/{database}?charset=utf8mb4"


def _resolver_sqlite(url: str) -> str:
    if ":memory:" in url:
        return url
    destino = make_url(url).database
    if not destino:
        return url
    ruta = Path(destino)
    if not ruta.is_absolute():
        ruta = (BASE_DIR / ruta).resolve()
    return f"sqlite:///{ruta.as_posix()}"


def url_base_datos() -> str:
    """`DB_URL` si existe; si no, la URL de MySQL construida con las piezas."""
    explicita = os.getenv("DB_URL", "").strip()
    if not explicita:
        piezas_mysql = ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME")
        if not any(os.getenv(clave, "").strip() for clave in piezas_mysql):
            return _resolver_sqlite(SQLITE_POR_DEFECTO)
        return url_mysql()
    if explicita.startswith("sqlite:"):
        return _resolver_sqlite(explicita)
    return explicita

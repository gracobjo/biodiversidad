from __future__ import annotations
import os
from pathlib import Path
from sqlalchemy import Engine, create_engine, inspect, text
import models

Base = models.Base

PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data"
DEFAULT_DATABASE_PATH = DATA_DIR / "tarea2tkinter.sqlite"


def build_engine(database_url: str | None = None) -> Engine:
    """Crea el motor local; se puede cambiar la URL con TAREA2TK_DB_URL."""
    url = database_url or os.getenv("TAREA2TK_DB_URL")
    if not url:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{DEFAULT_DATABASE_PATH.as_posix()}"
    options = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite:") else {}
    return create_engine(url, echo=False, **options)


def initialize_database(engine: Engine) -> None:
    """Crea el esquema inicial y añade review_status a bases anteriores."""
    Base.metadata.create_all(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("occurrences")}
    if "review_status" not in columns:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE occurrences "
                    "ADD COLUMN review_status VARCHAR(20) NOT NULL DEFAULT 'pending'"
                )
            )

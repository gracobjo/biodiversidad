"""Añade ocurrencias.species_key y la rellena desde raw_json. Se puede ejecutar más de una vez.

Desde la raíz del proyecto:

    uv run python migraciones/002_species_key.py

Solo escribe un speciesKey que ya exista en taxones. Las claves que falten las crea
herramientas/reparar_taxones.py, que también rellena taxon_key.
"""

from __future__ import annotations

import json


def _entero(valor) -> int | None:
    if valor is None or valor == "":
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def aplicar(motor=None) -> int:
    """Crea la columna, el índice y la clave ajena si faltan, y rellena species_key. Devuelve cuántas filas ha rellenado."""
    from sqlalchemy import inspect, text

    from database import get_engine

    motor = motor or get_engine()
    inspector = inspect(motor)
    if "ocurrencias" not in inspector.get_table_names():
        return 0
    dialecto = motor.dialect.name
    columnas = {columna["name"] for columna in inspector.get_columns("ocurrencias")}
    indices = {indice["name"] for indice in inspector.get_indexes("ocurrencias")}
    ajenas = {clave.get("name") for clave in inspector.get_foreign_keys("ocurrencias")}
    with motor.begin() as conexion:
        if "species_key" not in columnas:
            if dialecto == "sqlite":
                conexion.execute(
                    text(
                        "ALTER TABLE ocurrencias ADD COLUMN species_key INTEGER "
                        "CONSTRAINT fk_occ_species REFERENCES taxones(taxon_key) "
                        "ON DELETE SET NULL ON UPDATE CASCADE"
                    )
                )
            else:
                conexion.execute(text("ALTER TABLE ocurrencias ADD COLUMN species_key INT NULL"))
        if "idx_occ_species" not in indices:
            conexion.execute(text("CREATE INDEX idx_occ_species ON ocurrencias (species_key)"))
        if dialecto != "sqlite" and "fk_occ_species" not in ajenas:
            conexion.execute(
                text(
                    "ALTER TABLE ocurrencias ADD CONSTRAINT fk_occ_species "
                    "FOREIGN KEY (species_key) REFERENCES taxones (taxon_key) "
                    "ON DELETE SET NULL ON UPDATE CASCADE"
                )
            )
        if "taxones" not in inspector.get_table_names():
            return 0
        conocidas = {int(clave) for (clave,) in conexion.execute(text("SELECT taxon_key FROM taxones")).all()}
        filas = conexion.execute(
            text("SELECT occurrence_key, raw_json FROM ocurrencias WHERE species_key IS NULL AND raw_json IS NOT NULL")
        ).all()
        rellenadas = 0
        for clave, crudo in filas:
            if isinstance(crudo, str):
                try:
                    crudo = json.loads(crudo)
                except json.JSONDecodeError:
                    continue
            if not isinstance(crudo, dict):
                continue
            especie = _entero(crudo.get("speciesKey"))
            if especie is None or especie not in conocidas:
                continue
            conexion.execute(
                text("UPDATE ocurrencias SET species_key = :especie WHERE occurrence_key = :clave"),
                {"especie": especie, "clave": clave},
            )
            rellenadas += 1
    return rellenadas


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    print(f"Filas con species_key rellenado: {aplicar()}")

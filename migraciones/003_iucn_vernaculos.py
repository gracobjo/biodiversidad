"""Añade la categoría UICN, el nombre común y la tabla de vernáculos. Se puede repetir.

Desde la raíz del proyecto:

    uv run python migraciones/003_iucn_vernaculos.py
"""

from __future__ import annotations


def aplicar(motor=None) -> int:
    """Crea las columnas y la tabla si faltan. No llama a GBIF. Devuelve cuántos objetos ha creado."""
    from sqlalchemy import inspect, text

    from database import get_engine

    motor = motor or get_engine()
    inspector = inspect(motor)
    if "taxones" not in inspector.get_table_names():
        return 0
    dialecto = motor.dialect.name
    columnas = {columna["name"] for columna in inspector.get_columns("taxones")}
    cambios = 0
    tipo_texto = "VARCHAR(255)" if dialecto == "mysql" else "TEXT"
    tipo_codigo = "VARCHAR(8)" if dialecto == "mysql" else "TEXT"
    tipo_fecha = "DATETIME" if dialecto == "mysql" else "TEXT"
    nuevas = (
        ("iucn_categoria", tipo_codigo),
        ("nombre_comun_es", tipo_texto),
        ("enriquecido_en", tipo_fecha),
    )
    with motor.begin() as conexion:
        for nombre, tipo in nuevas:
            if nombre not in columnas:
                conexion.execute(text(f"ALTER TABLE taxones ADD COLUMN {nombre} {tipo}"))
                cambios += 1
        if "nombres_vernaculos" not in inspector.get_table_names():
            if dialecto == "mysql":
                conexion.execute(
                    text(
                        "CREATE TABLE nombres_vernaculos ("
                        "id INT AUTO_INCREMENT PRIMARY KEY, "
                        "taxon_key INT NOT NULL, "
                        "nombre VARCHAR(255) NOT NULL, "
                        "idioma VARCHAR(3) NOT NULL, "
                        "fuente VARCHAR(255), "
                        "CONSTRAINT fk_vernaculo_taxon FOREIGN KEY (taxon_key) "
                        "REFERENCES taxones (taxon_key) ON DELETE CASCADE ON UPDATE CASCADE, "
                        "INDEX idx_vernaculo_taxon (taxon_key)"
                        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
                    )
                )
            else:
                conexion.execute(
                    text(
                        "CREATE TABLE nombres_vernaculos ("
                        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                        "taxon_key INTEGER NOT NULL, "
                        "nombre TEXT NOT NULL, "
                        "idioma TEXT NOT NULL, "
                        "fuente TEXT, "
                        "CONSTRAINT fk_vernaculo_taxon FOREIGN KEY (taxon_key) "
                        "REFERENCES taxones (taxon_key) ON DELETE CASCADE ON UPDATE CASCADE"
                        ")"
                    )
                )
                conexion.execute(text("CREATE INDEX idx_vernaculo_taxon ON nombres_vernaculos (taxon_key)"))
            cambios += 1
    return cambios


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    cambios = aplicar()
    if cambios:
        print(f"Columnas UICN y tabla nombres_vernaculos listas. Objetos creados: {cambios}.")
    else:
        print("Sin cambios: las columnas UICN y la tabla nombres_vernaculos ya estaban.")

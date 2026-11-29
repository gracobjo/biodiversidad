"""Aplica, en orden, las migraciones de `migraciones/` que esta base aún no tiene anotadas.

    uv run python -m herramientas.migrar
    uv run python -m herramientas.migrar --estado
    uv run python -m herramientas.migrar --simular

Cada script sigue siendo idempotente. Si la base ya tiene el cambio, el script
no escribe nada y aquí solo se anota el nombre.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path

_RAIZ = Path(__file__).resolve().parent.parent
_SRC = _RAIZ / "src"
_MIGRACIONES = _RAIZ / "migraciones"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from sqlalchemy import inspect, text

COMANDO = "uv run python -m herramientas.migrar"


def _ahora() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=" ", timespec="seconds")


def listar_scripts() -> list[str]:
    """Nombres de archivo, en orden: 001, 002, 003..."""
    return sorted(ruta.name for ruta in _MIGRACIONES.glob("[0-9]*.py"))


def _existe_tabla(motor) -> bool:
    return "migraciones_aplicadas" in inspect(motor).get_table_names()


def asegurar_tabla(motor) -> None:
    """Crea el registro de migraciones si esta base todavía no lo tiene."""
    if _existe_tabla(motor):
        return
    if motor.dialect.name == "mysql":
        ddl = (
            "CREATE TABLE migraciones_aplicadas ("
            "nombre VARCHAR(255) PRIMARY KEY, "
            "aplicada_en DATETIME NOT NULL"
            ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
        )
    else:
        ddl = (
            "CREATE TABLE migraciones_aplicadas ("
            "nombre TEXT PRIMARY KEY, "
            "aplicada_en TEXT NOT NULL"
            ")"
        )
    with motor.begin() as conexion:
        conexion.execute(text(ddl))


def aplicadas(motor) -> list[str]:
    if not _existe_tabla(motor):
        return []
    with motor.connect() as conexion:
        filas = conexion.execute(text("SELECT nombre FROM migraciones_aplicadas ORDER BY nombre")).all()
    return [str(fila[0]) for fila in filas]


def pendientes(motor) -> list[str]:
    hechas = set(aplicadas(motor))
    return [nombre for nombre in listar_scripts() if nombre not in hechas]


def aviso_arranque(motor) -> str | None:
    """Texto para la ventana si falta alguna migración. None cuando puede guardar."""
    faltan = pendientes(motor)
    if not faltan:
        return None
    return (
        "Hay migraciones pendientes: "
        + ", ".join(faltan)
        + f". La ventana no guardará hasta ejecutar {COMANDO}."
    )


def _cargar(nombre: str):
    ruta = _MIGRACIONES / nombre
    spec = importlib.util.spec_from_file_location(f"migracion_{ruta.stem}", ruta)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se ha podido cargar {nombre}")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _anotar(motor, nombre: str) -> None:
    with motor.begin() as conexion:
        conexion.execute(
            text("INSERT INTO migraciones_aplicadas (nombre, aplicada_en) VALUES (:nombre, :cuando)"),
            {"nombre": nombre, "cuando": _ahora()},
        )


def aplicar_pendientes(motor, simular: bool = False) -> list[str]:
    """Ejecuta las pendientes y las anota. Con simular, solo devuelve sus nombres."""
    faltan = pendientes(motor)
    if simular or not faltan:
        return faltan
    asegurar_tabla(motor)
    hechas: list[str] = []
    for nombre in faltan:
        modulo = _cargar(nombre)
        modulo.aplicar(motor)
        _anotar(motor, nombre)
        hechas.append(nombre)
    return hechas


def estado(motor) -> tuple[list[str], list[str]]:
    return aplicadas(motor), pendientes(motor)


def _imprimir_estado(motor) -> None:
    hechas, faltan = estado(motor)
    print("Aplicadas:")
    if hechas:
        for nombre in hechas:
            print(f"- {nombre}")
    else:
        print("- ninguna")
    print("Pendientes:")
    if faltan:
        for nombre in faltan:
            print(f"- {nombre}")
    else:
        print("- ninguna")


def main() -> None:
    parser = argparse.ArgumentParser(description="Aplica las migraciones pendientes y las anota.")
    parser.add_argument("--estado", action="store_true", help="Lista las aplicadas y las pendientes, sin ejecutarlas.")
    parser.add_argument("--simular", action="store_true", help="Dice cuáles ejecutaría, sin escribir.")
    args = parser.parse_args()
    from database import get_engine

    motor = get_engine()
    if args.estado:
        _imprimir_estado(motor)
        return
    if args.simular:
        faltan = aplicar_pendientes(motor, simular=True)
        if not faltan:
            print("No hay migraciones pendientes.")
            return
        print("Se aplicarían:")
        for nombre in faltan:
            print(f"- {nombre}")
        return
    hechas = aplicar_pendientes(motor)
    if not hechas:
        print("No hay migraciones pendientes.")
        return
    print("Aplicadas ahora:")
    for nombre in hechas:
        print(f"- {nombre}")


if __name__ == "__main__":
    main()

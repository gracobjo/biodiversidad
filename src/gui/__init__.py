"""Ventana Tkinter, partida por pestañas. `lanzar_gui` abre la aplicación."""

from __future__ import annotations


def lanzar_gui() -> None:
    from gui.app import lanzar_gui as arrancar

    arrancar()

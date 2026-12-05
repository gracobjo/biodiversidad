"""Copia adaptada del lanzador de la aplicación principal.

Arranca la ventana de la tarea 2 Tkinter de forma independiente:
no importa nada de `src/` ni del resto del proyecto.

    python tarea2Tkinter/app_tkinter.py
"""
from __future__ import annotations

import sys
from pathlib import Path

RUTA_APP = Path(__file__).resolve().parent
if str(RUTA_APP) not in sys.path:
    sys.path.insert(0, str(RUTA_APP))

from gui import lanzar_gui

if __name__ == "__main__":
    lanzar_gui()

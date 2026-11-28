"""Fachada de la ventana. La aplicación vive en gui/."""

from __future__ import annotations

import matplotlib

matplotlib.use("TkAgg")

from gui.app import BiodiversidadApp, lanzar_gui

__all__ = ["BiodiversidadApp", "lanzar_gui"]

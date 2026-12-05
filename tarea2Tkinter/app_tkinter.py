"""Lanzador de tarea2Tkinter.

Arranca exactamente la misma ventana que app_tkinter.py del raíz, pero
usando una base de datos propia (tarea2Tkinter/data/tarea2tkinter.sqlite
o la URL en TAREA2TK_DB_URL), con las tablas del ORM principal.

No depende de las carpetas gui/ ni de los módulos propios de esta
carpeta más allá de la selección de base. Todo el código de la GUI
vive en src/ y se reutiliza sin copiarlo.

Uso:
    python tarea2Tkinter/app_tkinter.py
    # o desde dentro de la carpeta:
    python app_tkinter.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# ── 1. Rutas ─────────────────────────────────────────────────────────────────
RAIZ_APP  = Path(__file__).resolve().parent          # tarea2Tkinter/
RAIZ_PROY = RAIZ_APP.parent                          # raíz del proyecto
SRC       = RAIZ_PROY / "src"

# src/ debe ir antes que cualquier otra entrada para que sus módulos tengan
# prioridad sobre los que tuviéramos aquí con el mismo nombre (models, etc.).
for ruta in (str(SRC), str(RAIZ_PROY)):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)

# ── 2. Base de datos propia ───────────────────────────────────────────────────
# Elegimos la URL antes de que database.py cree el motor por primera vez.
# Prioridad: variable de entorno > SQLite local en data/.
_DB_URL = os.getenv("TAREA2TK_DB_URL", "").strip()
if not _DB_URL:
    _DATA = RAIZ_APP / "data"
    _DATA.mkdir(parents=True, exist_ok=True)
    _DB_URL = f"sqlite:///{(_DATA / 'tarea2tkinter.sqlite').as_posix()}"

os.environ["DB_URL"] = _DB_URL          # db_config.url_base_datos() lo leerá

# ── 3. Crear tablas y aplicar migraciones ─────────────────────────────────────
# Usamos las mismas migraciones del proyecto: las tablas son idénticas.
from database import configurar_engine, get_engine
from models import Base

configurar_engine(_DB_URL)
engine = get_engine()
Base.metadata.create_all(engine)        # crea las tablas que falten

try:
    from herramientas.migrar import aplicar_pendientes
    aplicar_pendientes(engine)
except Exception as exc:               # migrar es conveniente, no bloqueante
    print(f"[tarea2Tkinter] Migraciones omitidas: {exc}")

# ── 4. Lanzar la GUI ─────────────────────────────────────────────────────────
import matplotlib
matplotlib.use("TkAgg")

from gui.app import lanzar_gui         # noqa: E402  (import tras sys.path)

if __name__ == "__main__":
    lanzar_gui()

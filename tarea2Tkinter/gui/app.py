"""Ventana, cuaderno y cola de eventos de la tarea 2 Tkinter.

Adaptación de la ventana de la aplicación principal (gui/app.py) al
alcance de la tarea 2: importar desde GBIF y mantener las ocurrencias
locales (nota y estado de revisión).
"""
from __future__ import annotations

import threading
from typing import Any, Callable

import tkinter as tk
from tkinter import messagebox, ttk
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from database import build_engine, initialize_database
from gbif_client import GBIFClient
from gui.pestana_importar import PestanaImportar
from gui.pestana_local import PestanaLocal
from models import Occurrence

# Una pestaña nueva es un módulo y una línea en esta lista.
PESTANAS = (
    PestanaImportar,
    PestanaLocal,
)


class EstadoCompartido:
    """Lo que varias pestañas leen: la conexión y el conteo local."""

    def __init__(self) -> None:
        self.bd_ok = False
        self.ocurrencias = 0
        self.nombres_cientificos: list[str] = []


class Contexto:
    """Cola del hilo principal y bus de avisos entre pestañas."""

    def __init__(self, ventana: tk.Misc, session_factory: sessionmaker) -> None:
        self.ventana = ventana
        self.session_factory = session_factory
        self.estado = EstadoCompartido()
        self._cola_logs: list[str] = []
        self._cola_ui: list[Callable[[], None]] = []
        self._lock = threading.Lock()
        self._oyentes: dict[str, list[Callable[..., None]]] = {}

    def log(self, mensaje: str) -> None:
        with self._lock:
            self._cola_logs.append(mensaje)

    def en_principal(self, accion: Callable[[], None]) -> None:
        with self._lock:
            self._cola_ui.append(accion)

    def suscribir(self, nombre: str, accion: Callable[..., None]) -> None:
        self._oyentes.setdefault(nombre, []).append(accion)

    def publicar(self, nombre: str, **datos: Any) -> None:
        for accion in self._oyentes.get(nombre, ()):
            accion(**datos)

    def procesar(self) -> None:
        with self._lock:
            logs = self._cola_logs[:]
            self._cola_logs.clear()
            tareas = self._cola_ui[:]
            self._cola_ui.clear()
        if logs:
            self.volcar_log(logs)
        for tarea in tareas:
            tarea()
        self.ventana.after(150, self.procesar)

    def volcar_log(self, mensajes: list[str]) -> None:
        for mensaje in mensajes:
            print(mensaje)

    def sesion(self):
        """Context manager de sesión, al estilo de la aplicación principal."""
        return self.session_factory()


class Tarea2App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Tarea 2 Tkinter — Biodiversidad y GBIF")
        self.geometry("1024x680")
        self.minsize(860, 560)

        self.engine = build_engine()
        initialize_database(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.client = GBIFClient()
        self.ctx = Contexto(self, self.session_factory)

        self._construir_ui()
        self.ctx.suscribir("base_cambiada", self._tras_cambio_base)
        self.ctx.procesar()
        self.after(200, self._arranque)

    # ---------------------------------------------------------------- UI
    def _construir_ui(self) -> None:
        estilo = ttk.Style(self)
        if "vista" in estilo.theme_names():
            estilo.theme_use("vista")

        barra_top = ttk.Frame(self, padding=(12, 8))
        barra_top.pack(fill="x")
        self.lbl_estado_bd = ttk.Label(
            barra_top,
            text=f"Conectando a {self.engine.url.render_as_string(hide_password=True)}…",
            font=("Segoe UI", 10, "bold"),
        )
        self.lbl_estado_bd.pack(side="left")
        grupo_botones = ttk.Frame(barra_top)
        self.btn_actualizar = ttk.Button(
            grupo_botones, text="Actualizar conteos", command=self._actualizar_conteos
        )
        self.btn_salir = ttk.Button(grupo_botones, text="SALIR", command=self._salir)
        self.btn_actualizar.pack(side="left")
        self.btn_salir.pack(side="left", padx=(8, 0))
        grupo_botones.update_idletasks()
        desplazamiento = (self.btn_salir.winfo_reqwidth() + 8) // 2
        grupo_botones.place(relx=0.5, rely=0.5, anchor="center", x=desplazamiento)

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.pestanias: dict[str, Any] = {}
        for clase in PESTANAS:
            marco = ttk.Frame(self.notebook, padding=10)
            self.notebook.add(marco, text=clase.titulo)
            self.pestanias[clase.titulo] = clase(marco, self.ctx)

        self.importar: PestanaImportar = self.pestanias[PestanaImportar.titulo]
        self.local: PestanaLocal = self.pestanias[PestanaLocal.titulo]
        self.importar.poner_cliente(self.client)

    # ------------------------------------------------------------ eventos
    def _salir(self) -> None:
        try:
            self.client.close()
        finally:
            self.engine.dispose()
            self.destroy()

    def _arranque(self) -> None:
        self.refrescar_conteo()

    def _tras_cambio_base(self, **_datos: Any) -> None:
        self.refrescar_conteo()
        self.local.recargar()

    def _actualizar_conteos(self) -> None:
        self.btn_actualizar.configure(state="disabled")
        self.refrescar_conteo(mostrar_resultado=True)

    def refrescar_conteo(self, mostrar_resultado: bool = False) -> None:
        """Lee la base fuera del hilo de la ventana para no congelarla."""

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    total = session.scalar(select(func.count(Occurrence.occurrence_key)))
                    nombres = list(
                        session.scalars(
                            select(Occurrence.scientific_name)
                            .distinct()
                            .order_by(func.lower(Occurrence.scientific_name))
                        )
                    )
                self.ctx.en_principal(
                    lambda: self._aplicar_conteo(
                        total or 0, nombres, mostrar_resultado
                    )
                )
            except Exception as exc:  # noqa: BLE001 - se informa en la ventana
                self.ctx.en_principal(
                    lambda error=exc: self._fallo_conteo(error, mostrar_resultado)
                )

        threading.Thread(target=trabajo, daemon=True).start()

    def _aplicar_conteo(
        self, total: int, nombres: list[str], mostrar_resultado: bool
    ) -> None:
        self.ctx.estado.bd_ok = True
        self.ctx.estado.ocurrencias = total
        self.ctx.estado.nombres_cientificos = nombres
        url = self.engine.url.render_as_string(hide_password=True)
        texto = f"Conectado a {url} · {total:,} ocurrencias"
        if mostrar_resultado:
            texto += " · Actualizado"
        self.lbl_estado_bd.config(text=texto)
        if mostrar_resultado:
            self.btn_actualizar.configure(state="normal")
        self.importar.aplicar_nombres_guardados(nombres)
        self.local.recargar()

    def _fallo_conteo(self, error: Exception, mostrar_resultado: bool) -> None:
        self.ctx.estado.bd_ok = False
        url = self.engine.url.render_as_string(hide_password=True)
        self.lbl_estado_bd.config(text=f"Sin conexión a {url}")
        if mostrar_resultado:
            self.btn_actualizar.configure(state="normal")
            messagebox.showerror(
                "Actualizar conteos",
                f"No se pudo leer la base local ({type(error).__name__}). "
                "Comprueba la conexión y los permisos.",
                parent=self,
            )


def lanzar_gui() -> None:
    app = Tarea2App()
    app.mainloop()

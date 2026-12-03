"""Ventana, cuaderno, cola de eventos y la lista de pestañas."""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any, Callable

import tkinter as tk
from tkinter import messagebox, ttk

from database import get_engine, get_session
from gui.comun import etiqueta_conectada, etiqueta_conectando, etiqueta_especie, etiqueta_sin_conexion
from gui.pestana_consultar import PestanaConsultar
from gui.pestana_descarga import PestanaDescarga
from gui.pestana_galeria import PestanaGaleria
from gui.pestana_indicadores import PestanaIndicadores
from repository import BiodiversidadRepository

# Una pestaña nueva es un módulo y una línea en esta lista.
PESTANAS = (
    PestanaDescarga,
    PestanaConsultar,
    PestanaIndicadores,
    PestanaGaleria,
)


class EstadoCompartido:
    """Lo que varias pestañas leen: la conexión y el catálogo de especies."""

    def __init__(self) -> None:
        self.bd_ok = False
        self.mapa_taxones: dict[str, int] = {}
        self.iucn_por_etiqueta: dict[str, str | None] = {}
        self.fichas_por_clave: dict[int, tuple[str, str | None, str | None]] = {}
        self.taxones_kpi: list[tuple[int, str, str | None]] = []
        self.migraciones_pendientes = False
        self.paises_en_bd: set[str] = set()


class Contexto:
    """Cola del hilo principal y bus de avisos entre pestañas."""

    def __init__(self, ventana: tk.Misc, sesion: Callable[..., Any] = get_session) -> None:
        self.ventana = ventana
        self.sesion = sesion
        self.estado = EstadoCompartido()
        self.volcar_log: Callable[[list[str]], None] | None = None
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
            pendientes = self._cola_logs[:]
            self._cola_logs.clear()
            tareas = self._cola_ui[:]
            self._cola_ui.clear()
        if pendientes and self.volcar_log is not None:
            self.volcar_log(pendientes)
        for tarea in tareas:
            tarea()
        self.ventana.after(150, self.procesar)


class BiodiversidadApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Biodiversidad GBIF")
        self.geometry("1180x740")
        self.minsize(980, 640)
        self.ctx = Contexto(self)
        self._construir_ui()
        self.ctx.suscribir("pedir_refresco", self.refrescar_resumen_bd)
        self.ctx.suscribir("descarga_lista", self._tras_descarga)
        self.ctx.procesar()
        self.after(200, self._arranque)

    def _construir_ui(self) -> None:
        estilo = ttk.Style(self)
        if "vista" in estilo.theme_names():
            estilo.theme_use("vista")

        barra_top = ttk.Frame(self, padding=(12, 8))
        barra_top.pack(fill="x")
        self.lbl_estado_bd = ttk.Label(
            barra_top,
            text=etiqueta_conectando(get_engine().url.render_as_string(hide_password=True)),
            font=("Segoe UI", 10, "bold"),
        )
        self.lbl_estado_bd.pack(side="left")
        grupo_botones = ttk.Frame(barra_top)
        self.btn_actualizar_conteos = ttk.Button(
            grupo_botones, text="Actualizar conteos", command=self._actualizar_conteos_manual
        )
        self.btn_salir = ttk.Button(grupo_botones, text="SALIR", command=self._salir)
        self.btn_actualizar_conteos.pack(side="left")
        self.btn_salir.pack(side="left", padx=(8, 0))
        grupo_botones.update_idletasks()
        # El centro de «Actualizar conteos» queda en el centro de la barra; SALIR va a su derecha.
        desplazamiento = (self.btn_salir.winfo_reqwidth() + 8) // 2
        grupo_botones.place(relx=0.5, rely=0.5, anchor="center", x=desplazamiento)

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.pestanias: dict[str, Any] = {}
        for clase in PESTANAS:
            marco = ttk.Frame(self.notebook, padding=10)
            self.notebook.add(marco, text=clase.titulo)
            self.pestanias[clase.titulo] = clase(marco, self.ctx)
        self.descarga: PestanaDescarga = self.pestanias[PestanaDescarga.titulo]
        self.consultar: PestanaConsultar = self.pestanias[PestanaConsultar.titulo]
        self.indicadores: PestanaIndicadores = self.pestanias[PestanaIndicadores.titulo]
        self.galeria: PestanaGaleria = self.pestanias[PestanaGaleria.titulo]
        self.notebook.bind("<<NotebookTabChanged>>", self._al_cambiar_pestana)

    def _al_cambiar_pestana(self, _evento=None) -> None:
        self.indicadores.al_mostrar(self.notebook.select() == str(self.indicadores.marco))

    def avisar_migraciones(self) -> None:
        """Si falta alguna migración, avisa y no deja guardar."""
        from tkinter import messagebox

        from database import get_engine
        from herramientas.migrar import aviso_arranque

        try:
            aviso = aviso_arranque(get_engine())
        except Exception:
            return
        if not aviso:
            return
        self.ctx.estado.migraciones_pendientes = True
        self.descarga.btn_descargar.configure(state="disabled")
        messagebox.showwarning("Migraciones pendientes", aviso, parent=self)

    def _arranque(self) -> None:
        self.refrescar_resumen_bd(luego_consultar=True)

    def _tras_descarga(self) -> None:
        self.refrescar_resumen_bd(luego_consultar=True)

    def _salir(self) -> None:
        self.destroy()

    def _actualizar_conteos_manual(self) -> None:
        self.btn_actualizar_conteos.configure(state="disabled")
        self.lbl_estado_bd.config(text="Actualizando conteos y listas de filtros…")
        self.refrescar_resumen_bd(mostrar_resultado=True)

    def refrescar_resumen_bd(self, luego_consultar: bool = False, mostrar_resultado: bool = False) -> None:
        """Lee la base fuera del hilo de la ventana para no congelarla."""

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    repo = BiodiversidadRepository(session)
                    conteos = repo.resumen_conteo_tablas()
                    fichas = repo.listar_fichas_especie()
                    paises = set(repo.listar_paises())
                    comunidades_es_pt = repo.listar_comunidades(paises=["ES", "PT"])
                    comunidades_todas = repo.listar_comunidades(paises=None)
                    provincias_es_pt = repo.listar_provincias(paises=["ES", "PT"], comunidad=None)
                    provincias = repo.listar_provincias(paises=None, comunidad=None)
                self.ctx.en_principal(
                    lambda: self._aplicar_resumen(
                        conteos,
                        fichas,
                        paises,
                        comunidades_es_pt,
                        comunidades_todas,
                        provincias_es_pt,
                        provincias,
                        luego_consultar,
                        mostrar_resultado,
                    )
                )
            except Exception as exc:
                self.ctx.en_principal(
                    lambda error=exc: self._fallo_refresco_resumen(mostrar_resultado, error)
                )

        threading.Thread(target=trabajo, daemon=True).start()

    def _fallo_refresco_resumen(self, mostrar_resultado: bool, error: Exception) -> None:
        self._marcar_sin_conexion()
        if mostrar_resultado:
            self.btn_actualizar_conteos.configure(state="normal")
            messagebox.showerror(
                "Actualizar conteos",
                "No se pudieron actualizar los conteos ni las listas de filtros "
                f"({type(error).__name__}). Comprueba la conexión y los permisos de la base de datos.",
                parent=self,
            )

    def _marcar_sin_conexion(self) -> None:
        self.ctx.estado.bd_ok = False
        url = get_engine().url.render_as_string(hide_password=True)
        self.lbl_estado_bd.config(text=etiqueta_sin_conexion(url))

    def _aplicar_resumen(
        self,
        conteos: dict[str, int],
        fichas: list[tuple[int, str, str | None, str | None, str | None]],
        paises: set[str],
        comunidades_es_pt: list[str],
        comunidades_todas: list[str],
        provincias_es_pt: list[str],
        provincias: list[str],
        luego_consultar: bool,
        mostrar_resultado: bool,
    ) -> None:
        self.ctx.estado.paises_en_bd = paises
        opciones_pais = ["Todos", "ES + PT", *sorted(paises)]
        self.consultar.poner_paises(opciones_pais)
        self.indicadores.poner_paises(opciones_pais)
        self.galeria.poner_paises(opciones_pais)
        self.consultar.actualizar_territorio(
            comunidades=comunidades_es_pt, provincias=provincias_es_pt, localidades=[]
        )
        self.indicadores.aplicar_territorio(comunidades_todas, provincias)
        self.galeria.actualizar_comunidades(comunidades=comunidades_todas)
        mapa: dict[str, int] = {}
        iucn: dict[str, str | None] = {}
        por_clave: dict[int, tuple[str, str | None, str | None]] = {}
        kpi: list[tuple[int, str, str | None]] = []
        for clave, nombre, comun, categoria, familia in fichas:
            etiqueta = etiqueta_especie(nombre, comun)
            mapa[etiqueta] = clave
            iucn[etiqueta] = categoria
            por_clave[clave] = (nombre, comun, categoria)
            kpi.append((clave, etiqueta, familia))
        self.ctx.estado.mapa_taxones = mapa
        self.ctx.estado.iucn_por_etiqueta = iucn
        self.ctx.estado.fichas_por_clave = por_clave
        self.ctx.estado.taxones_kpi = kpi
        self.consultar.aplicar_especies()
        self.indicadores.aplicar_catalogo()
        self.galeria.aplicar_especies()
        self.ctx.estado.bd_ok = True
        url = get_engine().url.render_as_string(hide_password=True)
        texto_estado = etiqueta_conectada(url, conteos["ocurrencias"], conteos["datasets"])
        if mostrar_resultado:
            texto_estado += f" · Actualizado {datetime.now().strftime('%H:%M:%S')}"
        self.lbl_estado_bd.config(
            text=texto_estado
        )
        if mostrar_resultado:
            self.btn_actualizar_conteos.configure(state="normal")
        self.descarga.cargar_gadm_async()
        if luego_consultar:
            self.consultar.ejecutar_consulta()


def lanzar_gui() -> None:
    app = BiodiversidadApp()
    # Tras el bucle: si va antes, un aviso modal deja la ventana sin eventos.
    app.after(0, app.avisar_migraciones)
    app.mainloop()

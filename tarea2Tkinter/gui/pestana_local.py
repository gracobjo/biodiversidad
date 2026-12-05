"""Pestaña Ocurrencias locales: listar, ver, anotar, revisar y borrar.

Cubre las opciones 2 a 6 de la aplicación de consola (tarea2/app.py)
con la misma lógica de `repository.OccurrenceRepository`.
"""
from __future__ import annotations

import threading
import webbrowser
from typing import Any

import tkinter as tk
from tkinter import messagebox, ttk

from repository import OccurrenceRepository, REVIEW_STATUSES


class PestanaLocal(ttk.Frame):
    titulo = "Ocurrencias locales"

    def __init__(self, marco: ttk.Frame, ctx: Any) -> None:
        super().__init__(marco, padding=10)
        self.ctx = ctx
        self._construir_ui()
        self.pack(fill="both", expand=True)

    # ---------------------------------------------------------------- UI
    def _construir_ui(self) -> None:
        filtros = ttk.LabelFrame(self, text="Filtros", padding=8)
        filtros.pack(fill="x", pady=(0, 6))
        ttk.Label(filtros, text="Nombre (contiene):").pack(side="left")
        self.entry_nombre = ttk.Entry(filtros, width=28)
        self.entry_nombre.pack(side="left", padx=(4, 12))
        ttk.Label(filtros, text="País ISO:").pack(side="left")
        self.entry_pais = ttk.Entry(filtros, width=5)
        self.entry_pais.pack(side="left", padx=(4, 12))
        ttk.Label(filtros, text="Año:").pack(side="left")
        self.entry_anio = ttk.Entry(filtros, width=7)
        self.entry_anio.pack(side="left", padx=(4, 12))
        self.btn_listar = ttk.Button(filtros, text="Listar", command=self.recargar)
        self.btn_listar.pack(side="left")

        self.tabla = ttk.Treeview(
            self,
            columns=("key", "nombre", "pais", "fecha", "coordenadas", "revision", "nota"),
            show="headings",
            height=12,
        )
        for columna, titulo, ancho in (
            ("key", "Clave GBIF", 110),
            ("nombre", "Nombre científico", 230),
            ("pais", "País", 50),
            ("fecha", "Fecha", 95),
            ("coordenadas", "Coordenadas", 150),
            ("revision", "Revisión", 90),
            ("nota", "Nota local", 180),
        ):
            self.tabla.heading(columna, text=titulo)
            self.tabla.column(columna, width=ancho, anchor="w")
        self.tabla.pack(fill="both", expand=True)
        self.tabla.bind("<<TreeviewSelect>>", self._fila_elegida)

        detalle = ttk.LabelFrame(self, text="Detalle de la ocurrencia", padding=8)
        detalle.pack(fill="x", pady=(6, 0))

        self.lbl_detalle = ttk.Label(detalle, text="Selecciona una fila de la tabla.")
        self.lbl_detalle.pack(fill="x", pady=(0, 6))

        fila_nota = ttk.Frame(detalle)
        fila_nota.pack(fill="x", pady=(0, 6))
        self.texto_nota = tk.Text(fila_nota, height=3, width=70, wrap="word")
        self.texto_nota.pack(side="left", fill="both", expand=True)
        self.btn_guardar_nota = ttk.Button(
            fila_nota, text="Guardar nota", command=self._guardar_nota, state="disabled"
        )
        self.btn_guardar_nota.pack(side="left", padx=(8, 0), anchor="n")

        fila_acciones = ttk.Frame(detalle)
        fila_acciones.pack(fill="x")
        ttk.Label(fila_acciones, text="Estado de revisión:").pack(side="left")
        self.combo_estado = ttk.Combobox(
            fila_acciones, values=list(REVIEW_STATUSES), width=12, state="readonly"
        )
        self.combo_estado.pack(side="left", padx=(4, 8))
        self.btn_estado = ttk.Button(
            fila_acciones, text="Aplicar estado", command=self._aplicar_estado, state="disabled"
        )
        self.btn_estado.pack(side="left")
        self.btn_ficha = ttk.Button(
            fila_acciones, text="Abrir ficha GBIF", command=self._abrir_ficha, state="disabled"
        )
        self.btn_ficha.pack(side="left", padx=(8, 0))
        self.btn_borrar = ttk.Button(
            fila_acciones, text="Borrar copia local", command=self._borrar, state="disabled"
        )
        self.btn_borrar.pack(side="left", padx=(8, 0))

        self.clave_actual: int | None = None
        self.registros: dict[int, Any] = {}

    # ------------------------------------------------------------ helpers
    def recargar(self) -> None:
        """Vuelve a leer la base con los filtros, fuera del hilo de la ventana."""

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    repositorio = OccurrenceRepository(session)
                    ocurrencias = repositorio.list(
                        limit=200,
                        scientific_name=self.entry_nombre.get().strip() or None,
                        country_code=self.entry_pais.get().strip() or None,
                        year=self._anio_filtro(),
                    )
            except Exception as exc:  # noqa: BLE001 - se informa en la ventana
                self.ctx.en_principal(
                    lambda error=exc: messagebox.showerror(
                        "Listar", str(error), parent=self
                    )
                )
                return
            self.ctx.en_principal(lambda filas=ocurrencias: self._mostrar(filas))

        threading.Thread(target=trabajo, daemon=True).start()

    def _anio_filtro(self) -> int | None:
        texto = self.entry_anio.get().strip()
        if not texto:
            return None
        try:
            return int(texto)
        except ValueError:
            return None

    def _mostrar(self, ocurrencias: list[Any]) -> None:
        self.tabla.delete(*self.tabla.get_children())
        self.registros = {}
        for ocurrencia in ocurrencias:
            clave = ocurrencia.occurrence_key
            self.registros[clave] = ocurrencia
            self.tabla.insert(
                "",
                tk.END,
                iid=str(clave),
                values=(
                    clave,
                    ocurrencia.scientific_name,
                    ocurrencia.country_code or "—",
                    ocurrencia.event_date or "—",
                    f"{ocurrencia.decimal_latitude}, {ocurrencia.decimal_longitude}",
                    ocurrencia.review_status,
                    ocurrencia.notes or "",
                ),
            )

    def _fila_elegida(self, _evento: Any = None) -> None:
        seleccion = self.tabla.selection()
        if not seleccion:
            return
        clave = int(seleccion[0])
        ocurrencia = self.registros.get(clave)
        if ocurrencia is None:
            return
        self.clave_actual = clave
        self.lbl_detalle.config(
            text=(
                f"{ocurrencia.occurrence_key} · {ocurrencia.scientific_name} · "
                f"taxon_key={ocurrencia.taxon_key or '—'} · "
                f"{ocurrencia.event_date or 'sin fecha'} · "
                f"dataset={ocurrencia.dataset_key or '—'} · "
                f"{ocurrencia.gbif_url}"
            )
        )
        self.texto_nota.delete("1.0", tk.END)
        self.texto_nota.insert("1.0", ocurrencia.notes or "")
        self.combo_estado.set(ocurrencia.review_status)
        for boton in (
            self.btn_guardar_nota,
            self.btn_estado,
            self.btn_ficha,
            self.btn_borrar,
        ):
            boton.configure(state="normal")

    # ------------------------------------------------------------ acciones
    def _guardar_nota(self) -> None:
        if self.clave_actual is None:
            return
        clave = self.clave_actual
        notas = self.texto_nota.get("1.0", tk.END).strip()

        def trabajo() -> None:
            try:
                with self.ctx.session_factory.begin() as session:
                    OccurrenceRepository(session).update_notes(clave, notas)
            except LookupError as exc:
                self.ctx.en_principal(
                    lambda error=exc: messagebox.showerror(
                        "Guardar nota", str(error), parent=self
                    )
                )
                return
            self.ctx.en_principal(self._tras_cambio)

        threading.Thread(target=trabajo, daemon=True).start()

    def _aplicar_estado(self) -> None:
        if self.clave_actual is None:
            return
        estado = self.combo_estado.get()
        if estado not in REVIEW_STATUSES:
            return
        clave = self.clave_actual

        def trabajo() -> None:
            try:
                with self.ctx.session_factory.begin() as session:
                    OccurrenceRepository(session).update_review_status(clave, estado)
            except (ValueError, LookupError) as exc:
                self.ctx.en_principal(
                    lambda error=exc: messagebox.showerror(
                        "Aplicar estado", str(error), parent=self
                    )
                )
                return
            self.ctx.en_principal(self._tras_cambio)

        threading.Thread(target=trabajo, daemon=True).start()

    def _abrir_ficha(self) -> None:
        if self.clave_actual is None:
            return
        webbrowser.open(f"https://www.gbif.org/occurrence/{self.clave_actual}")

    def _borrar(self) -> None:
        if self.clave_actual is None:
            return
        clave = self.clave_actual
        if not messagebox.askyesno(
            "Borrar",
            f"¿Borrar la copia local de {clave}? No se borra nada en GBIF.",
            parent=self,
        ):
            return

        def trabajo() -> None:
            try:
                with self.ctx.session_factory.begin() as session:
                    OccurrenceRepository(session).delete(clave)
            except LookupError as exc:
                self.ctx.en_principal(
                    lambda error=exc: messagebox.showerror(
                        "Borrar", str(error), parent=self
                    )
                )
                return
            self.ctx.en_principal(self._tras_cambio)

        threading.Thread(target=trabajo, daemon=True).start()

    def _tras_cambio(self) -> None:
        self.clave_actual = None
        self.lbl_detalle.config(text="Selecciona una fila de la tabla.")
        for boton in (
            self.btn_guardar_nota,
            self.btn_estado,
            self.btn_ficha,
            self.btn_borrar,
        ):
            boton.configure(state="disabled")
        self.ctx.publicar("base_cambiada")

"""Pestaña Traer datos de GBIF: resolver taxón, descargar e importar.

Adaptación de la pestaña de descarga de la aplicación principal al
flujo de la tarea 2: vista previa y selección de los registros a guardar.
"""
from __future__ import annotations

from typing import Any

import tkinter as tk
from tkinter import messagebox, ttk

from gbif_client import GBIFAPIError, GBIFClient
from gui.hilos import TareaEnSegundoPlano
from repository import OccurrenceRepository
import servicio


class PestanaImportar(ttk.Frame):
    titulo = "Traer datos de GBIF"

    def __init__(self, marco: ttk.Frame, ctx: Any) -> None:
        super().__init__(marco, padding=10)
        self.ctx = ctx
        self.client: GBIFClient
        # La ventana inyecta el cliente al construir; mientras, None.
        self.client = None
        self.tarea = TareaEnSegundoPlano(ctx)
        self.candidatos: list[dict[str, Any]] = []
        self.registros: list[dict[str, Any]] = []
        self.taxon: dict[str, Any] | None = None
        self.taxon_key = 0
        self._construir_ui()
        self.pack(fill="both", expand=True)

    # ---------------------------------------------------------------- UI
    def _construir_ui(self) -> None:
        fila_nombre = ttk.Frame(self)
        fila_nombre.pack(fill="x", pady=(0, 6))
        ttk.Label(fila_nombre, text="Nombre científico:").pack(side="left")
        self.entry_nombre = ttk.Entry(fila_nombre, width=36)
        self.entry_nombre.pack(side="left", padx=(6, 8))
        self.entry_nombre.insert(0, "Cervus elaphus")
        self.combo_guardados = ttk.Combobox(
            fila_nombre, width=32, state="readonly"
        )
        self.combo_guardados.pack(side="left", padx=(0, 8))
        self.combo_guardados.bind("<<ComboboxSelected>>", self._nombre_guardado_elegido)
        self.btn_buscar = ttk.Button(
            fila_nombre, text="Buscar taxones", command=self._buscar_taxones
        )
        self.btn_buscar.pack(side="left")

        self.lbl_busqueda = ttk.Label(self, text="Sin búsqueda en curso.")
        self.lbl_busqueda.pack(fill="x", pady=(0, 6))

        caja = ttk.Frame(self)
        caja.pack(fill="both", expand=True)
        izquierda = ttk.Frame(caja)
        izquierda.pack(side="left", fill="both", expand=True, padx=(0, 8))

        ttk.Label(izquierda, text="Taxones encontrados:").pack(anchor="w")
        self.lista_taxones = tk.Listbox(izquierda, height=8, exportselection=False)
        self.lista_taxones.pack(fill="both", expand=True)
        self.lista_taxones.bind("<<ListboxSelect>>", self._taxon_elegido)

        derecha = ttk.Frame(caja)
        derecha.pack(side="left", fill="both", expand=True)

        fila_alcance = ttk.LabelFrame(derecha, text="Alcance taxonómico", padding=8)
        fila_alcance.pack(fill="x", pady=(0, 6))
        self.var_alcance = tk.StringVar(value="gbif")
        ttk.Radiobutton(
            fila_alcance,
            text="Resultados de GBIF (incluye relacionados y subespecies)",
            variable=self.var_alcance,
            value="gbif",
        ).pack(anchor="w")
        ttk.Radiobutton(
            fila_alcance,
            text="Solo el taxón aceptado exacto (excluye subespecies)",
            variable=self.var_alcance,
            value="exacto",
        ).pack(anchor="w")

        fila_filtros = ttk.Frame(derecha)
        fila_filtros.pack(fill="x", pady=(0, 6))
        ttk.Label(fila_filtros, text="País ISO:").pack(side="left")
        self.entry_pais = ttk.Entry(fila_filtros, width=5)
        self.entry_pais.pack(side="left", padx=(4, 12))
        self.entry_pais.insert(0, "ES")
        ttk.Label(fila_filtros, text="Año (vacío = todos):").pack(side="left")
        self.entry_anio = ttk.Entry(fila_filtros, width=7)
        self.entry_anio.pack(side="left", padx=(4, 12))

        self.btn_descargar = ttk.Button(
            fila_filtros, text="Descargar vista previa", command=self._descargar, state="disabled"
        )
        self.btn_descargar.pack(side="left")
        self.btn_cancelar = ttk.Button(
            fila_filtros, text="Cancelar", command=self._cancelar, state="disabled"
        )
        self.btn_cancelar.pack(side="left", padx=(8, 0))

        self.lbl_descarga = ttk.Label(derecha, text="Sin descarga en curso.")
        self.lbl_descarga.pack(fill="x", pady=(0, 6))

        ttk.Label(derecha, text="Vista previa (selecciona con clic y Mayús/Ctrl):").pack(anchor="w")
        self.lista_registros = tk.Listbox(derecha, height=12, selectmode="extended")
        self.lista_registros.pack(fill="both", expand=True)

        fila_accion = ttk.Frame(derecha)
        fila_accion.pack(fill="x", pady=(6, 0))
        self.btn_importar = ttk.Button(
            fila_accion, text="Importar seleccionadas", command=self._importar, state="disabled"
        )
        self.btn_importar.pack(side="left")
        self.btn_todas = ttk.Button(
            fila_accion, text="Seleccionar todas", command=self._seleccionar_todas, state="disabled"
        )
        self.btn_todas.pack(side="left", padx=(8, 0))

    # ------------------------------------------------------------ helpers
    def aplicar_nombres_guardados(self, nombres: list[str]) -> None:
        self.combo_guardados["values"] = nombres or ["— sin nombres guardados —"]
        self.combo_guardados.set(nombres[0] if nombres else "— sin nombres guardados —")

    def _nombre_guardado_elegido(self, _evento: Any = None) -> None:
        valor = self.combo_guardados.get()
        if valor and not valor.startswith("—"):
            self.entry_nombre.delete(0, tk.END)
            self.entry_nombre.insert(0, valor)

    def poner_cliente(self, client: GBIFClient) -> None:
        """La ventana llama a esto tras crear el cliente."""
        self.client = client

    def _taxon(self) -> dict[str, Any] | None:
        seleccion = self.lista_taxones.curselection()
        if not seleccion:
            return None
        return self.candidatos[seleccion[0]]

    # ------------------------------------------------------------ acciones
    def _buscar_taxones(self) -> None:
        if self.client is None:
            messagebox.showerror("Buscar taxones", "El cliente GBIF no está disponible.", parent=self)
            return
        nombre = self.entry_nombre.get().strip()
        if not nombre:
            messagebox.showwarning("Buscar taxones", "Escribe un nombre científico.", parent=self)
            return
        self.btn_buscar.configure(state="disabled")
        self.lbl_busqueda.config(text=f"Buscando «{nombre}» en GBIF…")

        def trabajo() -> None:
            try:
                encontrados = self.client.search_taxa(nombre)
            except (GBIFAPIError, ValueError) as exc:
                self.ctx.en_principal(
                    lambda error=exc: self._fallo_busqueda(error)
                )
                return
            self.ctx.en_principal(lambda: self._mostrar_taxones(encontrados))

        self.tarea.iniciar(trabajo)

    def _fallo_busqueda(self, error: Exception) -> None:
        self.btn_buscar.configure(state="normal")
        self.lbl_busqueda.config(text="Búsqueda fallida.")
        messagebox.showerror("Buscar taxones", str(error), parent=self)

    def _mostrar_taxones(self, encontrados: list[dict[str, Any]]) -> None:
        self.btn_buscar.configure(state="normal")
        self.candidatos = encontrados
        self.lista_taxones.delete(0, tk.END)
        for candidato in encontrados:
            self.lista_taxones.insert(
                tk.END,
                f"{candidato.get('scientificName', 'Sin nombre')} | "
                f"{candidato.get('taxonRank', 'rango desconocido')} | "
                f"taxonID={candidato.get('taxonID')}",
            )
        if encontrados:
            self.lbl_busqueda.config(
                text=f"{len(encontrados)} coincidencias. Elige una y pulsa Descargar."
            )
            self.lista_taxones.selection_set(0)
            self._taxon_elegido()
        else:
            self.lbl_busqueda.config(text="GBIF no devolvió coincidencias exactas.")
            self.btn_descargar.configure(state="disabled")

    def _taxon_elegido(self, _evento: Any = None) -> None:
        taxon = self._taxon()
        if taxon is not None:
            self.taxon = taxon
            try:
                self.taxon_key = int(taxon["taxonID"])
            except (KeyError, TypeError, ValueError):
                self.taxon = None
                self.taxon_key = 0
                self.btn_descargar.configure(state="disabled")
                return
            self.btn_descargar.configure(state="normal")

    def _descargar(self) -> None:
        if self.taxon is None or self.taxon_key <= 0:
            messagebox.showwarning("Descargar", "Elige antes un taxón de la lista.", parent=self)
            return
        pais = self.entry_pais.get().strip().upper() or "ES"
        anio_texto = self.entry_anio.get().strip()
        try:
            anio = int(anio_texto) if anio_texto else None
        except ValueError:
            messagebox.showwarning("Descargar", "El año debe tener cuatro cifras.", parent=self)
            return

        consulta_clave = self.taxon_key
        if self.var_alcance.get() == "exacto":
            aceptada = servicio.resolver_clave_aceptada(self.taxon, self.taxon_key)
            if aceptada is None:
                messagebox.showerror(
                    "Descargar",
                    "GBIF no proporcionó una clave de taxón aceptado válida "
                    "para el filtro exacto.",
                    parent=self,
                )
                return
            consulta_clave = aceptada

        self.btn_descargar.configure(state="disabled")
        self.btn_cancelar.configure(state="normal")
        self.btn_importar.configure(state="disabled")
        self.btn_todas.configure(state="disabled")
        self.lbl_descarga.config(text="Descargando de GBIF…")

        def trabajo() -> None:
            try:
                total, registros = servicio.descargar_ocurrencias(
                    self.client,
                    consulta_clave,
                    country_code=pais,
                    year=anio,
                )
            except (GBIFAPIError, ValueError) as exc:
                self.ctx.en_principal(lambda error=exc: self._fallo_descarga(error))
                return
            if self.tarea.cancelada():
                return
            if self.var_alcance.get() == "exacto":
                exactos, sin_clave = servicio.filtrar_registros_exactos(
                    registros, consulta_clave
                )
                resumen = (
                    f"GBIF informa de {total:,} resultados; recuperados {len(registros):,}; "
                    f"filtro exacto: {len(exactos):,} ({sin_clave:,} sin clave comprobable)."
                )
                registros = exactos
            else:
                resumen = (
                    f"GBIF informa de {total:,} resultados; recuperados {len(registros):,} "
                    f"(máximo de importación: {servicio.MAX_IMPORT_RECORDS})."
                )
            self.ctx.en_principal(
                lambda r=registros, texto=resumen: self._mostrar_registros(r, texto)
            )

        self.tarea.iniciar(trabajo)

    def _fallo_descarga(self, error: Exception) -> None:
        self.btn_descargar.configure(state="normal")
        self.btn_cancelar.configure(state="disabled")
        self.lbl_descarga.config(text="Descarga fallida.")
        messagebox.showerror("Descargar", str(error), parent=self)

    def _mostrar_registros(self, registros: list[dict[str, Any]], resumen: str) -> None:
        self.registros = registros
        self.lista_registros.delete(0, tk.END)
        for registro in registros:
            self.lista_registros.insert(tk.END, servicio.texto_registro(registro))
        self.lbl_descarga.config(text=resumen)
        self.btn_descargar.configure(state="normal")
        self.btn_cancelar.configure(state="disabled")
        if registros:
            self.btn_importar.configure(state="normal")
            self.btn_todas.configure(state="normal")
        else:
            messagebox.showinfo("Descargar", "No hay ocurrencias para esos filtros.", parent=self)

    def _seleccionar_todas(self) -> None:
        self.lista_registros.selection_set(0, tk.END)

    def _cancelar(self) -> None:
        self.tarea.cancelacion.set()
        self.btn_descargar.configure(state="normal")
        self.btn_cancelar.configure(state="disabled")
        self.lbl_descarga.config(text="Descarga cancelada.")

    def _importar(self) -> None:
        if not self.registros or self.taxon is None:
            return
        seleccion = self.lista_registros.curselection()
        if not seleccion:
            messagebox.showwarning(
                "Importar", "Selecciona al menos un registro de la vista previa.", parent=self
            )
            return
        registros = [self.registros[i] for i in seleccion]
        self.btn_importar.configure(state="disabled")
        nombre = str(self.taxon.get("scientificName") or "")

        def trabajo() -> None:
            try:
                guardadas, duplicadas = servicio.importar_registros(
                    self.ctx.session_factory,
                    registros,
                    fallback_taxon_key=self.taxon_key,
                    fallback_scientific_name=nombre,
                )
            except (ValueError, LookupError) as exc:
                self.ctx.en_principal(lambda error=exc: self._fallo_importacion(error))
                return
            self.ctx.en_principal(
                lambda g=guardadas, d=duplicadas: self._exito_importacion(g, d)
            )

        self.tarea.iniciar(trabajo)

    def _exito_importacion(self, guardadas: list[int], duplicadas: list[int]) -> None:
        texto = f"Guardadas {len(guardadas)} ocurrencias."
        if duplicadas:
            texto += f" Ya estaban guardadas y se omitieron: {len(duplicadas)}."
        self.lbl_descarga.config(text=texto)
        self.ctx.publicar("base_cambiada")

    def _fallo_importacion(self, error: Exception) -> None:
        self.btn_importar.configure(state="normal")
        messagebox.showerror("Importar", str(error), parent=self)

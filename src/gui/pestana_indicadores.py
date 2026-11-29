"""Pestaña Indicadores: temas, filtros, especies de una familia y gráficos."""

from __future__ import annotations

from typing import Any

import matplotlib

matplotlib.use("TkAgg")
import tkinter as tk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.pyplot import close as cerrar_figura
from tkinter import messagebox, ttk

from gui.comun import (
    NOTA_UICN,
    ControlesIndicador,
    filtro_kpi,
    filtro_lobo_visible,
    nombres_de_familia,
    opciones_familias,
    paises_seleccionados,
    pintar_etiqueta_uicn,
    texto_marcas,
)
from kpis.grafico import figuras_indicador
from kpis.vista import NodoIndicador, TEMAS, filas_indicador
from repository import BiodiversidadRepository


class PestanaIndicadores:
    titulo = "Indicadores"

    def __init__(self, padre: ttk.Frame, ctx: Any) -> None:
        self.ctx = ctx
        self.marco = padre
        self._kpi_ocupado = False
        self._canvas_kpi = None
        self._paneles_kpi: list = []
        self._tabla_kpi_visible = True
        self._kpi_repartido = False
        self._ajuste_grafico_pendiente = None
        self._kpi_visto = False
        self._domesticas_manual = False
        self._vars_especies_kpi: dict[str, tk.BooleanVar] = {}
        self._construir()

    def _construir(self) -> None:
        filtros = ttk.LabelFrame(self.marco, text="Qué medir", padding=10)
        filtros.pack(fill="x", pady=(0, 8))

        ttk.Label(filtros, text="País:").grid(row=0, column=0, padx=(0, 4), sticky="w")
        self.var_pais_kpi = tk.StringVar(value="Todos")
        self.cb_pais_kpi = ttk.Combobox(
            filtros, textvariable=self.var_pais_kpi, values=("Todos", "ES + PT", "ES", "PT"), width=16
        )
        self.cb_pais_kpi.grid(row=0, column=1, padx=(0, 12), sticky="w")
        self.cb_pais_kpi.bind("<Return>", lambda _e: self.calcular_indicadores())

        ttk.Label(filtros, text="Desde:").grid(row=0, column=2, padx=(0, 4), sticky="w")
        self.var_desde_kpi = tk.StringVar(value="")
        entrada_desde = ttk.Entry(filtros, textvariable=self.var_desde_kpi, width=12)
        entrada_desde.grid(row=0, column=3, padx=(0, 8), sticky="w")
        entrada_desde.bind("<Return>", lambda _e: self.calcular_indicadores())

        ttk.Label(filtros, text="Hasta:").grid(row=0, column=4, padx=(0, 4), sticky="w")
        self.var_hasta_kpi = tk.StringVar(value="")
        entrada_hasta = ttk.Entry(filtros, textvariable=self.var_hasta_kpi, width=12)
        entrada_hasta.grid(row=0, column=5, padx=(0, 12), sticky="w")
        entrada_hasta.bind("<Return>", lambda _e: self.calcular_indicadores())

        ttk.Label(filtros, text="Comunidad:").grid(row=0, column=6, padx=(0, 4), sticky="w")
        self.var_comunidad_kpi = tk.StringVar(value="Todas las comunidades")
        self.cb_comunidad_kpi = ttk.Combobox(
            filtros, textvariable=self.var_comunidad_kpi, values=("Todas las comunidades",), state="readonly", width=28
        )
        self.cb_comunidad_kpi.grid(row=0, column=7, padx=(0, 12), sticky="w")
        self.cb_comunidad_kpi.bind("<<ComboboxSelected>>", self._al_cambiar_comunidad_kpi)

        ttk.Button(filtros, text="Calcular", command=self.calcular_indicadores).grid(row=0, column=8, sticky="e")

        ttk.Label(filtros, text="Provincia:").grid(row=1, column=0, padx=(0, 4), pady=(8, 0), sticky="w")
        self.var_provincia_kpi = tk.StringVar(value="Todas las provincias")
        self.cb_provincia_kpi = ttk.Combobox(
            filtros, textvariable=self.var_provincia_kpi, values=("Todas las provincias",), state="readonly", width=28
        )
        self.cb_provincia_kpi.grid(row=1, column=1, columnspan=2, padx=(0, 12), pady=(8, 0), sticky="w")

        ttk.Label(filtros, text="Familia:").grid(row=1, column=3, padx=(0, 4), pady=(8, 0), sticky="w")
        self.var_familia_kpi = tk.StringVar(value="Todas las familias")
        self.cb_familia_kpi = ttk.Combobox(
            filtros, textvariable=self.var_familia_kpi, values=("Todas las familias",), state="readonly", width=24
        )
        self.cb_familia_kpi.grid(row=1, column=4, columnspan=2, padx=(0, 12), pady=(8, 0), sticky="w")
        self.cb_familia_kpi.bind("<<ComboboxSelected>>", lambda _e: self._rellenar_especies_kpi())

        self.var_lobo_kpi = tk.BooleanVar(value=False)
        self.chk_lobo_kpi = ttk.Checkbutton(
            filtros,
            text="Excluir perro doméstico (dejar solo lobo)",
            variable=self.var_lobo_kpi,
        )
        self.chk_lobo_kpi.grid(row=1, column=6, columnspan=3, sticky="w", pady=(8, 0))

        ttk.Label(filtros, text="Especies:").grid(row=2, column=0, pady=(8, 0), sticky="nw")
        marco_especies = ttk.Frame(filtros)
        marco_especies.grid(row=2, column=1, columnspan=6, pady=(8, 0), sticky="ew")
        self._canvas_especies = tk.Canvas(marco_especies, height=92, highlightthickness=0)
        scroll_especies = ttk.Scrollbar(marco_especies, orient="vertical", command=self._canvas_especies.yview)
        self._marco_checks_especies = ttk.Frame(self._canvas_especies)
        self._ventana_checks_especies = self._canvas_especies.create_window(
            (0, 0), window=self._marco_checks_especies, anchor="nw"
        )
        self._marco_checks_especies.bind("<Configure>", self._ajustar_scroll_especies)
        self._canvas_especies.bind("<Configure>", self._ancho_checks_especies)
        self._canvas_especies.configure(yscrollcommand=scroll_especies.set)
        self._canvas_especies.pack(side="left", fill="both", expand=True)
        scroll_especies.pack(side="left", fill="y")
        self._canvas_especies.bind("<MouseWheel>", self._rueda_especies)

        acciones = ttk.Frame(filtros)
        acciones.grid(row=2, column=7, sticky="ne", pady=(8, 0))
        ttk.Button(acciones, text="Quitar selección", command=self._limpiar_especies_kpi).pack(anchor="e")
        self.lbl_marcas_kpi = ttk.Label(acciones, text="Ninguna marcada")
        self.lbl_marcas_kpi.pack(anchor="e", pady=(6, 0))

        ttk.Label(
            filtros,
            text="Marca las casillas de las especies a comparar. Quitar selección las deja en blanco y entran todas las de la familia. Fecha: 2018, o 2018-03-01.",
        ).grid(row=3, column=0, columnspan=9, sticky="w", pady=(8, 0))
        self.var_excluir_graves_kpi = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Excluir problemas graves",
            variable=self.var_excluir_graves_kpi,
        ).grid(row=4, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.var_excluir_duplicados_kpi = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Excluir duplicados probables",
            variable=self.var_excluir_duplicados_kpi,
        ).grid(row=4, column=3, columnspan=4, sticky="w", pady=(8, 0))
        self.var_solo_amenazadas_kpi = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Solo amenazadas (CR, EN, VU)",
            variable=self.var_solo_amenazadas_kpi,
        ).grid(row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(filtros, text=NOTA_UICN).grid(row=5, column=3, columnspan=6, sticky="w", pady=(8, 0))
        self.var_separar_lobo_kpi = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Separar lobo y perro",
            variable=self.var_separar_lobo_kpi,
        ).grid(row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.var_excluir_domesticas_kpi = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Excluir especies domésticas",
            variable=self.var_excluir_domesticas_kpi,
            command=self._marcar_domesticas,
        ).grid(row=7, column=0, columnspan=4, sticky="w", pady=(4, 0))

        self.cb_pais_kpi.bind("<<ComboboxSelected>>", self._al_cambiar_pais_kpi)

        cuerpo = ttk.Panedwindow(self.marco, orient="horizontal")
        cuerpo.pack(fill="both", expand=True)

        marco_temas = ttk.Frame(cuerpo)
        self.temas_kpi = ttk.Treeview(marco_temas, show="tree", selectmode="browse")
        self.temas_kpi.column("#0", width=180, stretch=True)
        for clave, titulo in TEMAS:
            self.temas_kpi.insert("", "end", iid=clave, text=titulo)
        self.temas_kpi.pack(fill="both", expand=True)
        self.temas_kpi.bind("<<TreeviewSelect>>", lambda _e: self.calcular_indicadores())

        marco_derecha = ttk.Panedwindow(cuerpo, orient="vertical")
        self.marco_derecha_kpi = marco_derecha
        marco_tabla = ttk.Frame(marco_derecha)
        self.marco_tabla_kpi = marco_tabla
        self.tree_kpi = ttk.Treeview(
            marco_tabla,
            columns=("detalle", "registros", "porcentaje"),
            show="tree headings",
            selectmode="browse",
        )
        self.tree_kpi.heading("#0", text="Indicador")
        self.tree_kpi.heading("detalle", text="Detalle")
        self.tree_kpi.heading("registros", text="Registros")
        self.tree_kpi.heading("porcentaje", text="%")
        self.tree_kpi.column("#0", width=280, anchor="w")
        self.tree_kpi.column("detalle", width=220, anchor="w")
        self.tree_kpi.column("registros", width=110, anchor="e")
        self.tree_kpi.column("porcentaje", width=80, anchor="e")
        scroll_y = ttk.Scrollbar(marco_tabla, orient="vertical", command=self.tree_kpi.yview)
        scroll_x = ttk.Scrollbar(marco_tabla, orient="horizontal", command=self.tree_kpi.xview)
        self.tree_kpi.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.tree_kpi.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        marco_tabla.rowconfigure(0, weight=1)
        marco_tabla.columnconfigure(0, weight=1)
        self.tree_kpi.insert("", "end", text="Elige un tema a la izquierda.")

        self.marco_grafico = ttk.LabelFrame(marco_derecha, text="Gráfico", padding=4)
        cabecera = ttk.Frame(self.marco_grafico)
        cabecera.pack(fill="x", pady=(0, 4))
        self.marco_selector_kpi = ttk.Frame(cabecera)
        self.marco_selector_kpi.pack(side="left", fill="x", expand=True)
        self.var_panel_kpi = tk.IntVar(value=0)
        self.btn_tabla_kpi = ttk.Button(cabecera, text="Contraer datos", command=self._alternar_tabla_kpi)
        self.btn_tabla_kpi.pack(side="right")
        self.lbl_grafico_vacio = ttk.Label(self.marco_grafico, text="El gráfico aparece al calcular un tema.")
        self.lbl_grafico_vacio.pack(anchor="w")
        self._vista_grafico = tk.Canvas(self.marco_grafico, highlightthickness=0, borderwidth=0)
        self._scroll_grafico = ttk.Scrollbar(self.marco_grafico, orient="vertical", command=self._vista_grafico.yview)
        self._vista_grafico.configure(yscrollcommand=self._scroll_grafico.set)
        self._scroll_grafico.pack(side="right", fill="y")
        self._vista_grafico.pack(side="left", fill="both", expand=True)
        self._marco_lienzo = ttk.Frame(self._vista_grafico)
        self._marco_lienzo.pack_propagate(False)
        self._ventana_lienzo = self._vista_grafico.create_window((0, 0), window=self._marco_lienzo, anchor="nw")
        self._vista_grafico.bind("<Configure>", self._al_redimensionar_grafico)
        self._vista_grafico.bind("<MouseWheel>", self._rueda_grafico)
        marco_derecha.add(marco_tabla, weight=1)
        marco_derecha.add(self.marco_grafico, weight=4)

        cuerpo.add(marco_temas, weight=1)
        cuerpo.add(marco_derecha, weight=4)

        self.lbl_kpi = ttk.Label(
            self.marco,
            text="Un conteo de registros mide publicación, no abundancia.",
        )
        self.lbl_kpi.pack(anchor="w", pady=(8, 0))

    def _especies_marcadas(self) -> list[str]:
        return [nombre for nombre, variable in self._vars_especies_kpi.items() if variable.get()]

    def _controles(self) -> ControlesIndicador:
        return ControlesIndicador(
            pais=self.var_pais_kpi.get(),
            desde=self.var_desde_kpi.get(),
            hasta=self.var_hasta_kpi.get(),
            comunidad=self.var_comunidad_kpi.get(),
            provincia=self.var_provincia_kpi.get(),
            familia=self.var_familia_kpi.get(),
            especies=tuple(self._especies_marcadas()),
            solo_lobo=self.var_lobo_kpi.get(),
            mapa_taxones=self.ctx.estado.mapa_taxones,
            excluir_graves=self.var_excluir_graves_kpi.get(),
            excluir_duplicados=self.var_excluir_duplicados_kpi.get(),
            solo_amenazadas=self.var_solo_amenazadas_kpi.get(),
            separar_lobo_perro=self.var_separar_lobo_kpi.get(),
            excluir_domesticas=self.var_excluir_domesticas_kpi.get(),
        )

    def _marcar_domesticas(self) -> None:
        self._domesticas_manual = True

    def _limpiar_especies_kpi(self) -> None:
        for variable in self._vars_especies_kpi.values():
            variable.set(False)
        self._actualizar_filtro_lobo_kpi()

    def _ajustar_scroll_especies(self, _evento=None) -> None:
        self._canvas_especies.configure(scrollregion=self._canvas_especies.bbox("all"))

    def _ancho_checks_especies(self, evento) -> None:
        self._canvas_especies.itemconfigure(self._ventana_checks_especies, width=evento.width)

    def _rueda_especies(self, evento) -> None:
        self._canvas_especies.yview_scroll(int(-evento.delta / 120), "units")

    def _rellenar_familias_kpi(self) -> None:
        opciones = opciones_familias(self.ctx.estado.taxones_kpi)
        self.cb_familia_kpi["values"] = opciones
        if self.var_familia_kpi.get() not in opciones:
            self.var_familia_kpi.set("Todas las familias")

    def _rellenar_especies_kpi(self) -> None:
        marcadas = set(self._especies_marcadas())
        for hijo in self._marco_checks_especies.winfo_children():
            hijo.destroy()
        self._vars_especies_kpi = {}
        for nombre in nombres_de_familia(self.ctx.estado.taxones_kpi, self.var_familia_kpi.get()):
            variable = tk.BooleanVar(value=nombre in marcadas)
            self._vars_especies_kpi[nombre] = variable
            fila = ttk.Frame(self._marco_checks_especies)
            fila.pack(anchor="w", fill="x")
            casilla = ttk.Checkbutton(
                fila,
                text=nombre,
                variable=variable,
                command=self._actualizar_filtro_lobo_kpi,
            )
            casilla.pack(side="left")
            casilla.bind("<MouseWheel>", self._rueda_especies)
            etiqueta = tk.Label(fila, text="", width=4, font=("Segoe UI", 9, "bold"), padx=4)
            etiqueta.pack(side="left", padx=(6, 0))
            pintar_etiqueta_uicn(etiqueta, self.ctx.estado.iucn_por_etiqueta.get(nombre))
            etiqueta.bind("<MouseWheel>", self._rueda_especies)
        self._actualizar_filtro_lobo_kpi()

    def _al_cambiar_pais_kpi(self, _evento=None) -> None:
        self._recargar_territorio_kpi()

    def _al_cambiar_comunidad_kpi(self, _evento=None) -> None:
        self.var_provincia_kpi.set("Todas las provincias")
        self._recargar_territorio_kpi()

    def _recargar_territorio_kpi(self) -> None:
        if not self.ctx.estado.bd_ok:
            return
        with self.ctx.sesion() as session:
            self.actualizar_territorio(BiodiversidadRepository(session))

    def poner_paises(self, opciones: list[str]) -> None:
        self.cb_pais_kpi["values"] = opciones

    def actualizar_territorio(self, repo: BiodiversidadRepository) -> None:
        try:
            paises = paises_seleccionados(self.var_pais_kpi.get())
        except ValueError:
            paises = None
        comunidades = repo.listar_comunidades(paises=paises)
        opciones_comunidad = ["Todas las comunidades", *comunidades]
        self.cb_comunidad_kpi["values"] = opciones_comunidad
        if self.var_comunidad_kpi.get() not in opciones_comunidad:
            self.var_comunidad_kpi.set("Todas las comunidades")
        comunidad = self.var_comunidad_kpi.get()
        if comunidad == "Todas las comunidades":
            comunidad = None
        provincias = repo.listar_provincias(paises=paises, comunidad=comunidad)
        opciones_provincia = ["Todas las provincias", *provincias]
        self.cb_provincia_kpi["values"] = opciones_provincia
        if self.var_provincia_kpi.get() not in opciones_provincia:
            self.var_provincia_kpi.set("Todas las provincias")

    def aplicar_catalogo(self) -> None:
        self._rellenar_familias_kpi()
        self._rellenar_especies_kpi()

    def _actualizar_filtro_lobo_kpi(self) -> None:
        nombres = self._especies_marcadas()
        if filtro_lobo_visible(nombres, self.var_familia_kpi.get(), self.ctx.estado.mapa_taxones):
            self.chk_lobo_kpi.grid()
        else:
            self.var_lobo_kpi.set(False)
            self.chk_lobo_kpi.grid_remove()
        self.lbl_marcas_kpi.config(text=texto_marcas(len(self._especies_marcadas())))

    def al_mostrar(self, activa: bool) -> None:
        if self._kpi_visto or not activa:
            return
        self._kpi_visto = True
        self.temas_kpi.selection_set("volumen")
        hijos = self.tree_kpi.get_children()
        if not hijos or self.tree_kpi.item(hijos[0], "text") == "Elige un tema a la izquierda.":
            self.calcular_indicadores()

    def calcular_indicadores(self) -> None:
        if self._kpi_ocupado:
            return
        seleccion = self.temas_kpi.selection()
        if not seleccion:
            self.lbl_kpi.config(text="Elige un tema a la izquierda.")
            return
        if not self._domesticas_manual:
            self.var_excluir_domesticas_kpi.set(seleccion[0] == "diversidad")
        try:
            filtro = filtro_kpi(self._controles())
        except ValueError as exc:
            messagebox.showwarning("Revisa el filtro", str(exc))
            return
        if not self.ctx.estado.bd_ok:
            self.ctx.publicar("pedir_refresco")
            if not self.ctx.estado.bd_ok:
                return
        self._kpi_ocupado = True
        self.ctx.ventana.configure(cursor="watch")
        self.lbl_kpi.config(text="Calculando...")
        self.ctx.ventana.update_idletasks()
        try:
            with self.ctx.sesion() as session:
                nodos, estado = filas_indicador(seleccion[0], session, filtro)
                paneles = figuras_indicador(seleccion[0], session, filtro)
        except Exception as exc:
            self.lbl_kpi.config(text="No se pudo calcular el indicador.")
            messagebox.showerror("Indicadores", str(exc))
            return
        finally:
            self._kpi_ocupado = False
            self.ctx.ventana.configure(cursor="")
        self._pintar_kpi(nodos)
        self._mostrar_paneles(paneles)
        self.lbl_kpi.config(text=estado)
        self.ctx.ventana.after_idle(self._repartir_paneles_kpi)

    def _alternar_tabla_kpi(self) -> None:
        if self._tabla_kpi_visible:
            self.marco_derecha_kpi.forget(self.marco_tabla_kpi)
            self._tabla_kpi_visible = False
            self.btn_tabla_kpi.config(text="Mostrar datos")
        else:
            self.marco_derecha_kpi.insert(0, self.marco_tabla_kpi, weight=1)
            self._tabla_kpi_visible = True
            self.btn_tabla_kpi.config(text="Contraer datos")
            self.ctx.ventana.after_idle(self._poner_tabla_corta)
        self.ctx.ventana.after(60, self._ajustar_tamano_grafico)

    def _poner_tabla_corta(self) -> None:
        if not self._tabla_kpi_visible:
            return
        alto = self.marco_derecha_kpi.winfo_height()
        if alto < 240:
            return
        self.marco_derecha_kpi.sashpos(0, min(170, int(alto * 0.28)))

    def _repartir_paneles_kpi(self) -> None:
        if self._kpi_repartido or not self._tabla_kpi_visible:
            return
        self._poner_tabla_corta()
        if self.marco_derecha_kpi.winfo_height() >= 240:
            self._kpi_repartido = True

    def _cerrar_graficos(self) -> None:
        if self._canvas_kpi is not None:
            self._canvas_kpi.get_tk_widget().destroy()
            self._canvas_kpi = None
        for _, figura in self._paneles_kpi:
            cerrar_figura(figura)
        self._paneles_kpi = []

    def _mostrar_paneles(self, paneles: list) -> None:
        self._cerrar_graficos()
        self._paneles_kpi = paneles
        for hijo in self.marco_selector_kpi.winfo_children():
            hijo.destroy()
        self.lbl_grafico_vacio.pack_forget()
        if len(paneles) > 1:
            self.var_panel_kpi.set(0)
            for indice, (titulo, _) in enumerate(paneles):
                ttk.Radiobutton(
                    self.marco_selector_kpi,
                    text=titulo,
                    value=indice,
                    variable=self.var_panel_kpi,
                    command=self._elegir_panel_kpi,
                ).pack(side="left", padx=(0, 8))
        self._elegir_panel_kpi()

    def _elegir_panel_kpi(self) -> None:
        if not self._paneles_kpi:
            return
        indice = self.var_panel_kpi.get()
        if indice >= len(self._paneles_kpi):
            indice = 0
            self.var_panel_kpi.set(0)
        figura = self._paneles_kpi[indice][1]
        if not hasattr(figura, "_alto_legible"):
            figura._alto_legible = figura.get_size_inches()[1]
        if self._canvas_kpi is not None:
            self._canvas_kpi.get_tk_widget().destroy()
            self._canvas_kpi = None
        self._canvas_kpi = FigureCanvasTkAgg(figura, master=self._marco_lienzo)
        self._canvas_kpi.draw()
        widget = self._canvas_kpi.get_tk_widget()
        widget.pack(fill="both", expand=True)
        widget.bind("<MouseWheel>", self._rueda_grafico)
        self.ctx.ventana.after_idle(self._ajustar_tamano_grafico)

    def _al_redimensionar_grafico(self, _evento=None) -> None:
        if self._ajuste_grafico_pendiente is not None:
            self.ctx.ventana.after_cancel(self._ajuste_grafico_pendiente)
        self._ajuste_grafico_pendiente = self.ctx.ventana.after(80, self._ajustar_tamano_grafico)

    def _ajustar_tamano_grafico(self) -> None:
        self._ajuste_grafico_pendiente = None
        if self._canvas_kpi is None or not self._paneles_kpi:
            return
        indice = min(self.var_panel_kpi.get(), len(self._paneles_kpi) - 1)
        figura = self._paneles_kpi[indice][1]
        ancho = max(self._vista_grafico.winfo_width(), 320)
        alto_vista = max(self._vista_grafico.winfo_height(), 160)
        dpi = figura.get_dpi()
        alto = max(int(getattr(figura, "_alto_legible", 4.8) * dpi), alto_vista)
        actual = figura.get_size_inches()
        self._marco_lienzo.configure(width=ancho, height=alto)
        self._vista_grafico.itemconfigure(self._ventana_lienzo, width=ancho, height=alto)
        self._vista_grafico.configure(scrollregion=(0, 0, ancho, alto))
        if abs(actual[0] - ancho / dpi) > 0.04 or abs(actual[1] - alto / dpi) > 0.04:
            figura.set_size_inches(ancho / dpi, alto / dpi, forward=True)
            self._canvas_kpi.draw_idle()

    def _rueda_grafico(self, evento) -> None:
        self._vista_grafico.yview_scroll(int(-evento.delta / 120), "units")

    def _pintar_kpi(self, nodos: list[NodoIndicador]) -> None:
        hijos = self.tree_kpi.get_children()
        if hijos:
            self.tree_kpi.delete(*hijos)
        for nodo in nodos:
            self._insertar_nodo_kpi("", nodo)

    def _insertar_nodo_kpi(self, padre: str, nodo: NodoIndicador) -> None:
        item = self.tree_kpi.insert(
            padre,
            "end",
            text=nodo.titulo,
            values=(nodo.detalle, nodo.registros, nodo.porcentaje),
            open=True,
        )
        for hijo in nodo.hijos:
            self._insertar_nodo_kpi(item, hijo)

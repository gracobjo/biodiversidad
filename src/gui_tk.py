from __future__ import annotations

import threading
import time
import tkinter as tk
import webbrowser
from datetime import date
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import matplotlib

matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.pyplot import close as cerrar_figura

from database import get_session
from ingesta_gbif_sqlite import listar_especies_con_coordenadas
from exportacion_gbif import CARPETA_SALIDAS, exportar_csv, exportar_mapa_html
from kpis import FiltroKpi
from kpis.grafico import figuras_indicador
from kpis.vista import NodoIndicador, TEMAS, filas_indicador
from paises_gbif import buscar_paises
from models import Ocurrencia
from repository import BiodiversidadRepository

GBIF_API = "https://api.gbif.org/v1"
TAXON_LOBO = 5219173

EVIDENCIA = {
    "HUMAN_OBSERVATION": "Observación humana",
    "OBSERVATION": "Observación",
    "MACHINE_OBSERVATION": "Observación automática",
    "PRESERVED_SPECIMEN": "Ejemplar conservado",
    "LIVING_SPECIMEN": "Ejemplar vivo",
    "FOSSIL_SPECIMEN": "Fósil",
    "MATERIAL_SAMPLE": "Muestra de material",
    "MATERIAL_CITATION": "Cita de material",
}

VITALIDAD = {
    "ALIVE": "Vivo",
    "DEAD": "Muerto",
}


class BiodiversidadApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Biodiversidad GBIF")
        self.geometry("1180x740")
        self.minsize(980, 640)

        self._cola_logs: list[str] = []
        self._cola_ui: list = []
        self._cola_lock = threading.Lock()
        self._cancelar = threading.Event()
        self._bd_ok = False
        self._ocurrencias: list[Ocurrencia] = []
        self._total_filtro = 0
        self._mapa_taxones: dict[str, int] = {}
        self._taxones_kpi: list[tuple[int, str, str | None]] = []
        self._paises_en_bd: set[str] = set()
        self._orden_col = "anio"
        self._orden_desc = True
        self._kpi_ocupado = False
        self._canvas_kpi = None
        self._paneles_kpi: list = []
        self._tabla_kpi_visible = True
        self._kpi_repartido = False
        self._ajuste_grafico_pendiente = None

        self._construir_ui()
        self._procesar_cola_logs()
        self.after(200, self._arranque)

    def _construir_ui(self) -> None:
        estilo = ttk.Style(self)
        if "vista" in estilo.theme_names():
            estilo.theme_use("vista")

        barra_top = ttk.Frame(self, padding=(12, 8))
        barra_top.pack(fill="x")
        self.lbl_estado_bd = ttk.Label(barra_top, text="Conectando con MySQL...", font=("Segoe UI", 10, "bold"))
        self.lbl_estado_bd.pack(side="left")
        ttk.Button(barra_top, text="Actualizar conteos", command=self.refrescar_resumen_bd).pack(side="right")

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        notebook = self.notebook
        self.tab_consultar = ttk.Frame(notebook, padding=10)
        self.tab_indicadores = ttk.Frame(notebook, padding=10)
        self.tab_descarga = ttk.Frame(notebook, padding=10)
        notebook.add(self.tab_descarga, text="Traer datos de GBIF")
        notebook.add(self.tab_consultar, text="Consultar")
        notebook.add(self.tab_indicadores, text="Indicadores")
        self._construir_tab_consultar()
        self._construir_tab_indicadores()
        self._construir_tab_descarga()
        self._kpi_visto = False
        notebook.bind("<<NotebookTabChanged>>", self._al_abrir_indicadores)

    def _construir_tab_consultar(self) -> None:
        filtros = ttk.LabelFrame(self.tab_consultar, text="Filtros", padding=10)
        filtros.pack(fill="x", pady=(0, 8))

        ttk.Label(filtros, text="Especie:").grid(row=0, column=0, padx=(0, 4), pady=(0, 6), sticky="w")
        self.var_especie_filtro = tk.StringVar(value="Todas las especies")
        self.cb_especie_filtro = ttk.Combobox(
            filtros, textvariable=self.var_especie_filtro, values=("Todas las especies",), state="readonly", width=32
        )
        self.cb_especie_filtro.grid(row=0, column=1, padx=(0, 12), pady=(0, 6), sticky="w")
        self.cb_especie_filtro.bind("<<ComboboxSelected>>", lambda _e: self._actualizar_filtro_lobo())

        ttk.Label(filtros, text="País:").grid(row=0, column=2, padx=(0, 4), pady=(0, 6), sticky="w")
        self.var_pais = tk.StringVar(value="ES + PT")
        self.cb_pais = ttk.Combobox(
            filtros,
            textvariable=self.var_pais,
            values=("Todos", "ES + PT", "ES", "PT"),
            width=16,
        )
        self.cb_pais.grid(row=0, column=3, padx=(0, 12), pady=(0, 6), sticky="w")
        self.cb_pais.bind("<<ComboboxSelected>>", self._al_cambiar_pais)
        self.cb_pais.bind("<FocusOut>", self._al_cambiar_pais)
        self.cb_pais.bind("<Return>", lambda _e: self.ejecutar_consulta())

        ttk.Label(filtros, text="Desde:").grid(row=0, column=4, padx=(0, 4), pady=(0, 6), sticky="w")
        self.var_desde = tk.StringVar(value="2020")
        entrada_desde = ttk.Entry(filtros, textvariable=self.var_desde, width=12)
        entrada_desde.grid(row=0, column=5, padx=(0, 8), pady=(0, 6), sticky="w")
        entrada_desde.bind("<Return>", lambda _e: self.ejecutar_consulta())

        ttk.Label(filtros, text="Hasta:").grid(row=0, column=6, padx=(0, 4), pady=(0, 6), sticky="w")
        self.var_hasta = tk.StringVar(value="")
        entrada_hasta = ttk.Entry(filtros, textvariable=self.var_hasta, width=12)
        entrada_hasta.grid(row=0, column=7, padx=(0, 12), pady=(0, 6), sticky="w")
        entrada_hasta.bind("<Return>", lambda _e: self.ejecutar_consulta())

        ttk.Button(filtros, text="Consultar", command=self.ejecutar_consulta).grid(
            row=0, column=8, padx=(0, 6), pady=(0, 6), sticky="ew"
        )

        ttk.Label(filtros, text="Comunidad:").grid(row=1, column=0, padx=(0, 4), sticky="w")
        self.var_comunidad = tk.StringVar(value="Todas las comunidades")
        self.cb_comunidad = ttk.Combobox(
            filtros,
            textvariable=self.var_comunidad,
            values=("Todas las comunidades",),
            state="readonly",
            width=32,
        )
        self.cb_comunidad.grid(row=1, column=1, padx=(0, 12), sticky="w")

        ttk.Label(filtros, text="Máximo en tabla:").grid(row=1, column=2, padx=(0, 4), sticky="w")
        self.var_limite = tk.StringVar(value="200")
        entrada_limite = ttk.Entry(filtros, textvariable=self.var_limite, width=8)
        entrada_limite.grid(row=1, column=3, padx=(0, 12), sticky="w")
        entrada_limite.bind("<Return>", lambda _e: self.ejecutar_consulta())

        ttk.Label(filtros, text="Buscar en la tabla:").grid(row=1, column=4, padx=(0, 4), sticky="w")
        self.var_texto = tk.StringVar()
        self.var_texto.trace_add("write", lambda *_: self._pintar_filas())
        ttk.Entry(filtros, textvariable=self.var_texto, width=18).grid(row=1, column=5, padx=(0, 12), sticky="w")

        ttk.Button(filtros, text="Resumen por comunidad", command=self.mostrar_resumen_territorial).grid(
            row=1, column=6, columnspan=3, padx=(0, 6), sticky="ew"
        )

        self.var_solo_lobo = tk.BooleanVar(value=False)
        self.chk_lobo = ttk.Checkbutton(
            filtros,
            text="Excluir perro doméstico (dejar solo lobo)",
            variable=self.var_solo_lobo,
        )
        self.chk_lobo.grid(row=2, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Label(
            filtros,
            text="País: FR o ES, PT. Fecha: 2018, o 2018-03-01. El mismo valor en Desde y Hasta acota ese año o ese día. Hasta vacío llega hasta hoy.",
        ).grid(row=2, column=4, columnspan=5, sticky="w", pady=(8, 0))

        panel = ttk.Panedwindow(self.tab_consultar, orient="horizontal")
        panel.pack(fill="both", expand=True)

        marco_tabla = ttk.Frame(panel)
        columnas = (
            "key",
            "pais",
            "anio",
            "especie",
            "comunidad",
            "provincia",
            "evidencia",
            "foto",
            "dataset",
            "organizacion",
        )
        self.tree = ttk.Treeview(marco_tabla, columns=columnas, show="headings", selectmode="browse")
        encabezados = {
            "key": ("GBIF ID", 90),
            "pais": ("País", 46),
            "anio": ("Fecha", 88),
            "especie": ("Nombre científico", 170),
            "comunidad": ("Comunidad", 140),
            "provincia": ("Provincia", 120),
            "evidencia": ("Evidencia", 140),
            "foto": ("Foto", 46),
            "dataset": ("Dataset", 180),
            "organizacion": ("Organización", 160),
        }
        for col, (texto, ancho) in encabezados.items():
            self.tree.heading(col, text=texto, command=lambda c=col: self._ordenar_por(c))
            self.tree.column(col, width=ancho, anchor="w")
        scroll_y = ttk.Scrollbar(marco_tabla, orient="vertical", command=self.tree.yview)
        scroll_x = ttk.Scrollbar(marco_tabla, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        marco_tabla.rowconfigure(0, weight=1)
        marco_tabla.columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self._al_seleccionar)
        self.tree.bind("<Double-1>", self._al_doble_clic)

        ficha = ttk.LabelFrame(panel, text="Registro seleccionado", padding=10)
        self.lbl_ficha_titulo = ttk.Label(ficha, text="Selecciona una fila.", font=("Segoe UI", 11, "bold"), wraplength=250)
        self.lbl_ficha_titulo.pack(anchor="w")
        self.lbl_ficha_aviso = ttk.Label(ficha, text="", wraplength=250, foreground="#9b2226")
        self.lbl_ficha_aviso.pack(anchor="w", pady=(6, 0))
        self.lbl_ficha_cuerpo = ttk.Label(
            ficha,
            text="Doble clic en una fila abre la ficha en GBIF.",
            wraplength=250,
            justify="left",
        )
        self.lbl_ficha_cuerpo.pack(anchor="w", pady=(8, 0))
        panel.add(marco_tabla, weight=4)
        panel.add(ficha, weight=1)

        barra = ttk.Frame(self.tab_consultar, padding=(0, 8, 0, 0))
        barra.pack(fill="x")
        self.lbl_resultados = ttk.Label(barra, text="Todavía no hay una consulta.")
        self.lbl_resultados.pack(side="left")
        self.btn_foto = ttk.Button(barra, text="Abrir fotografía", command=self.abrir_imagen_seleccionada, state="disabled")
        self.btn_foto.pack(side="right", padx=(6, 0))
        ttk.Button(barra, text="Abrir ficha en GBIF", command=self.abrir_ficha_gbif_seleccionada).pack(side="right", padx=(6, 0))
        ttk.Button(barra, text="Ver mapa", command=self.ver_mapa).pack(side="right", padx=(6, 0))
        ttk.Button(barra, text="Exportar CSV", command=self.exportar_csv_visible).pack(side="right")

    def _construir_tab_indicadores(self) -> None:
        filtros = ttk.LabelFrame(self.tab_indicadores, text="Qué medir", padding=10)
        filtros.pack(fill="x", pady=(0, 8))

        ttk.Label(filtros, text="País:").grid(row=0, column=0, padx=(0, 4), sticky="w")
        self.var_pais_kpi = tk.StringVar(value="Todos")
        self.cb_pais_kpi = ttk.Combobox(filtros, textvariable=self.var_pais_kpi, values=("Todos", "ES + PT", "ES", "PT"), width=16)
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
        self._ventana_checks_especies = self._canvas_especies.create_window((0, 0), window=self._marco_checks_especies, anchor="nw")
        self._marco_checks_especies.bind("<Configure>", self._ajustar_scroll_especies)
        self._canvas_especies.bind("<Configure>", self._ancho_checks_especies)
        self._canvas_especies.configure(yscrollcommand=scroll_especies.set)
        self._canvas_especies.pack(side="left", fill="both", expand=True)
        scroll_especies.pack(side="left", fill="y")
        self._canvas_especies.bind("<MouseWheel>", self._rueda_especies)
        self._vars_especies_kpi: dict[str, tk.BooleanVar] = {}
        acciones = ttk.Frame(filtros)
        acciones.grid(row=2, column=7, sticky="ne", pady=(8, 0))
        ttk.Button(acciones, text="Quitar selección", command=self._limpiar_especies_kpi).pack(anchor="e")
        self.lbl_marcas_kpi = ttk.Label(acciones, text="Ninguna marcada")
        self.lbl_marcas_kpi.pack(anchor="e", pady=(6, 0))

        ttk.Label(
            filtros,
            text="Marca las casillas de las especies a comparar. Quitar selección las deja en blanco y entran todas las de la familia. Fecha: 2018, o 2018-03-01.",
        ).grid(row=3, column=0, columnspan=9, sticky="w", pady=(8, 0))

        self.cb_pais_kpi.bind("<<ComboboxSelected>>", self._al_cambiar_pais_kpi)

        cuerpo = ttk.Panedwindow(self.tab_indicadores, orient="horizontal")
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
            self.tab_indicadores,
            text="Un conteo de registros mide publicación, no abundancia.",
        )
        self.lbl_kpi.pack(anchor="w", pady=(8, 0))

    def _construir_tab_descarga(self) -> None:
        params = ttk.LabelFrame(self.tab_descarga, text="Qué descargar de GBIF", padding=10)
        params.pack(fill="x", pady=(0, 8))

        ttk.Label(params, text="Especie:").grid(row=0, column=0, padx=(0, 4), sticky="w")
        self.var_especie_ing = tk.StringVar(value="Canis lupus")
        ttk.Entry(params, textvariable=self.var_especie_ing, width=22).grid(row=0, column=1, padx=(0, 12))

        ttk.Label(params, text="Países:").grid(row=0, column=2, padx=(0, 4), sticky="w")
        self.var_paises_ing = tk.StringVar(value="ES,PT")
        ttk.Entry(params, textvariable=self.var_paises_ing, width=18).grid(row=0, column=3, padx=(0, 12))

        ttk.Label(params, text="Desde:").grid(row=0, column=4, padx=(0, 4), sticky="w")
        self.var_desde_ing = tk.StringVar(value="2020")
        ttk.Entry(params, textvariable=self.var_desde_ing, width=12).grid(row=0, column=5, padx=(0, 8))

        ttk.Label(params, text="Hasta:").grid(row=0, column=6, padx=(0, 4), sticky="w")
        self.var_hasta_ing = tk.StringVar(value="")
        ttk.Entry(params, textvariable=self.var_hasta_ing, width=12).grid(row=0, column=7, padx=(0, 12))

        ttk.Label(params, text="Máximo por país:").grid(row=1, column=0, padx=(0, 4), pady=(8, 0), sticky="w")
        self.var_max_ing = tk.StringVar(value="300")
        ttk.Entry(params, textvariable=self.var_max_ing, width=8).grid(row=1, column=1, padx=(0, 12), pady=(8, 0), sticky="w")

        self.btn_descargar = ttk.Button(params, text="Descargar de GBIF", command=self.iniciar_descarga)
        self.btn_descargar.grid(row=1, column=2, columnspan=2, padx=(0, 6), pady=(8, 0), sticky="w")
        self.btn_cancelar = ttk.Button(params, text="Cancelar", command=self._cancelar.set, state="disabled")
        self.btn_cancelar.grid(row=1, column=4, pady=(8, 0), sticky="w")
        self.btn_especies = ttk.Button(params, text="Cargar especies disponibles", command=self.cargar_especies_disponibles)
        self.btn_especies.grid(row=1, column=5, columnspan=2, padx=(8, 0), pady=(8, 0), sticky="w")
        ttk.Label(
            params,
            text="O busca el país por su nombre.",
        ).grid(row=1, column=7, columnspan=2, padx=(8, 0), pady=(8, 0), sticky="w")

        ttk.Label(params, text="Buscar país:").grid(row=2, column=0, padx=(0, 4), pady=(8, 0), sticky="w")
        self.var_buscar_pais = tk.StringVar()
        entrada_pais = ttk.Entry(params, textvariable=self.var_buscar_pais, width=28)
        entrada_pais.grid(row=2, column=1, columnspan=2, padx=(0, 12), pady=(8, 0), sticky="w")
        entrada_pais.bind("<KeyRelease>", self._filtrar_paises_gbif)
        ttk.Label(params, text="Pulsa una fila para añadir el código a Países.").grid(
            row=2, column=3, columnspan=5, padx=(0, 4), pady=(8, 0), sticky="w"
        )

        como = ttk.Label(
            self.tab_descarga,
            text=(
                "Cómo se traen: el nombre se resuelve en /v1/species/match. "
                "Por cada país se pagina /v1/occurrence/search, solo con coordenadas y con el periodo de arriba, "
                "hasta el máximo. Después se piden la organización y el dataset de esos registros "
                "y se guardan en MySQL el taxón, las organizaciones, los datasets y las ocurrencias. "
                "Cargar especies disponibles lista hasta cinco especies de cada clase con coordenadas "
                "para esos países y ese periodo. Pulsa una fila para rellenar Especie."
            ),
            wraplength=1080,
            justify="left",
        )
        como.pack(fill="x", pady=(0, 8))

        marco_paises = ttk.LabelFrame(self.tab_descarga, text="Países que admite GBIF", padding=8)
        marco_paises.pack(fill="x", pady=(0, 8))
        self.tree_paises = ttk.Treeview(
            marco_paises,
            columns=("codigo", "espanol", "ingles"),
            show="headings",
            selectmode="browse",
            height=5,
        )
        for col, texto, ancho in (
            ("codigo", "Código", 70),
            ("espanol", "Nombre", 280),
            ("ingles", "Nombre en GBIF", 280),
        ):
            self.tree_paises.heading(col, text=texto)
            self.tree_paises.column(col, width=ancho, anchor="w")
        scroll_paises = ttk.Scrollbar(marco_paises, orient="vertical", command=self.tree_paises.yview)
        self.tree_paises.configure(yscrollcommand=scroll_paises.set)
        self.tree_paises.pack(side="left", fill="x", expand=True)
        scroll_paises.pack(side="right", fill="y")
        self.tree_paises.insert("", "end", iid="vacio", values=("", "Escribe Alemania, France o DE.", ""))
        self.tree_paises.bind("<<TreeviewSelect>>", self._anadir_pais_gbif)

        marco_especies = ttk.LabelFrame(self.tab_descarga, text="Especies con coordenadas", padding=8)
        marco_especies.pack(fill="both", expand=True, pady=(0, 8))
        columnas_esp = ("clase", "familia", "especie", "registros")
        self.tree_especies = ttk.Treeview(marco_especies, columns=columnas_esp, show="headings", selectmode="browse", height=8)
        for col, texto, ancho in (
            ("clase", "Clase", 140),
            ("familia", "Familia", 160),
            ("especie", "Especie", 220),
            ("registros", "Con coordenadas", 120),
        ):
            self.tree_especies.heading(col, text=texto)
            self.tree_especies.column(col, width=ancho, anchor="w")
        self.tree_especies.column("registros", anchor="e")
        scroll_esp = ttk.Scrollbar(marco_especies, orient="vertical", command=self.tree_especies.yview)
        self.tree_especies.configure(yscrollcommand=scroll_esp.set)
        self.tree_especies.pack(side="left", fill="both", expand=True)
        scroll_esp.pack(side="right", fill="y")
        self.tree_especies.insert("", "end", iid="vacio", values=("", "", "Pulsa Cargar especies disponibles.", ""))
        self.tree_especies.bind("<<TreeviewSelect>>", self._usar_especie_catalogo)

        progreso = ttk.Frame(self.tab_descarga)
        progreso.pack(fill="x", pady=(0, 8))
        self.lbl_progreso = ttk.Label(progreso, text="Sin descarga en curso.")
        self.lbl_progreso.pack(anchor="w")
        self.barra_progreso = ttk.Progressbar(progreso, mode="determinate")
        self.barra_progreso.pack(fill="x", pady=(4, 0))

        marco_log = ttk.LabelFrame(self.tab_descarga, text="Detalle de la descarga", padding=8)
        marco_log.pack(fill="both", expand=True)
        self.txt_log = tk.Text(marco_log, wrap="word", font=("Consolas", 9), state="disabled")
        scroll_log = ttk.Scrollbar(marco_log, orient="vertical", command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=scroll_log.set)
        self.txt_log.pack(side="left", fill="both", expand=True)
        scroll_log.pack(side="right", fill="y")

    def _arranque(self) -> None:
        self.refrescar_resumen_bd()
        if self._bd_ok:
            self.ejecutar_consulta()

    def _paises_seleccionados(self, origen: tk.StringVar | None = None) -> tuple[str, ...] | None:
        texto = (origen or self.var_pais).get().strip()
        if not texto or texto.casefold() == "todos":
            return None
        compacto = texto.upper().replace(" ", "")
        if compacto in {"ES+PT", "ES,PT", "PT,ES"}:
            return ("ES", "PT")
        codigos: list[str] = []
        for parte in texto.replace(";", ",").replace("+", ",").split(","):
            codigo = parte.strip().upper()
            if not codigo:
                continue
            if len(codigo) != 2 or not codigo.isalpha():
                raise ValueError(
                    f"«{parte.strip()}» no es un código de país de dos letras. "
                    "Ejemplos: FR, o ES, PT. Todos deja el país sin filtrar."
                )
            codigos.append(codigo)
        return tuple(dict.fromkeys(codigos)) or None

    def _al_cambiar_pais(self, _evento=None) -> None:
        try:
            self._paises_seleccionados()
        except ValueError:
            return
        try:
            self._actualizar_lista_comunidades()
        except Exception:
            return

    def _leer_cota(self, texto: str, etiqueta: str) -> tuple[date, bool] | None:
        """Devuelve la fecha y si el usuario escribió solo un año."""
        texto = texto.strip()
        if not texto:
            return None
        if len(texto) == 4 and texto.isdigit():
            anio = int(texto)
            if not 1500 <= anio <= 2100:
                raise ValueError(f"{etiqueta} tiene que estar entre 1500 y 2100.")
            return date(anio, 1, 1), True
        if len(texto) == 10 and texto[4] == "-" and texto[7] == "-":
            try:
                return date.fromisoformat(texto), False
            except ValueError:
                pass
        raise ValueError(f"{etiqueta}: escribe un año (2018) o una fecha (2018-03-01).")

    def _intervalo(self, var_desde: tk.StringVar, var_hasta: tk.StringVar) -> dict[str, Any]:
        desde = self._leer_cota(var_desde.get(), "Desde")
        hasta = self._leer_cota(var_hasta.get(), "Hasta")
        if desde and hasta:
            inicio = desde[0] if not desde[1] else date(desde[0].year, 1, 1)
            fin = hasta[0] if not hasta[1] else date(hasta[0].year, 12, 31)
            if inicio > fin:
                raise ValueError("Desde es posterior a Hasta.")
        solo_anios = (desde is None or desde[1]) and (hasta is None or hasta[1])
        if solo_anios:
            return {
                "anio_min": desde[0].year if desde else None,
                "anio_max": hasta[0].year if hasta else None,
                "fecha_desde": None,
                "fecha_hasta": None,
            }
        return {
            "anio_min": None,
            "anio_max": None,
            "fecha_desde": desde[0] if desde and not desde[1] else (date(desde[0].year, 1, 1) if desde else None),
            "fecha_hasta": hasta[0] if hasta and not hasta[1] else (date(hasta[0].year, 12, 31) if hasta else None),
        }

    def _filtro_gbif(self, var_desde: tk.StringVar, var_hasta: tk.StringVar) -> dict[str, str]:
        intervalo = self._intervalo(var_desde, var_hasta)
        if intervalo["fecha_desde"] or intervalo["fecha_hasta"]:
            inicio = intervalo["fecha_desde"] or date(1600, 1, 1)
            fin = intervalo["fecha_hasta"] or date.today()
            return {"eventDate": f"{inicio.isoformat()},{fin.isoformat()}"}
        if intervalo["anio_min"] is None and intervalo["anio_max"] is None:
            return {}
        inicio = intervalo["anio_min"] if intervalo["anio_min"] is not None else 1600
        fin = intervalo["anio_max"] if intervalo["anio_max"] is not None else date.today().year
        if inicio == fin:
            return {"year": str(inicio)}
        return {"year": f"{inicio},{fin}"}

    def _especie_permite_filtro_lobo(self, nombre: str | None = None) -> bool:
        nombre = self.var_especie_filtro.get() if nombre is None else nombre
        if nombre == "Todas las especies":
            return True
        if self._mapa_taxones.get(nombre) == TAXON_LOBO:
            return True
        return nombre.lower().startswith("canis lupus")

    def _actualizar_filtro_lobo(self) -> None:
        if self._especie_permite_filtro_lobo():
            self.chk_lobo.grid()
        else:
            self.chk_lobo.grid_remove()

    def _especies_kpi_seleccionadas(self) -> list[str]:
        return [nombre for nombre, variable in self._vars_especies_kpi.items() if variable.get()]

    def _es_canis_lupus(self, nombre: str) -> bool:
        if self._mapa_taxones.get(nombre) == TAXON_LOBO:
            return True
        return nombre.lower().startswith("canis lupus")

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
        familias = sorted({familia or "Sin familia" for _, _, familia in self._taxones_kpi})
        opciones = ["Todas las familias", *familias]
        self.cb_familia_kpi["values"] = opciones
        if self.var_familia_kpi.get() not in opciones:
            self.var_familia_kpi.set("Todas las familias")

    def _rellenar_especies_kpi(self) -> None:
        marcadas = set(self._especies_kpi_seleccionadas())
        for hijo in self._marco_checks_especies.winfo_children():
            hijo.destroy()
        self._vars_especies_kpi = {}
        familia = self.var_familia_kpi.get()
        for _clave, nombre, familia_taxon in self._taxones_kpi:
            etiqueta = familia_taxon or "Sin familia"
            if familia not in ("", "Todas las familias") and etiqueta != familia:
                continue
            variable = tk.BooleanVar(value=nombre in marcadas)
            self._vars_especies_kpi[nombre] = variable
            casilla = ttk.Checkbutton(
                self._marco_checks_especies,
                text=nombre,
                variable=variable,
                command=self._actualizar_filtro_lobo_kpi,
            )
            casilla.pack(anchor="w")
            casilla.bind("<MouseWheel>", self._rueda_especies)
        self._actualizar_filtro_lobo_kpi()

    def _al_cambiar_pais_kpi(self, _evento=None) -> None:
        self._recargar_territorio_kpi()

    def _al_cambiar_comunidad_kpi(self, _evento=None) -> None:
        self.var_provincia_kpi.set("Todas las provincias")
        self._recargar_territorio_kpi()

    def _recargar_territorio_kpi(self) -> None:
        if not self._bd_ok:
            return
        with get_session() as session:
            self._actualizar_territorio_kpi(BiodiversidadRepository(session))

    def _actualizar_territorio_kpi(self, repo: BiodiversidadRepository) -> None:
        try:
            paises = self._paises_seleccionados(self.var_pais_kpi)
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

    def _actualizar_filtro_lobo_kpi(self) -> None:
        nombres = self._especies_kpi_seleccionadas()
        if nombres:
            visible = all(self._es_canis_lupus(nombre) for nombre in nombres)
        else:
            familia = self.var_familia_kpi.get()
            visible = familia in ("", "Todas las familias", "Canidae")
        if visible:
            self.chk_lobo_kpi.grid()
        else:
            self.var_lobo_kpi.set(False)
            self.chk_lobo_kpi.grid_remove()
        marcas = len(self._especies_kpi_seleccionadas())
        if marcas == 0:
            texto = "Ninguna marcada"
        elif marcas == 1:
            texto = "1 marcada"
        else:
            texto = f"{marcas} marcadas"
        self.lbl_marcas_kpi.config(text=texto)

    def _filtro_kpi(self) -> FiltroKpi:
        nombres = self._especies_kpi_seleccionadas()
        claves = tuple(self._mapa_taxones[nombre] for nombre in nombres if nombre in self._mapa_taxones)
        familia = self.var_familia_kpi.get().strip()
        if familia in ("", "Todas las familias"):
            familia = None
        comunidad = self.var_comunidad_kpi.get().strip()
        if comunidad in ("", "Todas las comunidades"):
            comunidad = None
        provincia = self.var_provincia_kpi.get().strip()
        if provincia in ("", "Todas las provincias"):
            provincia = None
        solo_lobo = self.var_lobo_kpi.get() and (
            not nombres or all(self._es_canis_lupus(nombre) for nombre in nombres)
        )
        intervalo = self._intervalo(self.var_desde_kpi, self.var_hasta_kpi)
        return FiltroKpi(
            paises=self._paises_seleccionados(self.var_pais_kpi),
            anio_min=intervalo["anio_min"],
            anio_max=intervalo["anio_max"],
            fecha_desde=intervalo["fecha_desde"],
            fecha_hasta=intervalo["fecha_hasta"],
            comunidad=comunidad,
            provincia=provincia,
            taxon_keys=claves or None,
            familia=None if claves else familia,
            solo_lobo_silvestre=solo_lobo,
        )

    def _al_abrir_indicadores(self, _evento=None) -> None:
        if self._kpi_visto:
            return
        if self.notebook.select() != str(self.tab_indicadores):
            return
        self._kpi_visto = True
        self.temas_kpi.selection_set("volumen")
        if not self.tree_kpi.get_children() or self.tree_kpi.item(self.tree_kpi.get_children()[0], "text") == "Elige un tema a la izquierda.":
            self.calcular_indicadores()

    def calcular_indicadores(self) -> None:
        if self._kpi_ocupado:
            return
        seleccion = self.temas_kpi.selection()
        if not seleccion:
            self.lbl_kpi.config(text="Elige un tema a la izquierda.")
            return
        try:
            filtro = self._filtro_kpi()
        except ValueError as exc:
            messagebox.showwarning("Revisa el filtro", str(exc))
            return
        if not self._bd_ok:
            self.refrescar_resumen_bd()
            if not self._bd_ok:
                return
        self._kpi_ocupado = True
        self.configure(cursor="watch")
        self.lbl_kpi.config(text="Calculando...")
        self.update_idletasks()
        try:
            with get_session() as session:
                nodos, estado = filas_indicador(seleccion[0], session, filtro)
                paneles = figuras_indicador(seleccion[0], session, filtro)
        except Exception as exc:
            self.lbl_kpi.config(text="No se pudo calcular el indicador.")
            messagebox.showerror("Indicadores", str(exc))
            return
        finally:
            self._kpi_ocupado = False
            self.configure(cursor="")
        self._pintar_kpi(nodos)
        self._mostrar_paneles(paneles)
        self.lbl_kpi.config(text=estado)
        self.after_idle(self._repartir_paneles_kpi)

    def _alternar_tabla_kpi(self) -> None:
        if self._tabla_kpi_visible:
            self.marco_derecha_kpi.forget(self.marco_tabla_kpi)
            self._tabla_kpi_visible = False
            self.btn_tabla_kpi.config(text="Mostrar datos")
        else:
            self.marco_derecha_kpi.insert(0, self.marco_tabla_kpi, weight=1)
            self._tabla_kpi_visible = True
            self.btn_tabla_kpi.config(text="Contraer datos")
            self.after_idle(self._poner_tabla_corta)
        self.after(60, self._ajustar_tamano_grafico)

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
        self.after_idle(self._ajustar_tamano_grafico)

    def _al_redimensionar_grafico(self, _evento=None) -> None:
        if self._ajuste_grafico_pendiente is not None:
            self.after_cancel(self._ajuste_grafico_pendiente)
        self._ajuste_grafico_pendiente = self.after(80, self._ajustar_tamano_grafico)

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

    def _leer_limite(self) -> int:
        texto = self.var_limite.get().strip()
        if not texto.isdigit() or int(texto) < 1:
            raise ValueError("El máximo de la tabla tiene que ser un número entero mayor que cero.")
        return int(texto)

    def _parametros_consulta(self) -> dict[str, Any]:
        especie = self.var_especie_filtro.get()
        taxon_key = self._mapa_taxones.get(especie)
        solo_lobo = self.var_solo_lobo.get() and self._especie_permite_filtro_lobo()
        if solo_lobo and taxon_key not in (None, TAXON_LOBO):
            solo_lobo = False
        comunidad = self.var_comunidad.get().strip()
        if not comunidad or comunidad == "Todas las comunidades":
            comunidad = None
        return {
            "paises": self._paises_seleccionados(),
            "solo_lobo_silvestre": solo_lobo,
            "comunidad": comunidad,
            "taxon_key": taxon_key,
            "limite": self._leer_limite(),
            **self._intervalo(self.var_desde, self.var_hasta),
        }

    def _actualizar_lista_comunidades(self, repo_existente: BiodiversidadRepository | None = None) -> None:
        try:
            paises = self._paises_seleccionados()
        except ValueError:
            return
        if repo_existente is not None:
            comunidades = repo_existente.listar_comunidades(paises=paises)
        else:
            with get_session() as session:
                comunidades = BiodiversidadRepository(session).listar_comunidades(paises=paises)
        opciones = ["Todas las comunidades", *comunidades]
        self.cb_comunidad["values"] = opciones
        if self.var_comunidad.get() not in opciones:
            self.var_comunidad.set("Todas las comunidades")

    def refrescar_resumen_bd(self) -> None:
        try:
            with get_session() as session:
                repo = BiodiversidadRepository(session)
                conteos = repo.resumen_conteo_tablas()
                taxones = repo.listar_taxones()
                self._taxones_kpi = repo.listar_taxones_con_familia()
                self._paises_en_bd = set(repo.listar_paises())
                opciones_pais = ["Todos", "ES + PT", *sorted(self._paises_en_bd)]
                self.cb_pais["values"] = opciones_pais
                self.cb_pais_kpi["values"] = opciones_pais
                self._actualizar_lista_comunidades(repo_existente=repo)
                self._actualizar_territorio_kpi(repo)
            self._mapa_taxones = {nombre: clave for clave, nombre in taxones}
            opciones = ["Todas las especies", *self._mapa_taxones.keys()]
            self.cb_especie_filtro["values"] = opciones
            if self.var_especie_filtro.get() not in opciones:
                self.var_especie_filtro.set("Todas las especies")
            self._rellenar_familias_kpi()
            self._rellenar_especies_kpi()
            self._actualizar_filtro_lobo()
            self._bd_ok = True
            self.lbl_estado_bd.config(
                text=(
                    f"MySQL conectada · {conteos['ocurrencias']:,} ocurrencias"
                    f" · {conteos['datasets']:,} datasets"
                )
            )
        except Exception:
            self._bd_ok = False
            self.lbl_estado_bd.config(text="Sin conexión con MySQL. Comprueba el servidor y el archivo .env.")

    def ejecutar_consulta(self) -> None:
        try:
            parametros = self._parametros_consulta()
        except ValueError as exc:
            messagebox.showwarning("Revisa el filtro", str(exc))
            return
        if not self._bd_ok:
            self.refrescar_resumen_bd()
            if not self._bd_ok:
                return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            with get_session() as session:
                repo = BiodiversidadRepository(session)
                self._total_filtro = repo.contar_ocurrencias(
                    paises=parametros["paises"],
                    solo_lobo_silvestre=parametros["solo_lobo_silvestre"],
                    anio_min=parametros["anio_min"],
                    anio_max=parametros["anio_max"],
                    fecha_desde=parametros["fecha_desde"],
                    fecha_hasta=parametros["fecha_hasta"],
                    comunidad=parametros["comunidad"],
                    taxon_key=parametros["taxon_key"],
                )
                self._ocurrencias = list(
                    repo.buscar_ocurrencias(
                        paises=parametros["paises"],
                        solo_lobo_silvestre=parametros["solo_lobo_silvestre"],
                        anio_min=parametros["anio_min"],
                        anio_max=parametros["anio_max"],
                        fecha_desde=parametros["fecha_desde"],
                        fecha_hasta=parametros["fecha_hasta"],
                        comunidad=parametros["comunidad"],
                        taxon_key=parametros["taxon_key"],
                        limite=parametros["limite"],
                    )
                )
            self._pintar_filas()
        except Exception as exc:
            messagebox.showerror("No se pudo consultar", str(exc))
        finally:
            self.configure(cursor="")

    def _texto_fila(self, occ: Ocurrencia) -> str:
        dataset = occ.dataset.title if occ.dataset else ""
        organizacion = occ.organizacion.title if occ.organizacion else ""
        return " ".join(
            parte
            for parte in (
                occ.scientific_name,
                occ.comunidad_gadm,
                occ.provincia_gadm,
                dataset,
                organizacion,
                str(occ.occurrence_key),
            )
            if parte
        ).casefold()

    def _filas_visibles(self) -> list[Ocurrencia]:
        texto = self.var_texto.get().strip().casefold()
        filas = [occ for occ in self._ocurrencias if not texto or texto in self._texto_fila(occ)]

        def clave(occ: Ocurrencia):
            valores = {
                "key": occ.occurrence_key or 0,
                "pais": occ.country_code or "",
                "anio": (occ.year or 0) * 10000 + (occ.month or 0) * 100 + (occ.day or 0),
                "especie": occ.scientific_name or "",
                "comunidad": occ.comunidad_gadm or "",
                "provincia": occ.provincia_gadm or "",
                "evidencia": occ.basis_of_record or "",
                "foto": 1 if occ.url_primera_imagen else 0,
                "dataset": occ.dataset.title if occ.dataset else "",
                "organizacion": occ.organizacion.title if occ.organizacion else "",
            }
            return valores[self._orden_col]

        filas.sort(key=clave, reverse=self._orden_desc)
        return filas

    def _ordenar_por(self, columna: str) -> None:
        if self._orden_col == columna:
            self._orden_desc = not self._orden_desc
        else:
            self._orden_col = columna
            self._orden_desc = columna in {"key", "anio", "foto"}
        self._pintar_filas()

    def _pintar_filas(self) -> None:
        visibles = self._filas_visibles()
        seleccion = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for occ in visibles:
            self.tree.insert(
                "",
                "end",
                iid=str(occ.occurrence_key),
                values=(
                    occ.occurrence_key,
                    occ.country_code or "",
                    self._fecha_registro(occ),
                    occ.scientific_name or "",
                    occ.comunidad_gadm or "",
                    occ.provincia_gadm or "",
                    EVIDENCIA.get(occ.basis_of_record or "", occ.basis_of_record or ""),
                    "Sí" if occ.url_primera_imagen else "No",
                    occ.dataset.title if occ.dataset else "",
                    occ.organizacion.title if occ.organizacion else "",
                ),
            )
        if seleccion and self.tree.exists(seleccion[0]):
            self.tree.selection_set(seleccion[0])
            self.tree.see(seleccion[0])
        else:
            self._mostrar_ficha(None)
        self._actualizar_contador(len(visibles))

    def _actualizar_contador(self, visibles: int) -> None:
        cargados = len(self._ocurrencias)
        total = self._total_filtro
        if cargados == 0:
            aviso = ""
            try:
                paises = self._paises_seleccionados() or ()
            except ValueError:
                paises = ()
            ausentes = [pais for pais in paises if pais not in self._paises_en_bd]
            if ausentes:
                aviso = (
                    f" {', '.join(ausentes)} no está en MySQL: descárgalo en Traer datos de GBIF."
                )
            self.lbl_resultados.config(text=f"0 de {total:,} con estos filtros.{aviso}")
            return
        if self.var_texto.get().strip() and visibles != cargados:
            texto = f"{visibles:,} en pantalla · {cargados:,} cargados de {total:,} con estos filtros."
        elif cargados < total:
            texto = f"{cargados:,} de {total:,} con estos filtros. Sube el máximo de la tabla para ver más."
        else:
            texto = f"{total:,} registros con estos filtros."
        self.lbl_resultados.config(text=texto)

    def _ocurrencia_seleccionada(self) -> Ocurrencia | None:
        seleccion = self.tree.selection()
        if not seleccion:
            return None
        clave = int(seleccion[0])
        return next((occ for occ in self._ocurrencias if occ.occurrence_key == clave), None)

    def _al_seleccionar(self, _evento=None) -> None:
        occ = self._ocurrencia_seleccionada()
        self._mostrar_ficha(occ)
        if occ and occ.url_primera_imagen:
            self.btn_foto.state(["!disabled"])
        else:
            self.btn_foto.state(["disabled"])

    def _al_doble_clic(self, evento) -> None:
        if self.tree.identify_region(evento.x, evento.y) != "cell":
            return
        self.abrir_ficha_gbif_seleccionada()

    def _mostrar_ficha(self, occ: Ocurrencia | None) -> None:
        if occ is None:
            self.lbl_ficha_titulo.config(text="Selecciona una fila.")
            self.lbl_ficha_aviso.config(text="")
            self.lbl_ficha_cuerpo.config(text="Doble clic en una fila abre la ficha en GBIF.")
            self.btn_foto.state(["disabled"])
            return
        self.lbl_ficha_titulo.config(text=occ.scientific_name or "Sin nombre")
        aviso = ""
        epiteto = (occ.specific_epithet or "").lower()
        infra = (occ.infraspecific_epithet or "").lower()
        if epiteto == "familiaris" or infra == "familiaris":
            aviso = "Perro doméstico (Canis familiaris), no lobo silvestre."
        self.lbl_ficha_aviso.config(text=aviso)
        evidencia = EVIDENCIA.get(occ.basis_of_record or "", occ.basis_of_record or "Sin evidencia")
        vitalidad = VITALIDAD.get(occ.vitality or "", occ.vitality or "")
        lineas = [
            f"{occ.country_code or '—'} · {self._fecha_registro(occ)}",
            " · ".join(parte for parte in (occ.comunidad_gadm, occ.provincia_gadm) if parte) or "Sin comunidad",
            evidencia + (f" · {vitalidad}" if vitalidad else ""),
            occ.locality or "",
            f"Dataset: {occ.dataset.title}" if occ.dataset else "Dataset no cargado",
            f"Organización: {occ.organizacion.title}" if occ.organizacion else "",
            "Con fotografía" if occ.url_primera_imagen else "Sin fotografía",
        ]
        if occ.habitat_json:
            lineas.append(f"Hábitat: {occ.habitat_json}")
        self.lbl_ficha_cuerpo.config(text="\n".join(linea for linea in lineas if linea))

    def _fecha_registro(self, occ: Ocurrencia) -> str:
        if occ.year and occ.month and occ.day:
            return f"{occ.year:04d}-{occ.month:02d}-{occ.day:02d}"
        if occ.year and occ.month:
            return f"{occ.year:04d}-{occ.month:02d}"
        if occ.year:
            return str(occ.year)
        return "fecha desconocida"

    def _avisar_sin_seleccion(self) -> Ocurrencia | None:
        occ = self._ocurrencia_seleccionada()
        if occ is None:
            messagebox.showinfo("Selecciona un registro", "Elige una fila de la tabla.")
        return occ

    def abrir_ficha_gbif_seleccionada(self) -> None:
        occ = self._avisar_sin_seleccion()
        if occ is None:
            return
        webbrowser.open(occ.gbif_url or f"https://www.gbif.org/occurrence/{occ.occurrence_key}")

    def abrir_imagen_seleccionada(self) -> None:
        occ = self._avisar_sin_seleccion()
        if occ is None:
            return
        if occ.url_primera_imagen:
            webbrowser.open(occ.url_primera_imagen)
        else:
            messagebox.showinfo("Sin fotografía", "Este registro no tiene fotografía.")

    def _tabla_visible(self) -> pd.DataFrame:
        filas = []
        for occ in self._filas_visibles():
            filas.append(
                {
                    "occurrence_key": occ.occurrence_key,
                    "scientificName": occ.scientific_name,
                    "countryCode": occ.country_code,
                    "year": occ.year,
                    "comunidad_gadm": occ.comunidad_gadm,
                    "provincia_gadm": occ.provincia_gadm,
                    "basisOfRecord": occ.basis_of_record,
                    "vitality": occ.vitality,
                    "decimalLatitude": occ.decimal_latitude,
                    "decimalLongitude": occ.decimal_longitude,
                    "url_imagen": occ.url_primera_imagen,
                    "gbif_url": occ.gbif_url or f"https://www.gbif.org/occurrence/{occ.occurrence_key}",
                    "dataset": occ.dataset.title if occ.dataset else None,
                    "organizacion": occ.organizacion.title if occ.organizacion else None,
                }
            )
        return pd.DataFrame(filas)

    def _especie_exportacion(self) -> str | None:
        nombre = self.var_especie_filtro.get()
        return None if nombre == "Todas las especies" else nombre

    def exportar_csv_visible(self) -> None:
        tabla = self._tabla_visible()
        if tabla.empty:
            messagebox.showinfo("Nada que exportar", "La consulta no tiene filas en pantalla.")
            return
        destino = CARPETA_SALIDAS / "consulta_gbif.csv"
        exportar_csv(tabla, destino, especie=self._especie_exportacion())
        messagebox.showinfo("CSV guardado", f"Se ha guardado {len(tabla):,} filas en\n{destino}")

    def ver_mapa(self) -> None:
        tabla = self._tabla_visible()
        if tabla.empty:
            messagebox.showinfo("Nada que mapear", "La consulta no tiene filas en pantalla.")
            return
        destino = CARPETA_SALIDAS / "mapa_consulta_gbif.html"
        try:
            ruta, puntos, recortado = exportar_mapa_html(tabla, destino, especie=self._especie_exportacion())
        except ValueError as exc:
            messagebox.showinfo("Sin coordenadas", str(exc))
            return
        except Exception as exc:
            messagebox.showerror("No se pudo crear el mapa", str(exc))
            return
        webbrowser.open(Path(ruta).resolve().as_uri())
        if recortado:
            messagebox.showinfo(
                "Mapa abierto",
                f"El mapa muestra los primeros {puntos:,} puntos de la tabla. El HTML está en\n{ruta}",
            )

    def mostrar_resumen_territorial(self) -> None:
        paises = self._paises_seleccionados()
        try:
            with get_session() as session:
                repo = BiodiversidadRepository(session)
                filas = []
                for pais in paises:
                    filas.extend((pais, *fila) for fila in repo.conteo_por_comunidad(pais=pais))
        except Exception as exc:
            messagebox.showerror("No se pudo resumir", str(exc))
            return
        if not filas:
            messagebox.showinfo("Sin datos", "No hay ocurrencias para ese país.")
            return
        ventana = tk.Toplevel(self)
        ventana.title("Resumen por comunidad")
        ventana.geometry("720x440")
        ventana.transient(self)
        tabla = ttk.Treeview(ventana, columns=("pais", "comunidad", "evidencia", "total"), show="headings")
        for col, texto, ancho in (
            ("pais", "País", 50),
            ("comunidad", "Comunidad", 240),
            ("evidencia", "Evidencia", 220),
            ("total", "Registros", 90),
        ):
            tabla.heading(col, text=texto)
            tabla.column(col, width=ancho, anchor="w")
        for pais, comunidad, evidencia, total in filas:
            tabla.insert("", "end", values=(pais, comunidad, EVIDENCIA.get(evidencia, evidencia), total))
        scroll = ttk.Scrollbar(ventana, orient="vertical", command=tabla.yview)
        tabla.configure(yscrollcommand=scroll.set)
        tabla.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def _log(self, mensaje: str) -> None:
        with self._cola_lock:
            self._cola_logs.append(mensaje)

    def _en_principal(self, accion) -> None:
        with self._cola_lock:
            self._cola_ui.append(accion)

    def _procesar_cola_logs(self) -> None:
        with self._cola_lock:
            pendientes = self._cola_logs[:]
            self._cola_logs.clear()
            tareas = self._cola_ui[:]
            self._cola_ui.clear()
        if pendientes:
            self.txt_log.configure(state="normal")
            for msg in pendientes:
                self.txt_log.insert("end", msg + "\n")
            self.txt_log.see("end")
            self.txt_log.configure(state="disabled")
        for tarea in tareas:
            tarea()
        self.after(150, self._procesar_cola_logs)

    def _poner_progreso(self, valor: int, maximo: int, texto: str) -> None:
        def aplicar() -> None:
            self.barra_progreso.configure(maximum=max(maximo, 1), value=min(valor, max(maximo, 1)))
            self.lbl_progreso.configure(text=texto)

        self._en_principal(aplicar)

    def _paises_ingesta(self) -> list[str]:
        paises = [p.strip().upper() for p in self.var_paises_ing.get().split(",") if p.strip()]
        if not paises:
            raise ValueError("Indica al menos un código de país, por ejemplo FR o ES, PT.")
        if any(len(pais) != 2 or not pais.isalpha() for pais in paises):
            raise ValueError("Cada país es un código de dos letras: FR, IT, MA, ES.")
        return paises

    def _filtrar_paises_gbif(self, _evento=None) -> None:
        hijos = self.tree_paises.get_children()
        if hijos:
            self.tree_paises.delete(*hijos)
        texto = self.var_buscar_pais.get().strip()
        if not texto:
            self.tree_paises.insert("", "end", iid="vacio", values=("", "Escribe Alemania, France o DE.", ""))
            return
        filas = buscar_paises(texto)
        if not filas:
            self.tree_paises.insert("", "end", iid="vacio", values=("", "Ningún país coincide.", ""))
            return
        for codigo, espanol, ingles in filas:
            self.tree_paises.insert("", "end", iid=codigo, values=(codigo, espanol, ingles))

    def _anadir_pais_gbif(self, _evento=None) -> None:
        seleccion = self.tree_paises.selection()
        if not seleccion or seleccion[0] == "vacio":
            return
        codigo = seleccion[0]
        actuales = [parte.strip().upper() for parte in self.var_paises_ing.get().split(",") if parte.strip()]
        if codigo not in actuales:
            actuales.append(codigo)
        self.var_paises_ing.set(",".join(actuales))

    def _usar_especie_catalogo(self, _evento=None) -> None:
        seleccion = self.tree_especies.selection()
        if not seleccion or seleccion[0] == "vacio":
            return
        nombre = self.tree_especies.set(seleccion[0], "especie")
        if nombre:
            self.var_especie_ing.set(nombre)

    def cargar_especies_disponibles(self) -> None:
        try:
            paises = self._paises_ingesta()
            filtro = self._filtro_gbif(self.var_desde_ing, self.var_hasta_ing)
        except ValueError as exc:
            messagebox.showwarning("Revisa el filtro", str(exc))
            return
        self.btn_especies.configure(state="disabled")
        self.btn_descargar.configure(state="disabled")
        self._poner_progreso(0, 1, "Buscando especies con coordenadas en GBIF...")
        hilo = threading.Thread(target=self._worker_especies, args=(paises, filtro), daemon=True)
        hilo.start()

    def _worker_especies(self, paises: list[str], filtro: dict[str, str]) -> None:
        try:
            especies = listar_especies_con_coordenadas(
                paises=paises,
                year_range=filtro.get("year"),
                event_date=filtro.get("eventDate"),
                on_progreso=lambda mensaje: self._en_principal(
                    lambda texto=mensaje: self.lbl_progreso.configure(text=texto)
                ),
            )
            self._en_principal(lambda: self._pintar_especies(especies, paises, filtro))
        except Exception as exc:
            error = str(exc)
            self._en_principal(lambda mensaje=error: messagebox.showerror("Especies disponibles", mensaje))
            self._en_principal(lambda: self.lbl_progreso.configure(text="No se pudo cargar el listado de especies."))
        finally:
            self._en_principal(lambda: self.btn_especies.configure(state="normal"))
            self._en_principal(lambda: self.btn_descargar.configure(state="normal"))

    def _pintar_especies(self, especies: list[dict], paises: list[str], filtro: dict[str, str]) -> None:
        hijos = self.tree_especies.get_children()
        if hijos:
            self.tree_especies.delete(*hijos)
        if not especies:
            self.tree_especies.insert("", "end", iid="vacio", values=("", "", "GBIF no ha devuelto especies.", ""))
            self.lbl_progreso.configure(text="Sin especies para esos países y ese periodo.")
            return
        for indice, especie in enumerate(especies):
            self.tree_especies.insert(
                "",
                "end",
                iid=f"esp-{indice}",
                values=(
                    especie.get("clase") or "",
                    especie.get("familia") or "",
                    especie.get("nombre_cientifico") or "",
                    f"{int(especie.get('ocurrencias_con_coordenadas') or 0):,}",
                ),
            )
        periodo = filtro.get("year") or filtro.get("eventDate") or "sin filtro de fecha"
        self.lbl_progreso.configure(
            text=(
                f"{len(especies)} especies con coordenadas en {', '.join(paises)} ({periodo}). "
                "Hasta cinco de cada clase. Pulsa una fila para usarla."
            )
        )

    def iniciar_descarga(self) -> None:
        especie = self.var_especie_ing.get().strip()
        try:
            paises = self._paises_ingesta()
            filtro_fecha = self._filtro_gbif(self.var_desde_ing, self.var_hasta_ing)
        except ValueError as exc:
            messagebox.showwarning("Revisa el filtro", str(exc))
            return
        max_txt = self.var_max_ing.get().strip()
        if max_txt and (not max_txt.isdigit() or int(max_txt) < 1):
            messagebox.showwarning("Revisa el máximo", "El máximo por país tiene que ser un número entero, o quedar vacío para traer todo.")
            return
        max_por_pais = int(max_txt) if max_txt else None
        if not especie:
            messagebox.showwarning("Falta la especie", "Escribe un nombre científico o pulsa una fila del listado.")
            return
        self._cancelar.clear()
        self.btn_descargar.configure(state="disabled")
        self.btn_especies.configure(state="disabled")
        self.btn_cancelar.configure(state="normal")
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.configure(state="disabled")
        periodo = ", ".join(f"{clave}={valor}" for clave, valor in filtro_fecha.items()) or "sin filtro de fecha"
        tope = f"{max_por_pais} por país" if max_por_pais else "sin tope por país"
        self._log(
            f"Cómo se trae: /v1/species/match?name={especie}. "
            f"Después, por cada país, /v1/occurrence/search con taxonKey, country, hasCoordinate=true, {periodo}, {tope}."
        )
        self._poner_progreso(0, 1, "Resolviendo el nombre en GBIF...")
        hilo = threading.Thread(
            target=self._worker_descarga,
            args=(especie, paises, filtro_fecha, max_por_pais),
            daemon=True,
        )
        hilo.start()

    def _descarga_cancelada(self) -> bool:
        if not self._cancelar.is_set():
            return False
        self._log("Descarga cancelada. No se ha escrito nada en MySQL.")
        self._poner_progreso(0, 1, "Descarga cancelada.")
        return True

    def _worker_descarga(
        self,
        especie: str,
        paises: list[str],
        anios: dict[str, str],
        max_por_pais: int | None,
    ) -> None:
        try:
            sesion_http = requests.Session()
            sesion_http.headers.update({"User-Agent": "BiodiversidadGBIF-Tk/1.0"})
            retry = Retry(total=4, backoff_factor=0.6, status_forcelist=[429, 500, 502, 503, 504])
            sesion_http.mount("https://", HTTPAdapter(max_retries=retry))

            self._log(f"Resolviendo «{especie}» en GBIF...")
            r_sp = sesion_http.get(f"{GBIF_API}/species/match", params={"name": especie}, timeout=20)
            r_sp.raise_for_status()
            taxon_data = r_sp.json()
            usage_key = taxon_data.get("usageKey")
            if not usage_key:
                raise ValueError(f"GBIF no reconoce el nombre «{especie}».")
            self._log(f"Taxón: {taxon_data.get('scientificName')} (clave {usage_key}).")
            if self._descarga_cancelada():
                return

            registros: list[dict[str, Any]] = []
            for pais in paises:
                offset = 0
                descargados_pais = 0
                while True:
                    if self._descarga_cancelada():
                        return
                    limite = 300 if max_por_pais is None else min(300, max_por_pais - descargados_pais)
                    if limite <= 0:
                        break
                    params: dict[str, Any] = {
                        "taxonKey": usage_key,
                        "country": pais,
                        "hasCoordinate": "true",
                        "limit": limite,
                        "offset": offset,
                    }
                    if anios:
                        params.update(anios)
                    resp = sesion_http.get(f"{GBIF_API}/occurrence/search", params=params, timeout=30)
                    resp.raise_for_status()
                    payload = resp.json()
                    lote = payload.get("results", [])
                    if not lote:
                        self._poner_progreso(descargados_pais, max(descargados_pais, 1), f"{pais}: no hay más registros.")
                        break
                    registros.extend(lote)
                    descargados_pais += len(lote)
                    offset += len(lote)
                    disponible = int(payload.get("count") or descargados_pais)
                    objetivo = disponible if max_por_pais is None else min(disponible, max_por_pais)
                    self._poner_progreso(descargados_pais, objetivo, f"{pais}: {descargados_pais:,} de {objetivo:,}")
                    self._log(f"{pais}: {descargados_pais:,} de {objetivo:,}")
                    if payload.get("endOfRecords", False):
                        break
                    time.sleep(0.2)

            if not registros:
                self._log("GBIF no ha devuelto registros con esos filtros.")
                self._poner_progreso(0, 1, "Sin registros.")
                return
            if self._descarga_cancelada():
                return

            self._log("Descargando organizaciones y datasets...")
            self._poner_progreso(0, 1, "Guardando catálogos...")
            org_keys = {r["publishingOrgKey"] for r in registros if r.get("publishingOrgKey")}
            ds_keys = {r["datasetKey"] for r in registros if r.get("datasetKey")}
            orgs_crudas = []
            for ok in org_keys:
                if self._descarga_cancelada():
                    return
                ro = sesion_http.get(f"{GBIF_API}/organization/{ok}", timeout=20)
                if ro.ok:
                    orgs_crudas.append(ro.json())
            ds_crudos = []
            for dk in ds_keys:
                if self._descarga_cancelada():
                    return
                rd = sesion_http.get(f"{GBIF_API}/dataset/{dk}", timeout=20)
                if rd.ok:
                    ds_crudos.append(rd.json())
            self._log(f"{len(orgs_crudas)} organizaciones y {len(ds_crudos)} datasets.")

            self._poner_progreso(1, 1, "Guardando en MySQL...")
            with get_session() as session:
                repo = BiodiversidadRepository(session)
                repo.upsert_taxon(taxon_data)
                repo.upsert_organizaciones(orgs_crudas)
                repo.upsert_datasets(ds_crudos)
                total = repo.upsert_ocurrencias(registros)
            self._log(
                f"Listo: {total:,} ocurrencias guardadas o actualizadas. "
                "Si alguna citaba un taxón que no está en el catálogo, esa clave quedó vacía y el registro se guardó."
            )
            self._poner_progreso(1, 1, f"Listo: {total:,} ocurrencias guardadas o actualizadas.")
            self._en_principal(self.refrescar_resumen_bd)
            self._en_principal(self.ejecutar_consulta)
        except Exception as exc:
            self._log(f"No se pudo completar la descarga: {exc}")
            self._poner_progreso(0, 1, "La descarga no se ha completado.")
        finally:
            self._en_principal(lambda: self.btn_descargar.configure(state="normal"))
            self._en_principal(lambda: self.btn_especies.configure(state="normal"))
            self._en_principal(lambda: self.btn_cancelar.configure(state="disabled"))


def lanzar_gui() -> None:
    app = BiodiversidadApp()
    app.mainloop()

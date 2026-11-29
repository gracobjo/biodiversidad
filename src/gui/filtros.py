"""Filtros de la pestaña Indicadores.

La pestaña se pasa de 500 líneas si el formulario se queda dentro: aquí
están el país, los periodos y las casillas de exclusión.
"""

from __future__ import annotations

from typing import Any

import tkinter as tk
from tkinter import ttk

from gui.comun import leyenda_uicn


def montar_filtros_indicador(pestana: Any) -> None:
    """Crea el formulario y deja las variables en la pestaña."""
    filtros = ttk.LabelFrame(pestana.marco, text="Qué medir", padding=(8, 6))
    filtros.pack(fill="x", pady=(0, 4))
    pestana._marco_filtros_kpi = filtros

    ttk.Label(filtros, text="País:").grid(row=0, column=0, padx=(0, 4), sticky="w")
    # ES+PT por defecto: «Todos» sobre 29k filas hace «No responde» al abrir Indicadores.
    pestana.var_pais_kpi = tk.StringVar(value="ES + PT")
    pestana.cb_pais_kpi = ttk.Combobox(
        filtros, textvariable=pestana.var_pais_kpi, values=("Todos", "ES + PT", "ES", "PT"), width=14
    )
    pestana.cb_pais_kpi.grid(row=0, column=1, padx=(0, 8), sticky="w")
    pestana.cb_pais_kpi.bind("<Return>", lambda _e: pestana.calcular_indicadores())

    ttk.Label(filtros, text="Desde:").grid(row=0, column=2, padx=(0, 4), sticky="w")
    pestana.var_desde_kpi = tk.StringVar(value="")
    entrada_desde = ttk.Entry(filtros, textvariable=pestana.var_desde_kpi, width=10)
    entrada_desde.grid(row=0, column=3, padx=(0, 6), sticky="w")
    entrada_desde.bind("<Return>", lambda _e: pestana.calcular_indicadores())

    ttk.Label(filtros, text="Hasta:").grid(row=0, column=4, padx=(0, 4), sticky="w")
    pestana.var_hasta_kpi = tk.StringVar(value="")
    entrada_hasta = ttk.Entry(filtros, textvariable=pestana.var_hasta_kpi, width=10)
    entrada_hasta.grid(row=0, column=5, padx=(0, 8), sticky="w")
    entrada_hasta.bind("<Return>", lambda _e: pestana.calcular_indicadores())

    ttk.Label(filtros, text="Comunidad:").grid(row=0, column=6, padx=(0, 4), sticky="w")
    pestana.var_comunidad_kpi = tk.StringVar(value="Todas las comunidades")
    pestana.cb_comunidad_kpi = ttk.Combobox(
        filtros,
        textvariable=pestana.var_comunidad_kpi,
        values=("Todas las comunidades",),
        state="readonly",
        width=24,
    )
    pestana.cb_comunidad_kpi.grid(row=0, column=7, padx=(0, 8), sticky="w")
    pestana.cb_comunidad_kpi.bind("<<ComboboxSelected>>", pestana._al_cambiar_comunidad_kpi)

    acciones_calculo = ttk.Frame(filtros)
    acciones_calculo.grid(row=0, column=8, sticky="e")
    ttk.Button(acciones_calculo, text="Calcular", command=pestana.calcular_indicadores).pack(side="left")
    ttk.Button(acciones_calculo, text="Exportar cuadrícula", command=pestana.exportar_cuadricula).pack(
        side="left", padx=(6, 0)
    )
    ttk.Button(acciones_calculo, text="Generar informe", command=pestana.generar_informe).pack(
        side="left", padx=(6, 0)
    )

    ttk.Label(filtros, text="Provincia:").grid(row=1, column=0, padx=(0, 4), pady=(4, 0), sticky="w")
    pestana.var_provincia_kpi = tk.StringVar(value="Todas las provincias")
    pestana.cb_provincia_kpi = ttk.Combobox(
        filtros,
        textvariable=pestana.var_provincia_kpi,
        values=("Todas las provincias",),
        state="readonly",
        width=24,
    )
    pestana.cb_provincia_kpi.grid(row=1, column=1, columnspan=2, padx=(0, 8), pady=(4, 0), sticky="w")

    ttk.Label(filtros, text="Familia:").grid(row=1, column=3, padx=(0, 4), pady=(4, 0), sticky="w")
    pestana.var_familia_kpi = tk.StringVar(value="Todas las familias")
    pestana.cb_familia_kpi = ttk.Combobox(
        filtros, textvariable=pestana.var_familia_kpi, values=("Todas las familias",), state="readonly", width=22
    )
    pestana.cb_familia_kpi.grid(row=1, column=4, columnspan=2, padx=(0, 8), pady=(4, 0), sticky="w")
    pestana.cb_familia_kpi.bind("<<ComboboxSelected>>", lambda _e: pestana._rellenar_especies_kpi())

    pestana.var_lobo_kpi = tk.BooleanVar(value=False)
    pestana.chk_lobo_kpi = ttk.Checkbutton(
        filtros,
        text="Excluir perro doméstico",
        variable=pestana.var_lobo_kpi,
    )
    pestana.chk_lobo_kpi.grid(row=1, column=6, columnspan=2, sticky="w", pady=(4, 0))

    pestana._exclusiones_visibles = False
    pestana.btn_mas_filtros = ttk.Button(
        filtros,
        text="Mostrar exclusiones y periodos ▾",
        command=pestana._alternar_exclusiones_kpi,
        width=28,
    )
    pestana.btn_mas_filtros.grid(row=1, column=8, sticky="e", pady=(4, 0))

    ttk.Label(filtros, text="Especies:").grid(row=2, column=0, pady=(4, 0), sticky="nw")
    marco_especies = ttk.Frame(filtros)
    marco_especies.grid(row=2, column=1, columnspan=6, pady=(4, 0), sticky="ew")
    pestana._canvas_especies = tk.Canvas(marco_especies, height=56, highlightthickness=0)
    scroll_especies = ttk.Scrollbar(marco_especies, orient="vertical", command=pestana._canvas_especies.yview)
    pestana._marco_checks_especies = ttk.Frame(pestana._canvas_especies)
    pestana._ventana_checks_especies = pestana._canvas_especies.create_window(
        (0, 0), window=pestana._marco_checks_especies, anchor="nw"
    )
    pestana._marco_checks_especies.bind("<Configure>", pestana._ajustar_scroll_especies)
    pestana._canvas_especies.bind("<Configure>", pestana._ancho_checks_especies)
    pestana._canvas_especies.configure(yscrollcommand=scroll_especies.set)
    pestana._canvas_especies.pack(side="left", fill="both", expand=True)
    scroll_especies.pack(side="left", fill="y")
    pestana._canvas_especies.bind("<MouseWheel>", pestana._rueda_especies)

    acciones = ttk.Frame(filtros)
    acciones.grid(row=2, column=7, columnspan=2, sticky="ne", pady=(4, 0))
    ttk.Button(acciones, text="Quitar selección", command=pestana._limpiar_especies_kpi).pack(anchor="e")
    pestana.lbl_marcas_kpi = ttk.Label(acciones, text="Ninguna marcada")
    pestana.lbl_marcas_kpi.pack(anchor="e", pady=(4, 0))

    ttk.Label(
        filtros,
        text="Marca especies a comparar; sin marcas entran todas las de la familia. Fecha: 2018 o 2018-03-01.",
    ).grid(row=3, column=0, columnspan=9, sticky="w", pady=(2, 0))

    avanzado = ttk.Frame(filtros)
    pestana._marco_exclusiones_kpi = avanzado

    pestana.var_excluir_graves_kpi = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        avanzado,
        text="Excluir problemas graves",
        variable=pestana.var_excluir_graves_kpi,
        command=pestana._marcar_exclusiones,
    ).grid(row=0, column=0, sticky="w", padx=(0, 16))
    pestana.var_excluir_duplicados_kpi = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        avanzado,
        text="Excluir duplicados probables",
        variable=pestana.var_excluir_duplicados_kpi,
        command=pestana._marcar_exclusiones,
    ).grid(row=0, column=1, sticky="w", padx=(0, 16))
    pestana.var_solo_amenazadas_kpi = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        avanzado,
        text="Solo amenazadas (CR, EN, VU)",
        variable=pestana.var_solo_amenazadas_kpi,
    ).grid(row=0, column=2, sticky="w")

    pestana.var_separar_lobo_kpi = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        avanzado,
        text="Separar lobo y perro",
        variable=pestana.var_separar_lobo_kpi,
    ).grid(row=1, column=0, sticky="w", padx=(0, 16), pady=(2, 0))
    pestana.var_excluir_domesticas_kpi = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        avanzado,
        text="Excluir especies domésticas",
        variable=pestana.var_excluir_domesticas_kpi,
        command=pestana._marcar_exclusiones,
    ).grid(row=1, column=1, sticky="w", padx=(0, 16), pady=(2, 0))
    ttk.Label(avanzado, text=leyenda_uicn(), wraplength=420, justify="left").grid(
        row=1, column=2, rowspan=3, sticky="nw", pady=(2, 0)
    )

    pestana.var_excluir_atipicas_kpi = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        avanzado,
        text="Excluir coordenadas atípicas",
        variable=pestana.var_excluir_atipicas_kpi,
        command=pestana._marcar_exclusiones,
    ).grid(row=2, column=0, sticky="w", padx=(0, 16), pady=(2, 0))
    pestana.var_excluir_incertidumbre_kpi = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        avanzado,
        text="Excluir incertidumbre alta",
        variable=pestana.var_excluir_incertidumbre_kpi,
        command=pestana._marcar_exclusiones,
    ).grid(row=2, column=1, sticky="w", padx=(0, 16), pady=(2, 0))
    pestana.var_excluir_retirados_kpi = tk.BooleanVar(value=True)
    ttk.Checkbutton(
        avanzado,
        text="Excluir retirados de GBIF",
        variable=pestana.var_excluir_retirados_kpi,
        command=pestana._marcar_exclusiones,
    ).grid(row=2, column=2, sticky="w", pady=(2, 0))

    pestana.var_solo_peninsula_kpi = tk.BooleanVar(value=True)
    ttk.Checkbutton(
        avanzado,
        text="Solo península (sin islas)",
        variable=pestana.var_solo_peninsula_kpi,
        command=pestana._marcar_exclusiones,
    ).grid(row=3, column=0, sticky="w", padx=(0, 16), pady=(2, 0))

    periodos = ttk.Frame(avanzado)
    periodos.grid(row=3, column=1, columnspan=2, sticky="w", pady=(2, 0))
    ttk.Label(periodos, text="Periodo A:").pack(side="left")
    pestana.var_periodo_a_desde = tk.StringVar(value="")
    pestana.var_periodo_a_hasta = tk.StringVar(value="")
    ttk.Entry(periodos, textvariable=pestana.var_periodo_a_desde, width=7).pack(side="left", padx=(4, 2))
    ttk.Entry(periodos, textvariable=pestana.var_periodo_a_hasta, width=7).pack(side="left", padx=(0, 10))
    ttk.Label(periodos, text="Periodo B:").pack(side="left")
    pestana.var_periodo_b_desde = tk.StringVar(value="")
    pestana.var_periodo_b_hasta = tk.StringVar(value="")
    ttk.Entry(periodos, textvariable=pestana.var_periodo_b_desde, width=7).pack(side="left", padx=(4, 2))
    ttk.Entry(periodos, textvariable=pestana.var_periodo_b_hasta, width=7).pack(side="left")

    pestana.cb_pais_kpi.bind("<<ComboboxSelected>>", pestana._al_cambiar_pais_kpi)

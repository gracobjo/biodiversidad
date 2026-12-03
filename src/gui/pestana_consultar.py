"""Pestaña Consultar: tabla, orden, ficha, CSV, mapa y resumen territorial."""

from __future__ import annotations

import threading
import webbrowser
from pathlib import Path
from typing import Any, Sequence

import tkinter as tk
from tkinter import messagebox, ttk

from exportacion_gbif import CARPETA_SALIDAS, exportar_csv, exportar_json, exportar_mapa_html
from gui.comun import (
    leyenda_uicn,
    EVIDENCIA,
    ControlesConsulta,
    aviso_ficha,
    destino_en_uso,
    especie_exportacion,
    especie_permite_filtro_lobo,
    filas_visibles,
    filtro_de_consulta,
    paises_seleccionados,
    parametros_consulta,
    categoria_heredada,
    pintar_etiqueta_uicn,
    siguiente_orden,
    tabla_exportacion,
    texto_ficha,
    texto_resultados,
    valores_fila,
)
from models import Ocurrencia
from repository import BiodiversidadRepository


class PestanaConsultar:
    titulo = "Consultar"

    def __init__(self, padre: ttk.Frame, ctx: Any) -> None:
        self.ctx = ctx
        self.marco = padre
        self._ocurrencias: list[Ocurrencia] = []
        self._total_filtro = 0
        self._orden_col = "anio"
        self._orden_desc = True
        self._construir()

    def _construir(self) -> None:
        filtros = ttk.LabelFrame(self.marco, text="Filtros", padding=10)
        filtros.pack(fill="x", pady=(0, 8))

        ttk.Label(filtros, text="Especie:").grid(row=0, column=0, padx=(0, 4), pady=(0, 6), sticky="w")
        self.var_especie_filtro = tk.StringVar(value="Todas las especies")
        marco_especie = ttk.Frame(filtros)
        marco_especie.grid(row=0, column=1, padx=(0, 12), pady=(0, 6), sticky="w")
        self.cb_especie_filtro = ttk.Combobox(
            marco_especie, textvariable=self.var_especie_filtro, values=("Todas las especies",), state="readonly", width=42
        )
        self.cb_especie_filtro.pack(side="left")
        self.lbl_uicn = tk.Label(marco_especie, text="", width=4, font=("Segoe UI", 9, "bold"), padx=4)
        self.lbl_uicn.pack(side="left", padx=(6, 0))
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
        self.cb_comunidad.bind("<<ComboboxSelected>>", self._al_cambiar_comunidad)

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

        ttk.Label(filtros, text="Provincia:").grid(row=2, column=0, padx=(0, 4), pady=(8, 0), sticky="w")
        self.var_provincia = tk.StringVar(value="Todas las provincias")
        self.cb_provincia = ttk.Combobox(
            filtros,
            textvariable=self.var_provincia,
            values=("Todas las provincias",),
            state="readonly",
            width=32,
        )
        self.cb_provincia.grid(row=2, column=1, padx=(0, 12), pady=(8, 0), sticky="w")
        self.cb_provincia.bind("<<ComboboxSelected>>", self._al_cambiar_provincia)

        ttk.Label(filtros, text="Localidad:").grid(row=2, column=2, padx=(0, 4), pady=(8, 0), sticky="w")
        self.var_localidad = tk.StringVar(value="")
        self.cb_localidad = ttk.Combobox(
            filtros,
            textvariable=self.var_localidad,
            values=(),
            width=28,
        )
        self.cb_localidad.grid(row=2, column=3, columnspan=3, padx=(0, 12), pady=(8, 0), sticky="ew")
        self.cb_localidad.bind("<Return>", lambda _e: self.ejecutar_consulta())
        ttk.Label(
            filtros,
            text="Localidad: elige o escribe un trozo del nombre (campo locality de GBIF).",
        ).grid(row=2, column=6, columnspan=3, padx=(0, 6), pady=(8, 0), sticky="w")

        self.var_solo_lobo = tk.BooleanVar(value=False)
        self.chk_lobo = ttk.Checkbutton(
            filtros,
            text="Excluir perro doméstico (dejar solo lobo)",
            variable=self.var_solo_lobo,
        )
        self.chk_lobo.grid(row=3, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Label(
            filtros,
            text="País: FR o ES, PT. Fecha: 2018, o 2018-03-01. El mismo valor en Desde y Hasta acota ese año o ese día. Hasta vacío llega hasta hoy.",
        ).grid(row=3, column=4, columnspan=5, sticky="w", pady=(8, 0))
        self.var_excluir_graves = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Excluir problemas graves",
            variable=self.var_excluir_graves,
        ).grid(row=4, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self.var_excluir_duplicados = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Excluir duplicados probables",
            variable=self.var_excluir_duplicados,
        ).grid(row=4, column=4, columnspan=5, sticky="w", pady=(8, 0))
        self.var_solo_amenazadas = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Solo amenazadas (CR, EN, VU)",
            variable=self.var_solo_amenazadas,
        ).grid(row=5, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self.var_excluir_domesticas = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Excluir especies domésticas",
            variable=self.var_excluir_domesticas,
        ).grid(row=5, column=4, columnspan=5, sticky="w", pady=(8, 0))
        self.var_excluir_retirados = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            filtros,
            text="Excluir retirados",
            variable=self.var_excluir_retirados,
        ).grid(row=6, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self.var_uso_comercial = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Solo uso comercial (CC0 y CC BY)",
            variable=self.var_uso_comercial,
        ).grid(row=7, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Label(
            filtros,
            text="Deja fuera CC BY-NC, otras licencias y las desconocidas.",
        ).grid(row=7, column=4, columnspan=5, sticky="w", pady=(8, 0))
        ttk.Label(filtros, text=leyenda_uicn(), wraplength=720, justify="left").grid(
            row=6, column=4, columnspan=5, sticky="w", pady=(8, 0)
        )

        panel = ttk.Panedwindow(self.marco, orient="horizontal")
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

        barra = ttk.Frame(self.marco, padding=(0, 8, 0, 0))
        barra.pack(fill="x")
        self.lbl_resultados = ttk.Label(barra, text="Todavía no hay una consulta.")
        self.lbl_resultados.pack(side="left")
        self.btn_foto = ttk.Button(barra, text="Abrir fotografía", command=self.abrir_imagen_seleccionada, state="disabled")
        self.btn_foto.pack(side="right", padx=(6, 0))
        ttk.Button(barra, text="Abrir ficha en GBIF", command=self.abrir_ficha_gbif_seleccionada).pack(
            side="right", padx=(6, 0)
        )
        ttk.Button(barra, text="Ver mapa", command=self.ver_mapa).pack(side="right", padx=(6, 0))
        ttk.Button(barra, text="Exportar JSON", command=self.exportar_json_visible).pack(side="right", padx=(6, 0))
        ttk.Button(barra, text="Exportar CSV", command=self.exportar_csv_visible).pack(side="right")

    def _controles(self) -> ControlesConsulta:
        return ControlesConsulta(
            especie=self.var_especie_filtro.get(),
            pais=self.var_pais.get(),
            desde=self.var_desde.get(),
            hasta=self.var_hasta.get(),
            comunidad=self.var_comunidad.get(),
            provincia=self.var_provincia.get(),
            localidad=self.var_localidad.get(),
            limite=self.var_limite.get(),
            solo_lobo=self.var_solo_lobo.get(),
            mapa_taxones=self.ctx.estado.mapa_taxones,
            excluir_graves=self.var_excluir_graves.get(),
            excluir_duplicados=self.var_excluir_duplicados.get(),
            solo_amenazadas=self.var_solo_amenazadas.get(),
            excluir_domesticas=self.var_excluir_domesticas.get(),
            excluir_retirados=self.var_excluir_retirados.get(),
            uso="comercial" if self.var_uso_comercial.get() else "todo",
        )

    def _actualizar_filtro_lobo(self) -> None:
        pintar_etiqueta_uicn(self.lbl_uicn, self.ctx.estado.iucn_por_etiqueta.get(self.var_especie_filtro.get()))
        if especie_permite_filtro_lobo(self.var_especie_filtro.get(), self.ctx.estado.mapa_taxones):
            self.chk_lobo.grid()
        else:
            self.chk_lobo.grid_remove()

    def _territorio_seleccionado(self) -> tuple[Sequence[str] | None, str | None, str | None]:
        paises = paises_seleccionados(self.var_pais.get())
        comunidad = self.var_comunidad.get().strip()
        if not comunidad or comunidad == "Todas las comunidades":
            comunidad = None
        provincia = self.var_provincia.get().strip()
        if not provincia or provincia == "Todas las provincias":
            provincia = None
        return paises, comunidad, provincia

    def _al_cambiar_pais(self, _evento=None) -> None:
        try:
            paises = paises_seleccionados(self.var_pais.get())
        except ValueError:
            return

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    repo = BiodiversidadRepository(session)
                    comunidades = repo.listar_comunidades(paises=paises)
                    provincias = repo.listar_provincias(paises=paises, comunidad=None)
                self.ctx.en_principal(
                    lambda: self.actualizar_territorio(comunidades=comunidades, provincias=provincias)
                )
            except Exception:
                return

        threading.Thread(target=trabajo, daemon=True).start()

    def _al_cambiar_comunidad(self, _evento=None) -> None:
        self.var_provincia.set("Todas las provincias")
        self.var_localidad.set("")
        self._recargar_territorio()

    def _al_cambiar_provincia(self, _evento=None) -> None:
        self.var_localidad.set("")
        self._recargar_localidades()

    def _recargar_territorio(self) -> None:
        try:
            paises, comunidad, _provincia = self._territorio_seleccionado()
        except ValueError:
            return

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    repo = BiodiversidadRepository(session)
                    provincias = repo.listar_provincias(paises=paises, comunidad=comunidad)
                    localidades = (
                        repo.listar_localidades(paises=paises, comunidad=comunidad, provincia=None)
                        if comunidad
                        else []
                    )
                self.ctx.en_principal(
                    lambda: self.aplicar_territorio(provincias=provincias, localidades=localidades)
                )
            except Exception:
                return

        threading.Thread(target=trabajo, daemon=True).start()

    def _recargar_localidades(self) -> None:
        try:
            paises, comunidad, provincia = self._territorio_seleccionado()
        except ValueError:
            return
        if not comunidad and not provincia:
            self.cb_localidad["values"] = ()
            return

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    localidades = BiodiversidadRepository(session).listar_localidades(
                        paises=paises, comunidad=comunidad, provincia=provincia
                    )
                self.ctx.en_principal(lambda: self.aplicar_localidades(localidades))
            except Exception:
                return

        threading.Thread(target=trabajo, daemon=True).start()

    def poner_paises(self, opciones: list[str]) -> None:
        self.cb_pais["values"] = opciones

    def actualizar_comunidades(
        self,
        repo_existente: BiodiversidadRepository | None = None,
        comunidades: list[str] | None = None,
    ) -> None:
        try:
            paises = paises_seleccionados(self.var_pais.get())
        except ValueError:
            return
        if comunidades is None:
            if repo_existente is not None:
                comunidades = repo_existente.listar_comunidades(paises=paises)
            else:
                with self.ctx.sesion() as session:
                    comunidades = BiodiversidadRepository(session).listar_comunidades(paises=paises)
        self.actualizar_territorio(comunidades=comunidades, provincias=None, repo_existente=repo_existente)

    def actualizar_territorio(
        self,
        comunidades: list[str] | None = None,
        provincias: list[str] | None = None,
        localidades: list[str] | None = None,
        repo_existente: BiodiversidadRepository | None = None,
    ) -> None:
        try:
            paises, comunidad, _provincia = self._territorio_seleccionado()
        except ValueError:
            return
        if comunidades is not None:
            opciones_c = ["Todas las comunidades", *comunidades]
            self.cb_comunidad["values"] = opciones_c
            if self.var_comunidad.get() not in opciones_c:
                self.var_comunidad.set("Todas las comunidades")
                comunidad = None
        if provincias is None:
            if repo_existente is not None:
                provincias = repo_existente.listar_provincias(paises=paises, comunidad=comunidad)
            else:
                # No abrir MySQL en el hilo de la ventana: cascada en segundo plano.
                self._recargar_territorio()
                return
        self.aplicar_territorio(provincias=provincias, localidades=localidades)

    def aplicar_territorio(
        self,
        provincias: list[str],
        localidades: list[str] | None = None,
    ) -> None:
        opciones_p = ["Todas las provincias", *provincias]
        self.cb_provincia["values"] = opciones_p
        if self.var_provincia.get() not in opciones_p:
            self.var_provincia.set("Todas las provincias")
        if localidades is None:
            self._recargar_localidades()
        else:
            self.aplicar_localidades(localidades)

    def aplicar_localidades(self, localidades: list[str]) -> None:
        self.cb_localidad["values"] = localidades
        actual = self.var_localidad.get().strip()
        if actual and actual not in localidades:
            # Se permite texto libre (ILIKE); no se borra si el usuario escribió un trozo.
            pass

    def aplicar_especies(self) -> None:
        opciones = ["Todas las especies", *self.ctx.estado.mapa_taxones.keys()]
        self.cb_especie_filtro["values"] = opciones
        if self.var_especie_filtro.get() not in opciones:
            self.var_especie_filtro.set("Todas las especies")
        self._actualizar_filtro_lobo()

    def ejecutar_consulta(self) -> None:
        try:
            parametros = parametros_consulta(self._controles())
        except ValueError as exc:
            messagebox.showwarning("Revisa el filtro", str(exc))
            return
        if not self.ctx.estado.bd_ok:
            self.ctx.publicar("pedir_refresco")
            if not self.ctx.estado.bd_ok:
                return
        if getattr(self, "_consulta_en_curso", False):
            return
        self._consulta_en_curso = True
        self.ctx.ventana.configure(cursor="watch")

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    repo = BiodiversidadRepository(session)
                    total = repo.contar_ocurrencias(
                        paises=parametros["paises"],
                        solo_lobo_silvestre=parametros["solo_lobo_silvestre"],
                        anio_min=parametros["anio_min"],
                        anio_max=parametros["anio_max"],
                        fecha_desde=parametros["fecha_desde"],
                        fecha_hasta=parametros["fecha_hasta"],
                        comunidad=parametros["comunidad"],
                        provincia=parametros["provincia"],
                        localidad=parametros["localidad"],
                        taxon_key=parametros["taxon_key"],
                        excluir_graves=parametros["excluir_graves"],
                        excluir_duplicados=parametros["excluir_duplicados"],
                        solo_amenazadas=parametros["solo_amenazadas"],
                        excluir_domesticas=parametros["excluir_domesticas"],
                        excluir_retirados=parametros["excluir_retirados"],
                        uso=parametros["uso"],
                    )
                    filas = list(
                        repo.buscar_ocurrencias(
                            paises=parametros["paises"],
                            solo_lobo_silvestre=parametros["solo_lobo_silvestre"],
                            anio_min=parametros["anio_min"],
                            anio_max=parametros["anio_max"],
                            fecha_desde=parametros["fecha_desde"],
                            fecha_hasta=parametros["fecha_hasta"],
                            comunidad=parametros["comunidad"],
                            provincia=parametros["provincia"],
                            localidad=parametros["localidad"],
                            taxon_key=parametros["taxon_key"],
                            limite=parametros["limite"],
                            excluir_graves=parametros["excluir_graves"],
                            excluir_duplicados=parametros["excluir_duplicados"],
                            solo_amenazadas=parametros["solo_amenazadas"],
                            excluir_domesticas=parametros["excluir_domesticas"],
                            excluir_retirados=parametros["excluir_retirados"],
                            uso=parametros["uso"],
                        )
                    )
                    from kpis.filtros import FiltroKpi
                    from kpis.publicadores import texto_exclusion_licencia

                    aviso = texto_exclusion_licencia(
                        session,
                        FiltroKpi(
                            paises=parametros["paises"],
                            anio_min=parametros["anio_min"],
                            anio_max=parametros["anio_max"],
                            fecha_desde=parametros["fecha_desde"],
                            fecha_hasta=parametros["fecha_hasta"],
                            comunidad=parametros["comunidad"],
                            provincia=parametros["provincia"],
                            localidad=parametros["localidad"],
                            taxon_key=parametros["taxon_key"],
                            solo_lobo_silvestre=parametros["solo_lobo_silvestre"],
                            excluir_graves=parametros["excluir_graves"],
                            excluir_duplicados=parametros["excluir_duplicados"],
                            solo_amenazadas=parametros["solo_amenazadas"],
                            excluir_domesticas=parametros["excluir_domesticas"],
                            excluir_retirados=parametros["excluir_retirados"],
                            uso=parametros["uso"],
                        ),
                    )
                    self._aviso_licencia = aviso
                self.ctx.en_principal(lambda: self._aplicar_consulta(total, filas))
            except Exception as exc:
                self.ctx.en_principal(lambda: self._fallo_consulta(exc))

        threading.Thread(target=trabajo, daemon=True).start()

    def _aplicar_consulta(self, total: int, filas: list[Ocurrencia]) -> None:
        self._total_filtro = total
        self._ocurrencias = filas
        self._pintar_filas()
        self._consulta_en_curso = False
        self.ctx.ventana.configure(cursor="")

    def _fallo_consulta(self, exc: Exception) -> None:
        self._consulta_en_curso = False
        self.ctx.ventana.configure(cursor="")
        messagebox.showerror("No se pudo consultar", str(exc))

    def _filas(self) -> list[Ocurrencia]:
        return filas_visibles(self._ocurrencias, self.var_texto.get(), self._orden_col, self._orden_desc)

    def _ordenar_por(self, columna: str) -> None:
        self._orden_col, self._orden_desc = siguiente_orden(self._orden_col, self._orden_desc, columna)
        self._pintar_filas()

    def _pintar_filas(self) -> None:
        visibles = self._filas()
        seleccion = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for occ in visibles:
            self.tree.insert("", "end", iid=str(occ.occurrence_key), values=valores_fila(occ))
        if seleccion and self.tree.exists(seleccion[0]):
            self.tree.selection_set(seleccion[0])
            self.tree.see(seleccion[0])
        else:
            self._mostrar_ficha(None)
        self._actualizar_contador(len(visibles))

    def _actualizar_contador(self, visibles: int) -> None:
        try:
            paises = paises_seleccionados(self.var_pais.get())
        except ValueError:
            paises = ()
        texto = texto_resultados(
            visibles=visibles,
            cargados=len(self._ocurrencias),
            total=self._total_filtro,
            hay_texto=bool(self.var_texto.get().strip()),
            paises=paises,
            paises_en_bd=self.ctx.estado.paises_en_bd,
            destino=destino_en_uso(),
        )
        aviso = getattr(self, "_aviso_licencia", "")
        if aviso:
            texto = f"{texto} {aviso}"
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
        self.lbl_ficha_aviso.config(text=aviso_ficha(occ))
        cuerpo = texto_ficha(occ)
        categoria = categoria_heredada(occ.species_key, occ.taxon_key, self.ctx.estado.fichas_por_clave)
        if categoria:
            cuerpo = f"UICN global: {categoria}\n{cuerpo}"
        self.lbl_ficha_cuerpo.config(text=cuerpo)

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

    def _tabla_visible(self):
        return tabla_exportacion(self._ocurrencias, self.var_texto.get(), self._orden_col, self._orden_desc)

    def exportar_csv_visible(self) -> None:
        tabla = self._tabla_visible()
        if tabla.empty:
            messagebox.showinfo("Nada que exportar", "La consulta no tiene filas en pantalla.")
            return
        destino = CARPETA_SALIDAS / "consulta_gbif.csv"
        exportar_csv(tabla, destino, especie=especie_exportacion(self.var_especie_filtro.get()))
        messagebox.showinfo("CSV guardado", f"Se ha guardado {len(tabla):,} filas en\n{destino}")

    def exportar_json_visible(self) -> None:
        tabla = self._tabla_visible()
        if tabla.empty:
            messagebox.showinfo("Nada que exportar", "La consulta no tiene filas en pantalla.")
            return
        destino = CARPETA_SALIDAS / "consulta_gbif.json"
        exportar_json(tabla, destino, especie=especie_exportacion(self.var_especie_filtro.get()))
        messagebox.showinfo("JSON guardado", f"Se ha guardado {len(tabla):,} filas en\n{destino}")

    def ver_mapa(self) -> None:
        tabla = self._tabla_visible()
        if tabla.empty:
            messagebox.showinfo("Nada que mapear", "La consulta no tiene filas en pantalla.")
            return
        destino = CARPETA_SALIDAS / "mapa_consulta_gbif.html"
        try:
            with self.ctx.sesion() as session:
                from kpis.atipicos import claves_atipicas

                visibles = tabla["occurrence_key"].tolist()
                claves = claves_atipicas(session, filtro_de_consulta(self._controles()))
                repo = BiodiversidadRepository(session)
                categorias = repo.categorias_de_ocurrencias(visibles)
                comunes = repo.nombres_comunes_de_ocurrencias(visibles)
            tabla = tabla.copy()
            tabla["atipico"] = tabla["occurrence_key"].isin(claves)
            tabla["categoria_iucn"] = tabla["occurrence_key"].map(categorias)
            tabla["nombre_comun"] = tabla["occurrence_key"].map(comunes)
            ruta, puntos, recortado = exportar_mapa_html(
                tabla, destino, especie=especie_exportacion(self.var_especie_filtro.get())
            )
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
        paises = paises_seleccionados(self.var_pais.get())
        self.ctx.ventana.configure(cursor="watch")

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    repo = BiodiversidadRepository(session)
                    filas = []
                    for pais in paises:
                        filas.extend((pais, *fila) for fila in repo.conteo_por_comunidad(pais=pais))
                self.ctx.en_principal(lambda: self._mostrar_ventana_resumen(filas))
            except Exception as exc:
                self.ctx.en_principal(lambda: messagebox.showerror("No se pudo resumir", str(exc)))
                self.ctx.en_principal(lambda: self.ctx.ventana.configure(cursor=""))

        threading.Thread(target=trabajo, daemon=True).start()

    def _mostrar_ventana_resumen(self, filas: list) -> None:
        self.ctx.ventana.configure(cursor="")
        if not filas:
            messagebox.showinfo("Sin datos", "No hay ocurrencias para ese país.")
            return
        ventana = tk.Toplevel(self.ctx.ventana)
        ventana.title("Resumen por comunidad")
        ventana.geometry("720x440")
        ventana.transient(self.ctx.ventana)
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

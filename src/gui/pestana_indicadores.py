"""Pestaña Indicadores: temas, filtros, especies de una familia y gráficos."""

from __future__ import annotations

import threading
from typing import Any

import matplotlib

matplotlib.use("TkAgg")
import tkinter as tk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.pyplot import close as cerrar_figura
from tkinter import messagebox, ttk

from gui.comun import (
    ControlesIndicador,
    filtro_kpi,
    filtro_lobo_visible,
    nombres_de_familia,
    opciones_familias,
    paises_seleccionados,
    pintar_etiqueta_uicn,
    texto_marcas,
)
from gui.filtros import montar_filtros_indicador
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
        self._exclusiones_manual = False
        self._vars_especies_kpi: dict[str, tk.BooleanVar] = {}
        self._construir()

    def _construir(self) -> None:
        montar_filtros_indicador(self)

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
        self.lbl_kpi.pack(anchor="w", pady=(4, 0))

    def _alternar_exclusiones_kpi(self) -> None:
        """Muestra u oculta casillas y periodos para dejar sitio al gráfico."""
        if self._exclusiones_visibles:
            self._marco_exclusiones_kpi.grid_remove()
            self.btn_mas_filtros.config(text="Mostrar exclusiones y periodos ▾")
            self._exclusiones_visibles = False
        else:
            self._marco_exclusiones_kpi.grid(row=3, column=0, columnspan=6, sticky="ew", pady=(4, 0))
            self.btn_mas_filtros.config(text="Ocultar exclusiones y periodos ▴")
            self._exclusiones_visibles = True
        self.ctx.ventana.after(40, self._ajustar_tamano_grafico)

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
            excluir_atipicas=self.var_excluir_atipicas_kpi.get(),
            excluir_incertidumbre=self.var_excluir_incertidumbre_kpi.get(),
            solo_peninsula=self.var_solo_peninsula_kpi.get(),
            excluir_retirados=self.var_excluir_retirados_kpi.get(),
            uso="comercial" if self.var_uso_comercial_kpi.get() else "todo",
            periodo_a_desde=self.var_periodo_a_desde.get(),
            periodo_a_hasta=self.var_periodo_a_hasta.get(),
            periodo_b_desde=self.var_periodo_b_desde.get(),
            periodo_b_hasta=self.var_periodo_b_hasta.get(),
        )

    def _marcar_exclusiones(self) -> None:
        self._exclusiones_manual = True

    def _limpiar_especies_kpi(self) -> None:
        for variable in self._vars_especies_kpi.values():
            variable.set(False)
        self._actualizar_filtro_lobo_kpi()

    def _marcar_todas_especies_kpi(self) -> None:
        for variable in self._vars_especies_kpi.values():
            variable.set(True)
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

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    repo = BiodiversidadRepository(session)
                    try:
                        paises = paises_seleccionados(self.var_pais_kpi.get())
                    except ValueError:
                        paises = None
                    comunidades = repo.listar_comunidades(paises=paises)
                    comunidad = self.var_comunidad_kpi.get()
                    if comunidad == "Todas las comunidades":
                        comunidad = None
                    provincias = repo.listar_provincias(paises=paises, comunidad=comunidad)
                self.ctx.en_principal(lambda: self.aplicar_territorio(comunidades, provincias))
            except Exception:
                return

        threading.Thread(target=trabajo, daemon=True).start()

    def poner_paises(self, opciones: list[str]) -> None:
        self.cb_pais_kpi["values"] = opciones

    def actualizar_territorio(self, repo: BiodiversidadRepository) -> None:
        try:
            paises = paises_seleccionados(self.var_pais_kpi.get())
        except ValueError:
            paises = None
        comunidades = repo.listar_comunidades(paises=paises)
        comunidad = self.var_comunidad_kpi.get()
        if comunidad == "Todas las comunidades":
            comunidad = None
        provincias = repo.listar_provincias(paises=paises, comunidad=comunidad)
        self.aplicar_territorio(comunidades, provincias)

    def aplicar_territorio(self, comunidades: list[str], provincias: list[str]) -> None:
        """Rellena los combos sin volver a consultar la base."""
        opciones_comunidad = ["Todas las comunidades", *comunidades]
        self.cb_comunidad_kpi["values"] = opciones_comunidad
        if self.var_comunidad_kpi.get() not in opciones_comunidad:
            self.var_comunidad_kpi.set("Todas las comunidades")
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
            self.chk_lobo_kpi.pack(anchor="w", pady=(4, 0))
        else:
            self.var_lobo_kpi.set(False)
            self.chk_lobo_kpi.pack_forget()
        cantidad = len(nombres)
        total = len(self._vars_especies_kpi)
        texto = f"{texto_marcas(cantidad)} de {total}" if cantidad else f"Sin selección: entran todas ({total})"
        self.lbl_marcas_kpi.config(text=texto)

    def al_mostrar(self, activa: bool) -> None:
        if self._kpi_visto or not activa:
            return
        self._kpi_visto = True
        self.temas_kpi.selection_set("volumen")
        hijos = self.tree_kpi.get_children()
        if not hijos or self.tree_kpi.item(hijos[0], "text") == "Elige un tema a la izquierda.":
            self.calcular_indicadores()

    def generar_informe(self) -> None:
        import webbrowser
        from pathlib import Path

        from gui.hilos import TareaEnSegundoPlano
        from informes.generar import generar_informe as construir_informe

        try:
            filtro = filtro_kpi(self._controles())
        except ValueError as exc:
            messagebox.showwarning("Revisa el filtro", str(exc))
            return
        if not hasattr(self, "_tarea_informe"):
            self._tarea_informe = TareaEnSegundoPlano(self.ctx)
        self.lbl_kpi.config(text="Generando informe…")

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    resultado = construir_informe(session, filtro)
                ruta: Path = resultado["html"]

                def listo() -> None:
                    self.lbl_kpi.config(text=f"Informe listo: {ruta.name}")
                    webbrowser.open(ruta.resolve().as_uri())
                    messagebox.showinfo(
                        "Informe",
                        f"{resultado['registros']} registros.\n"
                        f"Fotos incrustadas: {resultado['fotos_incrustadas']}.\n"
                        f"{ruta}",
                    )

                self.ctx.en_principal(listo)
            except Exception as exc:
                self.ctx.en_principal(lambda: messagebox.showerror("Informe", str(exc)))
                self.ctx.en_principal(lambda: self.lbl_kpi.config(text="No se pudo generar el informe."))

        self._tarea_informe.iniciar(trabajo)

    def exportar_cuadricula(self) -> None:
        from tkinter import filedialog
        import json
        from pathlib import Path

        from dataclasses import replace

        from kpis.espacial import geojson_del_filtro

        try:
            filtro = filtro_kpi(self._controles())
        except ValueError as exc:
            messagebox.showwarning("Revisa el filtro", str(exc))
            return
        destino = filedialog.asksaveasfilename(
            title="Guardar la cuadrícula",
            defaultextension=".geojson",
            filetypes=(("GeoJSON", "*.geojson"), ("Todos", "*.*")),
        )
        if not destino:
            return
        if not self._exclusiones_manual:
            filtro = replace(
                filtro,
                excluir_domesticas=True,
                excluir_graves=True,
                excluir_duplicados=True,
                excluir_atipicas=True,
                excluir_incertidumbre=True,
            )
        self.ctx.ventana.configure(cursor="watch")
        self.lbl_kpi.config(text="Exportando cuadrícula…")

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    datos = geojson_del_filtro(session, filtro)
                Path(destino).write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
                n = len(datos["features"])

                def listo() -> None:
                    self.ctx.ventana.configure(cursor="")
                    self.lbl_kpi.config(text=f"Cuadrícula: {n} celdas")
                    messagebox.showinfo("Cuadrícula guardada", f"{n} celdas en\n{destino}")

                self.ctx.en_principal(listo)
            except Exception as exc:
                self.ctx.en_principal(lambda: self.ctx.ventana.configure(cursor=""))
                self.ctx.en_principal(lambda: messagebox.showerror("Cuadrícula", str(exc)))

        threading.Thread(target=trabajo, daemon=True).start()

    def calcular_indicadores(self) -> None:
        if self._kpi_ocupado:
            return
        seleccion = self.temas_kpi.selection()
        if not seleccion:
            self.lbl_kpi.config(text="Elige un tema a la izquierda.")
            return
        tema = seleccion[0]
        if not self._exclusiones_manual:
            espacial = tema == "espacial"
            tendencias = tema == "tendencias"
            calidad = espacial or tendencias
            self.var_excluir_domesticas_kpi.set(calidad or tema == "diversidad")
            self.var_excluir_graves_kpi.set(calidad)
            self.var_excluir_duplicados_kpi.set(calidad)
            self.var_excluir_atipicas_kpi.set(calidad)
            self.var_excluir_incertidumbre_kpi.set(espacial)
            self.var_solo_peninsula_kpi.set(tendencias)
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

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    nodos, estado = filas_indicador(tema, session, filtro)
                    paneles = figuras_indicador(tema, session, filtro)
                self.ctx.en_principal(lambda: self._aplicar_indicadores(nodos, paneles, estado))
            except Exception as exc:
                self.ctx.en_principal(lambda: self._fallo_indicadores(exc))

        threading.Thread(target=trabajo, daemon=True).start()

    def _aplicar_indicadores(self, nodos: list[NodoIndicador], paneles: list, estado: str) -> None:
        self._pintar_kpi(nodos)
        self._mostrar_paneles(paneles)
        self.lbl_kpi.config(text=estado)
        self._kpi_ocupado = False
        self.ctx.ventana.configure(cursor="")
        self.ctx.ventana.after_idle(self._repartir_paneles_kpi)

    def _fallo_indicadores(self, exc: Exception) -> None:
        self._kpi_ocupado = False
        self.ctx.ventana.configure(cursor="")
        self.lbl_kpi.config(text="No se pudo calcular el indicador.")
        messagebox.showerror("Indicadores", str(exc))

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

"""Pestaña Traer datos de GBIF: catálogo, país, descarga y cancelación."""

from __future__ import annotations

import threading
from typing import Any

import tkinter as tk
from tkinter import messagebox, ttk

from descarga import descarga_max, leer_maximo_registros, listar_gadm_nivel1
from gui.comun import (
    COLORES_UICN,
    anadir_codigo_pais,
    destino_en_uso,
    etiqueta_especie,
    filtro_gbif,
    leyenda_uicn,
    paises_ingesta,
)
from gui.hilos import TareaEnSegundoPlano
from gbif_cliente import listar_especies_con_coordenadas
from paises_gbif import buscar_paises
from servicio_ingesta import Estimacion, ejecutar_ingesta, hay_credenciales_gbif, listar_ingestas


class PestanaDescarga:
    titulo = "Traer datos de GBIF"

    def __init__(self, padre: ttk.Frame, ctx: Any) -> None:
        self.ctx = ctx
        self.marco = padre
        self.tarea = TareaEnSegundoPlano(ctx)
        self.tarea_catalogo = TareaEnSegundoPlano(ctx)
        self._cientifico_de_fila: dict[str, str] = {}
        self._construir()
        self.ctx.volcar_log = self._volcar_log

    def _construir(self) -> None:
        params = ttk.LabelFrame(self.marco, text="Qué descargar de GBIF", padding=10)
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

        ttk.Label(params, text="Máximo de registros:").grid(row=1, column=0, padx=(0, 4), pady=(8, 0), sticky="w")
        self.var_max_ing = tk.StringVar(value=str(descarga_max()))
        ttk.Entry(params, textvariable=self.var_max_ing, width=8).grid(
            row=1, column=1, padx=(0, 12), pady=(8, 0), sticky="w"
        )
        ttk.Label(params, text="Comunidad:").grid(row=3, column=0, padx=(0, 4), pady=(8, 0), sticky="w")
        self.var_gadm = tk.StringVar()
        self.cb_gadm = ttk.Combobox(params, textvariable=self.var_gadm, width=28)
        self.cb_gadm.grid(row=3, column=1, columnspan=2, padx=(0, 12), pady=(8, 0), sticky="w")
        ttk.Label(params, text="Opcional. Código GADM de nivel 1, por ejemplo ESP.12_1.").grid(
            row=3, column=3, columnspan=5, padx=(0, 4), pady=(8, 0), sticky="w"
        )

        self.btn_descargar = ttk.Button(params, text="Descargar de GBIF", command=self.iniciar_descarga)
        self.btn_descargar.grid(row=1, column=2, columnspan=2, padx=(0, 6), pady=(8, 0), sticky="w")
        self.btn_cancelar = ttk.Button(params, text="Cancelar", command=self.tarea.cancelacion.set, state="disabled")
        self.btn_cancelar.grid(row=1, column=4, pady=(8, 0), sticky="w")
        self.btn_especies = ttk.Button(params, text="Cargar especies disponibles", command=self.cargar_especies_disponibles)
        self.btn_especies.grid(row=1, column=5, columnspan=2, padx=(8, 0), pady=(8, 0), sticky="w")
        self.btn_historial = ttk.Button(params, text="Historial de ingestas", command=self._abrir_historial)
        self.btn_historial.grid(row=4, column=0, columnspan=2, pady=(8, 0), sticky="w")
        ttk.Label(params, text="O busca el país por su nombre.").grid(
            row=1, column=7, columnspan=2, padx=(8, 0), pady=(8, 0), sticky="w"
        )
        self.var_incremental = tk.BooleanVar(value=False)
        ttk.Checkbutton(params, text="Solo lo nuevo (lastInterpreted)", variable=self.var_incremental).grid(
            row=4, column=2, columnspan=3, pady=(8, 0), sticky="w"
        )

        avanzadas = ttk.LabelFrame(self.marco, text="Opciones avanzadas", padding=8)
        avanzadas.pack(fill="x", pady=(0, 8))
        self.var_forzar_particion = tk.StringVar(value="")
        ttk.Label(avanzadas, text="Forzar partición:").pack(side="left", padx=(0, 6))
        ttk.Combobox(
            avanzadas,
            textvariable=self.var_forzar_particion,
            values=("", "año", "latitud"),
            width=10,
            state="readonly",
        ).pack(side="left", padx=(0, 12))
        ttk.Label(
            avanzadas,
            text="Vacío = automático (>100.000). «latitud» parte por franjas aunque el total sea menor.",
        ).pack(side="left")

        ttk.Label(params, text="Buscar país:").grid(row=2, column=0, padx=(0, 4), pady=(8, 0), sticky="w")
        self.var_buscar_pais = tk.StringVar()
        entrada_pais = ttk.Entry(params, textvariable=self.var_buscar_pais, width=28)
        entrada_pais.grid(row=2, column=1, columnspan=2, padx=(0, 12), pady=(8, 0), sticky="w")
        entrada_pais.bind("<KeyRelease>", self._filtrar_paises_gbif)
        ttk.Label(params, text="Pulsa una fila para añadir el código a Países.").grid(
            row=2, column=3, columnspan=5, padx=(0, 4), pady=(8, 0), sticky="w"
        )

        como = ttk.Label(
            self.marco,
            text=(
                "Cómo se traen: el nombre se resuelve con Taxon API v2, búsqueda exacta en GBIF Backbone. "
                "Por cada país se pagina /v1/occurrence/search, solo con coordenadas y con el periodo de arriba, "
                "hasta el máximo de registros de toda la consulta. Si GBIF anuncia más de 100.000, "
                "hay que partir por años. Después se piden la organización y el dataset de esos registros "
                f"y se guardan en {destino_en_uso()} el taxón, las organizaciones, los datasets y las ocurrencias. "
                "Cargar especies disponibles lista hasta cinco especies de cada clase con coordenadas "
                "para esos países y ese periodo. Pulsa una fila para rellenar Especie."
            ),
            wraplength=1080,
            justify="left",
        )
        como.pack(fill="x", pady=(0, 8))

        marco_paises = ttk.LabelFrame(self.marco, text="Países que admite GBIF", padding=8)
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

        marco_especies = ttk.LabelFrame(self.marco, text="Especies con coordenadas", padding=8)
        marco_especies.pack(fill="both", expand=True, pady=(0, 8))
        columnas_esp = ("clase", "familia", "especie", "registros")
        self.tree_especies = ttk.Treeview(
            marco_especies, columns=columnas_esp, show="headings", selectmode="browse", height=8
        )
        for col, texto, ancho in (
            ("clase", "Clase", 140),
            ("familia", "Familia", 160),
            ("especie", "Especie", 280),
            ("registros", "Con coordenadas", 120),
        ):
            self.tree_especies.heading(col, text=texto)
            self.tree_especies.column(col, width=ancho, anchor="w")
        self.tree_especies.column("registros", anchor="e")
        for codigo, (fondo, texto) in COLORES_UICN.items():
            self.tree_especies.tag_configure(codigo, background=fondo, foreground=texto)
        ttk.Label(
            marco_especies,
            text=leyenda_uicn(),
            wraplength=720,
            justify="left",
        ).pack(side="bottom", anchor="w", pady=(4, 0))
        scroll_esp = ttk.Scrollbar(marco_especies, orient="vertical", command=self.tree_especies.yview)
        self.tree_especies.configure(yscrollcommand=scroll_esp.set)
        self.tree_especies.pack(side="left", fill="both", expand=True)
        scroll_esp.pack(side="right", fill="y")
        self.tree_especies.insert("", "end", iid="vacio", values=("", "", "Pulsa Cargar especies disponibles.", ""))
        self.tree_especies.bind("<<TreeviewSelect>>", self._usar_especie_catalogo)

        progreso = ttk.Frame(self.marco)
        progreso.pack(fill="x", pady=(0, 8))
        self.lbl_progreso = ttk.Label(progreso, text="Sin descarga en curso.")
        self.lbl_progreso.pack(anchor="w")
        self.barra_progreso = ttk.Progressbar(progreso, mode="determinate")
        self.barra_progreso.pack(fill="x", pady=(4, 0))

        marco_log = ttk.LabelFrame(self.marco, text="Detalle de la descarga", padding=8)
        marco_log.pack(fill="both", expand=True)
        self.txt_log = tk.Text(marco_log, wrap="word", font=("Consolas", 9), state="disabled")
        scroll_log = ttk.Scrollbar(marco_log, orient="vertical", command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=scroll_log.set)
        self.txt_log.pack(side="left", fill="both", expand=True)
        scroll_log.pack(side="right", fill="y")

    def _volcar_log(self, mensajes: list[str]) -> None:
        self.txt_log.configure(state="normal")
        for mensaje in mensajes:
            self.txt_log.insert("end", mensaje + "\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _aplicar_progreso(self, valor: int, maximo: int, texto: str) -> None:
        self.barra_progreso.configure(maximum=max(maximo, 1), value=min(valor, max(maximo, 1)))
        self.lbl_progreso.configure(text=texto)

    def _poner_progreso(self, valor: int, maximo: int, texto: str) -> None:
        self.tarea.publicar_progreso(valor, maximo, texto, self._aplicar_progreso)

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
        self.var_paises_ing.set(anadir_codigo_pais(self.var_paises_ing.get(), seleccion[0]))

    def _usar_especie_catalogo(self, _evento=None) -> None:
        seleccion = self.tree_especies.selection()
        if not seleccion or seleccion[0] == "vacio":
            return
        nombre = self._cientifico_de_fila.get(seleccion[0]) or self.tree_especies.set(seleccion[0], "especie")
        if nombre:
            self.var_especie_ing.set(nombre)

    def cargar_especies_disponibles(self) -> None:
        try:
            paises = paises_ingesta(self.var_paises_ing.get())
            filtro = filtro_gbif(self.var_desde_ing.get(), self.var_hasta_ing.get())
        except ValueError as exc:
            messagebox.showwarning("Revisa el filtro", str(exc))
            return
        self.btn_especies.configure(state="disabled")
        self.btn_descargar.configure(state="disabled")
        self._poner_progreso(0, 1, "Buscando especies con coordenadas en GBIF...")
        self.tarea_catalogo.iniciar(self._worker_especies, paises, filtro)

    def _worker_especies(self, paises: list[str], filtro: dict[str, str]) -> None:
        try:
            especies = listar_especies_con_coordenadas(
                paises=paises,
                year_range=filtro.get("year"),
                event_date=filtro.get("eventDate"),
                on_progreso=lambda mensaje: self.ctx.en_principal(
                    lambda texto=mensaje: self.lbl_progreso.configure(text=texto)
                ),
            )
            self.ctx.en_principal(lambda: self._pintar_especies(especies, paises, filtro))
        except Exception as exc:
            error = str(exc)
            self.ctx.en_principal(lambda mensaje=error: messagebox.showerror("Especies disponibles", mensaje))
            self.ctx.en_principal(lambda: self.lbl_progreso.configure(text="No se pudo cargar el listado de especies."))
        finally:
            self.ctx.en_principal(lambda: self.btn_especies.configure(state="normal"))
            self.ctx.en_principal(lambda: self.btn_descargar.configure(state="normal"))

    def _pintar_especies(self, especies: list[dict], paises: list[str], filtro: dict[str, str]) -> None:
        hijos = self.tree_especies.get_children()
        if hijos:
            self.tree_especies.delete(*hijos)
        if not especies:
            self.tree_especies.insert("", "end", iid="vacio", values=("", "", "GBIF no ha devuelto especies.", ""))
            self.lbl_progreso.configure(text="Sin especies para esos países y ese periodo.")
            return
        self._cientifico_de_fila = {}
        for indice, especie in enumerate(especies):
            cientifico = especie.get("nombre_cientifico") or ""
            clave = especie.get("taxon_key")
            ficha = self.ctx.estado.fichas_por_clave.get(int(clave)) if clave else None
            visible = etiqueta_especie(cientifico, ficha[1]) if ficha else cientifico
            categoria = ficha[2] if ficha else None
            iid = f"esp-{indice}"
            self._cientifico_de_fila[iid] = cientifico
            self.tree_especies.insert(
                "",
                "end",
                iid=iid,
                tags=(categoria,) if categoria in COLORES_UICN else (),
                values=(
                    especie.get("clase") or "",
                    especie.get("familia") or "",
                    visible,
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
            paises = paises_ingesta(self.var_paises_ing.get())
            filtro_fecha = filtro_gbif(self.var_desde_ing.get(), self.var_hasta_ing.get())
        except ValueError as exc:
            messagebox.showwarning("Revisa el filtro", str(exc))
            return
        try:
            maximo = leer_maximo_registros(self.var_max_ing.get())
        except ValueError as exc:
            messagebox.showwarning("Revisa el máximo", str(exc))
            return
        if not especie:
            messagebox.showwarning("Falta la especie", "Escribe un nombre científico o pulsa una fila del listado.")
            return
        if self.ctx.estado.migraciones_pendientes:
            messagebox.showwarning(
                "Migraciones pendientes",
                "La ventana no guardará hasta ejecutar uv run python -m herramientas.migrar.",
            )
            return
        self.btn_descargar.configure(state="disabled")
        self.btn_especies.configure(state="disabled")
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.configure(state="disabled")
        periodo = ", ".join(f"{clave}={valor}" for clave, valor in filtro_fecha.items()) or "sin filtro de fecha"
        self.ctx.log(
            f"Cómo se trae: Taxon API v2 resuelve exactamente «{especie}» en GBIF Backbone. "
            f"Después, por cada país, /v1/occurrence/search con taxonKey, country, hasCoordinate=true, "
            f"{periodo}, máximo {maximo:,} en total."
        )
        self._poner_progreso(0, 1, "Resolviendo el nombre en GBIF...")
        self.tarea.iniciar(self._worker_descarga, especie, paises, filtro_fecha, maximo, self.var_gadm.get().strip())
        self.btn_cancelar.configure(state="normal")

    def cargar_gadm_async(self) -> None:
        """Rellena el combo GADM fuera del hilo de la ventana."""

        def trabajo() -> None:
            try:
                with self.ctx.sesion() as session:
                    pares = listar_gadm_nivel1(session)
            except Exception:
                pares = []
            valores = [f"{nombre} ({gid})" for gid, nombre in pares]
            self.ctx.en_principal(lambda: self.cb_gadm.configure(values=valores))

        threading.Thread(target=trabajo, daemon=True).start()

    def _cargar_gadm(self) -> None:
        try:
            with self.ctx.sesion() as session:
                pares = listar_gadm_nivel1(session)
        except Exception:
            pares = []
        self.cb_gadm["values"] = [f"{nombre} ({gid})" for gid, nombre in pares]

    def _worker_descarga(
        self,
        especie: str,
        paises: list[str],
        anios: dict[str, str],
        maximo: int,
        gadm: str,
    ) -> None:
        try:
            def _preguntar_si_no(titulo: str, mensaje: str) -> bool:
                caja: list[bool] = []

                def _preguntar() -> None:
                    caja.append(messagebox.askyesno(titulo, mensaje))

                self.ctx.en_principal(_preguntar)
                while not caja and not self.tarea.cancelada():
                    import time

                    time.sleep(0.1)
                return bool(caja and caja[0])

            def confirmar(est: Estimacion) -> bool:
                return _preguntar_si_no(
                    "Confirmar descarga",
                    f"GBIF anuncia {est.total_gbif:,} registros (~{est.mb_estimados:.1f} MB, "
                    f"{len(est.trozos)} trozos). El máximo es {est.maximo:,}. ¿Continuar?",
                )

            def proponer_download(est: Estimacion) -> bool:
                return _preguntar_si_no(
                    "Download API recomendada",
                    f"Hay {est.total_gbif:,} registros (>100.000) y credenciales GBIF. "
                    "La Download API no tiene tope de búsqueda y aporta DOI. "
                    "¿Usarla ahora? (No = partición por latitud.)",
                )

            forzar = (self.var_forzar_particion.get() or "").strip() or None
            resumen = ejecutar_ingesta(
                especie,
                paises,
                anios,
                maximo,
                gadm or None,
                sesion_bd=self.ctx.sesion,
                on_log=self.ctx.log,
                on_progreso=self._poner_progreso,
                cancelado=self.tarea.cancelada,
                confirmar=confirmar,
                proponer_download_api=proponer_download if hay_credenciales_gbif() else None,
                incremental=self.var_incremental.get(),
                forzar_particion=forzar,
            )
            if resumen.doi:
                self.ctx.log(f"DOI de la descarga: {resumen.doi}")
            if resumen.estado not in ("cancelada", "vacia", "bloqueada"):
                self.ctx.en_principal(lambda: self.ctx.publicar("descarga_lista"))
        except Exception as exc:
            self.ctx.log(f"No se pudo completar la descarga: {exc}")
            self._poner_progreso(0, 1, "La descarga no se ha completado.")
        finally:
            self.ctx.en_principal(lambda: self.btn_descargar.configure(state="normal"))
            self.ctx.en_principal(lambda: self.btn_especies.configure(state="normal"))
            self.ctx.en_principal(lambda: self.btn_cancelar.configure(state="disabled"))

    def _abrir_historial(self) -> None:
        ventana = tk.Toplevel(self.marco)
        ventana.title("Historial de ingestas")
        ventana.geometry("780x360")
        columnas = ("id", "nombre", "estado", "metodo", "descargados", "doi")
        tabla = ttk.Treeview(ventana, columns=columnas, show="headings", height=12)
        for col, titulo in zip(
            columnas,
            ("ID", "Nombre", "Estado", "Método", "Descargados", "DOI"),
        ):
            tabla.heading(col, text=titulo)
            tabla.column(col, width=100 if col != "nombre" else 180)
        tabla.pack(fill="both", expand=True, padx=8, pady=8)
        filas = listar_ingestas(self.ctx.sesion)
        for fila in filas:
            tabla.insert(
                "",
                "end",
                iid=str(fila["id"]),
                values=(
                    fila["id"],
                    fila.get("nombre") or "",
                    fila.get("estado") or "",
                    fila.get("metodo") or "",
                    fila.get("descargados") or 0,
                    fila.get("doi") or "",
                ),
            )

        def _repetir(solo_nuevo: bool) -> None:
            seleccion = tabla.selection()
            if not seleccion:
                messagebox.showinfo("Historial", "Elige una ingesta.")
                return
            fila = next(f for f in filas if str(f["id"]) == seleccion[0])
            filtros = fila.get("filtros") or {}
            self.var_especie_ing.set(str(filtros.get("nombre") or self.var_especie_ing.get()))
            self.var_paises_ing.set(",".join(filtros.get("paises") or []))
            year = filtros.get("year") or ""
            if year and "," in str(year):
                a, b = str(year).split(",", 1)
                self.var_desde_ing.set(a.strip())
                self.var_hasta_ing.set(b.strip())
            elif year:
                self.var_desde_ing.set(str(year))
                self.var_hasta_ing.set(str(year))
            self.var_incremental.set(solo_nuevo)
            ventana.destroy()
            if fila.get("estado") == "cancelada" and not solo_nuevo:
                self._reanudar_ingesta(int(fila["id"]))
            else:
                self.iniciar_descarga()

        botones = ttk.Frame(ventana)
        botones.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Button(botones, text="Repetir", command=lambda: _repetir(False)).pack(side="left", padx=(0, 8))
        ttk.Button(botones, text="Repetir solo lo nuevo", command=lambda: _repetir(True)).pack(side="left")

    def _reanudar_ingesta(self, ingesta_id: int) -> None:
        self.btn_descargar.configure(state="disabled")
        self.btn_cancelar.configure(state="normal")

        def _worker() -> None:
            try:
                ejecutar_ingesta(
                    self.var_especie_ing.get().strip(),
                    paises_ingesta(self.var_paises_ing.get()),
                    filtro_gbif(self.var_desde_ing.get(), self.var_hasta_ing.get()),
                    leer_maximo_registros(self.var_max_ing.get()),
                    self.var_gadm.get().strip() or None,
                    sesion_bd=self.ctx.sesion,
                    on_log=self.ctx.log,
                    on_progreso=self._poner_progreso,
                    cancelado=self.tarea.cancelada,
                    confirmar=lambda _e: True,
                    reanudar_id=ingesta_id,
                )
                self.ctx.en_principal(lambda: self.ctx.publicar("descarga_lista"))
            except Exception as exc:
                self.ctx.log(f"No se pudo reanudar: {exc}")
            finally:
                self.ctx.en_principal(lambda: self.btn_descargar.configure(state="normal"))
                self.ctx.en_principal(lambda: self.btn_cancelar.configure(state="disabled"))

        self.tarea.iniciar(_worker)

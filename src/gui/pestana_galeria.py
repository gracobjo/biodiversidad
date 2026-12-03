"""Pestaña Galería: miniaturas StillImage con los filtros de Consultar."""

from __future__ import annotations

import logging
import webbrowser
from pathlib import Path
from typing import Any

import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from galeria_imagenes import (
    autor_media,
    cargar_miniatura,
    licencia_media,
    medias_still,
)
from gui.comun import (
    leyenda_uicn,
    ControlesConsulta,
    destino_en_uso,
    parametros_consulta,
    pintar_etiqueta_uicn,
)
from gui.hilos import TareaEnSegundoPlano
from models import Ocurrencia
from repository import BiodiversidadRepository

TAMANO_PAGINA = 48
COLUMNAS = 6
logger = logging.getLogger(__name__)


def _imagen_tk(ruta: Path, master: tk.Misc, *, escala: int = 1) -> ImageTk.PhotoImage:
    with Image.open(ruta) as imagen:
        if escala != 1:
            imagen = imagen.resize((imagen.width * escala, imagen.height * escala), Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(imagen, master=master)


class PestanaGaleria:
    titulo = "Galería"

    def __init__(self, padre: ttk.Frame, ctx: Any) -> None:
        self.ctx = ctx
        self.marco = padre
        self.tarea = TareaEnSegundoPlano(ctx)
        self._fotos: list[dict[str, Any]] = []
        self._pagina = 0
        self._fotos_tk: list[ImageTk.PhotoImage] = []
        self._construir()
        self.ctx.suscribir("catalogo_listo", lambda **_: self._rellenar_especies())

    def _construir(self) -> None:
        filtros = ttk.LabelFrame(self.marco, text="Filtros", padding=10)
        filtros.pack(fill="x", pady=(0, 8))

        ttk.Label(filtros, text="Especie:").grid(row=0, column=0, sticky="w", padx=(0, 4))
        self.var_especie = tk.StringVar(value="Todas las especies")
        self.cb_especie = ttk.Combobox(
            filtros, textvariable=self.var_especie, values=("Todas las especies",), state="readonly", width=36
        )
        self.cb_especie.grid(row=0, column=1, sticky="w", padx=(0, 12))
        self.lbl_uicn = tk.Label(filtros, text="", width=4, font=("Segoe UI", 9, "bold"), padx=4)
        self.lbl_uicn.grid(row=0, column=2, sticky="w")

        ttk.Label(filtros, text="País:").grid(row=0, column=3, sticky="w", padx=(8, 4))
        self.var_pais = tk.StringVar(value="ES + PT")
        self.cb_pais = ttk.Combobox(
            filtros, textvariable=self.var_pais, values=("Todos", "ES + PT", "ES", "PT"), width=14
        )
        self.cb_pais.grid(row=0, column=4, sticky="w", padx=(0, 12))

        ttk.Label(filtros, text="Desde:").grid(row=0, column=5, sticky="w", padx=(0, 4))
        self.var_desde = tk.StringVar(value="2015")
        ttk.Entry(filtros, textvariable=self.var_desde, width=10).grid(row=0, column=6, sticky="w", padx=(0, 8))
        ttk.Label(filtros, text="Hasta:").grid(row=0, column=7, sticky="w", padx=(0, 4))
        self.var_hasta = tk.StringVar(value="2025")
        ttk.Entry(filtros, textvariable=self.var_hasta, width=10).grid(row=0, column=8, sticky="w")

        ttk.Label(filtros, text="Comunidad:").grid(row=1, column=0, sticky="w", pady=(8, 0), padx=(0, 4))
        self.var_comunidad = tk.StringVar(value="Todas las comunidades")
        self.cb_comunidad = ttk.Combobox(
            filtros, textvariable=self.var_comunidad, values=("Todas las comunidades",), state="readonly", width=28
        )
        self.cb_comunidad.grid(row=1, column=1, columnspan=2, sticky="w", pady=(8, 0))

        self.var_solo_lobo = tk.BooleanVar(value=False)
        self.chk_lobo = ttk.Checkbutton(filtros, text="Excluir perro doméstico", variable=self.var_solo_lobo)
        self.chk_lobo.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.var_excluir_graves = tk.BooleanVar(value=False)
        ttk.Checkbutton(filtros, text="Excluir problemas graves", variable=self.var_excluir_graves).grid(
            row=2, column=2, columnspan=2, sticky="w", pady=(8, 0)
        )
        self.var_excluir_duplicados = tk.BooleanVar(value=False)
        ttk.Checkbutton(filtros, text="Excluir duplicados probables", variable=self.var_excluir_duplicados).grid(
            row=2, column=4, columnspan=2, sticky="w", pady=(8, 0)
        )
        self.var_solo_amenazadas = tk.BooleanVar(value=False)
        ttk.Checkbutton(filtros, text="Solo amenazadas (CR, EN, VU)", variable=self.var_solo_amenazadas).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )
        self.var_excluir_domesticas = tk.BooleanVar(value=False)
        ttk.Checkbutton(filtros, text="Excluir especies domésticas", variable=self.var_excluir_domesticas).grid(
            row=3, column=2, columnspan=2, sticky="w", pady=(8, 0)
        )
        self.var_excluir_retirados = tk.BooleanVar(value=True)
        ttk.Checkbutton(filtros, text="Excluir retirados", variable=self.var_excluir_retirados).grid(
            row=3, column=4, columnspan=2, sticky="w", pady=(8, 0)
        )
        self.var_uso_comercial = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filtros,
            text="Solo uso comercial (CC0 y CC BY)",
            variable=self.var_uso_comercial,
        ).grid(row=5, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Label(
            filtros,
            text="Deja fuera CC BY-NC, otras licencias y las desconocidas. Las fotos CC BY-NC tampoco se muestran.",
        ).grid(row=6, column=0, columnspan=6, sticky="w")
        ttk.Label(filtros, text=leyenda_uicn(), wraplength=900, justify="left").grid(
            row=4, column=0, columnspan=6, sticky="w", pady=(8, 0)
        )

        barra = ttk.Frame(self.marco)
        barra.pack(fill="x", pady=(0, 8))
        self.btn_cargar = ttk.Button(barra, text="Cargar fotos", command=self.cargar)
        self.btn_cargar.pack(side="left")
        self.btn_cancelar = ttk.Button(barra, text="Cancelar", command=self.tarea.cancelacion.set, state="disabled")
        self.btn_cancelar.pack(side="left", padx=(8, 0))
        ttk.Button(barra, text="Quitar filtros", command=self.quitar_filtros).pack(side="left", padx=(8, 0))
        self.btn_ant = ttk.Button(barra, text="Anterior", command=lambda: self._paginar(-1), state="disabled")
        self.btn_ant.pack(side="left", padx=(16, 0))
        self.btn_sig = ttk.Button(barra, text="Siguiente", command=lambda: self._paginar(1), state="disabled")
        self.btn_sig.pack(side="left", padx=(8, 0))
        self.lbl_estado = ttk.Label(barra, text=f"Fotos StillImage de {destino_en_uso()}.")
        self.lbl_estado.pack(side="left", padx=(16, 0))

        self.lienzo = tk.Canvas(self.marco, highlightthickness=0)
        scroll = ttk.Scrollbar(self.marco, orient="vertical", command=self.lienzo.yview)
        self.lienzo.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.lienzo.pack(side="left", fill="both", expand=True)
        self.marco_fotos = ttk.Frame(self.lienzo)
        self.lienzo.create_window((0, 0), window=self.marco_fotos, anchor="nw")
        self.marco_fotos.bind("<Configure>", lambda _e: self.lienzo.configure(scrollregion=self.lienzo.bbox("all")))

    def _controles(self) -> ControlesConsulta:
        return ControlesConsulta(
            especie=self.var_especie.get(),
            pais=self.var_pais.get(),
            desde=self.var_desde.get(),
            hasta=self.var_hasta.get(),
            comunidad=self.var_comunidad.get(),
            limite="5000",
            solo_lobo=self.var_solo_lobo.get(),
            mapa_taxones=self.ctx.estado.mapa_taxones,
            excluir_graves=self.var_excluir_graves.get(),
            excluir_duplicados=self.var_excluir_duplicados.get(),
            solo_amenazadas=self.var_solo_amenazadas.get(),
            excluir_domesticas=self.var_excluir_domesticas.get(),
            excluir_retirados=self.var_excluir_retirados.get(),
            uso="comercial" if self.var_uso_comercial.get() else "todo",
        )

    def poner_paises(self, opciones: list[str]) -> None:
        actual = self.var_pais.get()
        self.cb_pais["values"] = opciones
        if actual in opciones:
            self.var_pais.set(actual)
        elif opciones:
            self.var_pais.set(opciones[0])

    def actualizar_comunidades(
        self,
        repo_existente: BiodiversidadRepository | None = None,
        comunidades: list[str] | None = None,
    ) -> None:
        if comunidades is None:
            if repo_existente is not None:
                comunidades = repo_existente.listar_comunidades(paises=None)
            else:
                with self.ctx.sesion() as session:
                    comunidades = BiodiversidadRepository(session).listar_comunidades(paises=None)
        self.cb_comunidad["values"] = ["Todas las comunidades", *comunidades]
        if self.var_comunidad.get() not in self.cb_comunidad["values"]:
            self.var_comunidad.set("Todas las comunidades")

    def aplicar_especies(self) -> None:
        nombres = ["Todas las especies", *sorted(self.ctx.estado.mapa_taxones)]
        self.cb_especie["values"] = nombres
        if self.var_especie.get() not in nombres:
            self.var_especie.set("Todas las especies")
        pintar_etiqueta_uicn(self.lbl_uicn, self.ctx.estado.iucn_por_etiqueta.get(self.var_especie.get()))

    def quitar_filtros(self) -> None:
        self.var_especie.set("Todas las especies")
        self.var_pais.set("ES + PT" if "ES + PT" in self.cb_pais["values"] else self.cb_pais["values"][0])
        self.var_desde.set("2015")
        self.var_hasta.set("2025")
        self.var_comunidad.set("Todas las comunidades")
        for var in (
            self.var_solo_lobo,
            self.var_excluir_graves,
            self.var_excluir_duplicados,
            self.var_solo_amenazadas,
            self.var_excluir_domesticas,
            self.var_uso_comercial,
        ):
            var.set(False)
        self.var_excluir_retirados.set(True)
        pintar_etiqueta_uicn(self.lbl_uicn, None)

    def _rellenar_especies(self) -> None:
        self.aplicar_especies()
        self.actualizar_comunidades()

    def cargar(self) -> None:
        self.btn_cargar.configure(state="disabled")
        self.btn_cancelar.configure(state="normal")
        self.lbl_estado.configure(text="Buscando ocurrencias con foto...")
        self.tarea.iniciar(self._worker_cargar)

    def _worker_cargar(self) -> None:
        try:
            parametros = parametros_consulta(self._controles())
            with self.ctx.sesion() as session:
                repo = BiodiversidadRepository(session)
                ocurrencias = list(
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
                        excluir_graves=parametros["excluir_graves"],
                        excluir_duplicados=parametros["excluir_duplicados"],
                        solo_amenazadas=parametros["solo_amenazadas"],
                        excluir_domesticas=parametros["excluir_domesticas"],
                        excluir_retirados=parametros["excluir_retirados"],
                        uso=parametros["uso"],
                    )
                )
            from galeria_imagenes import foto_permitida

            fotos: list[dict[str, Any]] = []
            omitidas_nc = 0
            for occ in ocurrencias:
                for media in medias_still(occ.raw_json):
                    if foto_permitida(licencia_media(media), parametros["uso"]):
                        fotos.append({"occ": occ, "media": media})
                    elif parametros["uso"] == "comercial":
                        from licencias import normalizar_licencia

                        if normalizar_licencia(licencia_media(media)) == "CC-BY-NC":
                            omitidas_nc += 1
            self._omitidas_nc = omitidas_nc
            self._fotos = fotos
            self._pagina = 0
            self.ctx.en_principal(self._mostrar_pagina)
        except Exception as exc:
            self.ctx.en_principal(lambda: messagebox.showerror("Galería", str(exc)))
            self.ctx.en_principal(lambda: self.lbl_estado.configure(text=str(exc)))
        finally:
            self.ctx.en_principal(lambda: self.btn_cargar.configure(state="normal"))
            self.ctx.en_principal(lambda: self.btn_cancelar.configure(state="disabled"))

    def _paginar(self, delta: int) -> None:
        self._pagina = max(0, self._pagina + delta)
        self._mostrar_pagina()

    def _mostrar_pagina(self) -> None:
        for hijo in self.marco_fotos.winfo_children():
            hijo.destroy()
        self._fotos_tk.clear()
        inicio = self._pagina * TAMANO_PAGINA
        lote = self._fotos[inicio : inicio + TAMANO_PAGINA]
        total_pag = max(1, (len(self._fotos) + TAMANO_PAGINA - 1) // TAMANO_PAGINA)
        aviso = ""
        omitidas = getattr(self, "_omitidas_nc", 0)
        if omitidas:
            aviso = f" Fotos omitidas por licencia CC BY-NC: {omitidas}."
        self.lbl_estado.configure(
            text=f"{len(self._fotos)} fotos. Página {self._pagina + 1}/{total_pag}.{aviso}"
        )
        self.btn_ant.configure(state="normal" if self._pagina > 0 else "disabled")
        self.btn_sig.configure(
            state="normal" if inicio + TAMANO_PAGINA < len(self._fotos) else "disabled"
        )
        self.btn_cancelar.configure(state="normal")
        self._marcos_foto: list[ttk.Frame] = []
        self._hechas = 0
        self._total_lote = len(lote)
        for i, item in enumerate(lote):
            fila, col = divmod(i, COLUMNAS)
            marco = ttk.Frame(self.marco_fotos, padding=4)
            marco.grid(row=fila, column=col, sticky="nsew")
            ttk.Label(marco, text="…").pack()
            occ = item["occ"]
            ttk.Label(marco, text=(occ.scientific_name or "")[:28], wraplength=160).pack()
            self._marcos_foto.append(marco)
        self.tarea.iniciar(self._worker_miniaturas, lote)

    def _worker_miniaturas(self, lote: list[dict[str, Any]]) -> None:
        import time
        from concurrent.futures import ThreadPoolExecutor, as_completed

        t0 = time.perf_counter()

        def una(indice: int, item: dict[str, Any]) -> tuple[int, dict[str, Any], Path | None]:
            if self.tarea.cancelada():
                return indice, item, None
            occ: Ocurrencia = item["occ"]
            media = item["media"]
            ruta = None
            try:
                # Thumbor GBIF: /v1/image/cache/{ancho}x/occurrence/{id}/media/{md5}
                ruta = cargar_miniatura(int(occ.occurrence_key), media["identifier"])
            except Exception:
                ruta = None
            return indice, item, ruta

        with ThreadPoolExecutor(max_workers=6) as pool:
            futuros = [pool.submit(una, i, item) for i, item in enumerate(lote)]
            for futuro in as_completed(futuros):
                if self.tarea.cancelada():
                    break
                indice, item, ruta = futuro.result()
                self._hechas += 1
                hechas = self._hechas
                total = self._total_lote
                self.ctx.en_principal(lambda i=indice, it=item, r=ruta: self._pintar_una(i, it, r))
                self.tarea.publicar_progreso(hechas, total, f"Miniatura {hechas}/{total}", self._progreso)
        segundos = round(time.perf_counter() - t0, 2)
        self.ctx.en_principal(lambda: self._fin_carga(segundos))

    def _progreso(self, valor: int, maximo: int, texto: str) -> None:
        self.lbl_estado.configure(text=texto)

    def _pintar_una(self, indice: int, item: dict[str, Any], ruta: Path | None) -> None:
        if indice < 0 or indice >= len(self._marcos_foto):
            return
        marco = self._marcos_foto[indice]
        for hijo in marco.winfo_children():
            hijo.destroy()
        if ruta and ruta.exists():
            try:
                img = _imagen_tk(ruta, marco)
                self._fotos_tk.append(img)
                ttk.Button(marco, image=img, command=lambda it=item: self._detalle(it)).pack()
            except (OSError, tk.TclError):
                logger.exception("No se pudo mostrar la miniatura %s", ruta)
                ttk.Label(marco, text="(sin preview)").pack()
        else:
            ttk.Label(marco, text="(error)").pack()
        occ = item["occ"]
        ttk.Label(marco, text=(occ.scientific_name or "")[:28], wraplength=160).pack()

    def _fin_carga(self, segundos: float) -> None:
        self.btn_cancelar.configure(state="disabled")
        self.lbl_estado.configure(
            text=f"{len(self._fotos)} fotos. Página {self._pagina + 1}. Carga {segundos}s."
        )

    def _detalle(self, item: dict[str, Any]) -> None:
        occ: Ocurrencia = item["occ"]
        media = item["media"]
        ventana = tk.Toplevel(self.marco)
        ventana.title(occ.scientific_name or "Foto")
        ventana.geometry("780x720")
        autor = autor_media(media)
        licencia = licencia_media(media)
        ficha = self.ctx.estado.fichas_por_clave.get(int(occ.species_key or occ.taxon_key or 0))
        comun = ficha[1] if ficha else None
        uicn = ficha[2] if ficha else None
        ruta = None
        try:
            ruta = cargar_miniatura(int(occ.occurrence_key), media["identifier"])
        except RuntimeError as exc:
            messagebox.showerror("Galería", str(exc), parent=ventana)
        if ruta and ruta.exists():
            try:
                img = _imagen_tk(ruta, ventana, escala=2)
                self._fotos_tk.append(img)
                ttk.Label(ventana, image=img).pack(pady=8)
            except (OSError, tk.TclError):
                logger.exception("No se pudo mostrar la imagen de detalle %s", ruta)
                ttk.Label(ventana, text="No se pudo mostrar la imagen.").pack(pady=8)
        ttk.Label(
            ventana,
            text=f"Autor: {autor}\nLicencia: {licencia}",
            font=("Segoe UI", 10, "bold"),
            justify="left",
        ).pack(anchor="w", padx=12)
        texto = (
            f"{occ.scientific_name or ''}"
            + (f" — {comun}" if comun else "")
            + (f"\nUICN global: {uicn}" if uicn else "")
            + f"\nFecha: {occ.event_date or occ.year or '—'}"
            + f"\nLugar: {occ.comunidad_gadm or '—'}, {occ.provincia_gadm or '—'}"
        )
        ttk.Label(ventana, text=texto, justify="left").pack(anchor="w", padx=12, pady=(8, 0))
        botones = ttk.Frame(ventana)
        botones.pack(fill="x", padx=12, pady=12)
        url_gbif = occ.gbif_url or f"https://www.gbif.org/occurrence/{occ.occurrence_key}"
        ttk.Button(botones, text="Abrir ficha GBIF", command=lambda: webbrowser.open(url_gbif)).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(
            botones, text="Abrir original", command=lambda: webbrowser.open(media["identifier"])
        ).pack(side="left")

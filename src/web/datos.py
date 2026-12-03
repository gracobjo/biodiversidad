"""Consultas cacheadas. La clave incluye los filtros."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from gui.comun import etiqueta_especie, fila_exportacion
from web.sesion import sesion_bd


@st.cache_data(ttl=300)
def catalogo_web() -> dict[str, Any]:
    """Catálogo independiente del filtro (fichas, comunidades, conteos).

    Las provincias se cargan en `provincias_web` al elegir comunidad: el
    DISTINCT de todas las provincias en MySQL costaba ~5 s en frío.
    """
    with sesion_bd() as session:
        from repository import BiodiversidadRepository

        repo = BiodiversidadRepository(session)
        fichas = repo.listar_fichas_especie()
        paises = sorted(repo.listar_paises())
        comunidades = repo.listar_comunidades(paises=None)
        mapa: dict[str, int] = {}
        taxones_kpi: list[tuple[int, str, str | None]] = []
        for clave, nombre, comun, _uicn, familia in fichas:
            etiqueta = etiqueta_especie(nombre, comun)
            mapa[etiqueta] = clave
            taxones_kpi.append((clave, etiqueta, familia))
        conteos = repo.resumen_conteo_tablas()
    return {
        "mapa_taxones": mapa,
        "taxones_kpi": taxones_kpi,
        "paises": paises,
        "comunidades": comunidades,
        "conteos": conteos,
    }


@st.cache_data(ttl=300)
def provincias_web(comunidad: str) -> list[str]:
    """Provincias de una comunidad concreta (caché aparte)."""
    with sesion_bd() as session:
        from repository import BiodiversidadRepository

        return BiodiversidadRepository(session).listar_provincias(paises=None, comunidad=comunidad)


@st.cache_data(ttl=120)
def contar_filtrado(_clave: tuple, kwargs: dict[str, Any]) -> int:
    with sesion_bd() as session:
        from repository import BiodiversidadRepository

        return BiodiversidadRepository(session).contar_ocurrencias(**kwargs)


@st.cache_data(ttl=120)
def pagina_ocurrencias(_clave: tuple, kwargs: dict[str, Any], limite: int, offset: int) -> list[dict[str, Any]]:
    with sesion_bd() as session:
        from repository import BiodiversidadRepository

        filas = BiodiversidadRepository(session).buscar_ocurrencias(**kwargs, limite=limite, offset=offset)
        return [fila_exportacion(o) for o in filas]


@st.cache_data(ttl=120)
def tabla_mapa(_clave: tuple, kwargs: dict[str, Any], limite: int = 2500) -> pd.DataFrame:
    with sesion_bd() as session:
        from repository import BiodiversidadRepository

        filas = BiodiversidadRepository(session).buscar_ocurrencias(**kwargs, limite=limite)
        return pd.DataFrame([fila_exportacion(o) for o in filas])


@st.cache_data(ttl=180)
def metricas_resumen(_clave: tuple, kwargs: dict[str, Any]) -> dict[str, Any]:
    """Métricas del filtro. Los conteos globales van en catalogo_web (caché aparte)."""
    with sesion_bd() as session:
        from repository import BiodiversidadRepository

        repo = BiodiversidadRepository(session)
        total = repo.contar_ocurrencias(**kwargs)
        muestra = list(repo.buscar_ocurrencias(**kwargs, limite=5000))
        especies = len({o.species_key or o.taxon_key for o in muestra})
        con_foto = sum(1 for o in muestra if o.url_primera_imagen)
        con_coords = sum(
            1 for o in muestra if o.decimal_latitude is not None and o.decimal_longitude is not None
        )
        return {
            "registros": total,
            "especies_muestra": especies,
            "con_foto_muestra": con_foto,
            "con_coords_muestra": con_coords,
            "muestra": len(muestra),
        }


@st.cache_data(ttl=180)
def fotos_galeria(_clave: tuple, kwargs: dict[str, Any], limite: int = 200) -> tuple[list[dict[str, Any]], int]:
    with sesion_bd() as session:
        from galeria_imagenes import autor_media, foto_permitida, licencia_media, medias_still
        from licencias import normalizar_licencia
        from repository import BiodiversidadRepository

        filas = BiodiversidadRepository(session).buscar_ocurrencias(**kwargs, limite=limite)
        uso = str(kwargs.get("uso") or "todo")
        salida: list[dict[str, Any]] = []
        omitidas_nc = 0
        for occ in filas:
            for media in medias_still(occ.raw_json):
                ident = media.get("identifier")
                if not ident:
                    continue
                licencia = licencia_media(media)
                if not foto_permitida(licencia, uso):
                    if uso == "comercial" and normalizar_licencia(licencia) == "CC-BY-NC":
                        omitidas_nc += 1
                    continue
                salida.append(
                    {
                        "key": int(occ.occurrence_key),
                        "nombre": occ.scientific_name,
                        "identifier": ident,
                        "autor": autor_media(media),
                        "licencia": licencia,
                        "comunidad": occ.comunidad_gadm,
                        "fecha": occ.event_date or occ.year,
                        "gbif_url": occ.gbif_url
                        or f"https://www.gbif.org/occurrence/{occ.occurrence_key}",
                    }
                )
        return salida, omitidas_nc

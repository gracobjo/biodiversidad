"""Genera el HTML del informe y el CSV de conjunto derivado si hace falta."""

from __future__ import annotations

import base64
import html
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from exportacion_gbif import CARPETA_SALIDAS, exportar_mapa_html
from galeria_imagenes import (
    autor_media,
    cargar_miniatura,
    foto_permitida,
    licencia_media,
    medias_still,
    url_miniatura_gbif,
)
from licencias import normalizar_licencia
from gui.comun import fila_exportacion
from informes.citas import (
    citas_doi,
    conteo_por_dataset,
    escribir_csv_derivado,
    ingestas_del_filtro,
    texto_sin_doi,
)
from informes.figuras import paneles_base64
from kpis.diversidad import por_unidad
from kpis.espacial import por_especie as espacial_por_especie
from kpis.filtros import FiltroKpi, aplicar
from kpis.publicadores import por_dataset, por_licencia, por_organizacion, texto_exclusion_licencia
from kpis.tendencias import por_tendencia
from models import Ocurrencia, Taxon
from repository import BiodiversidadRepository

_PLANTILLAS = Path(__file__).resolve().parent / "plantillas"


def _ambito(filtro: FiltroKpi) -> str:
    if filtro.comunidad:
        return filtro.comunidad
    if filtro.paises:
        return ", ".join(filtro.paises)
    return "Todos los países"


def _periodo(filtro: FiltroKpi) -> str:
    if filtro.fecha_desde or filtro.fecha_hasta:
        return f"{filtro.fecha_desde or '…'} — {filtro.fecha_hasta or '…'}"
    if filtro.anio_min or filtro.anio_max:
        return f"{filtro.anio_min or '…'}–{filtro.anio_max or '…'}"
    return "Sin filtro de fecha"


def _es_grupo(filtro: FiltroKpi) -> bool:
    return bool(filtro.familia or filtro.clase) and not filtro.taxon_key and not filtro.taxon_keys


def _mapa_srcdoc(session: Session, filtro: FiltroKpi, especie: str | None) -> str:
    repo = BiodiversidadRepository(session)
    ocurrencias = repo.buscar_ocurrencias(
        paises=filtro.paises,
        solo_lobo_silvestre=filtro.solo_lobo_silvestre,
        anio_min=filtro.anio_min,
        anio_max=filtro.anio_max,
        fecha_desde=filtro.fecha_desde,
        fecha_hasta=filtro.fecha_hasta,
        comunidad=filtro.comunidad,
        taxon_key=filtro.taxon_key,
        taxon_keys=filtro.taxon_keys,
        familia=filtro.familia,
        clase=filtro.clase,
        limite=2500,
        excluir_graves=filtro.excluir_graves,
        excluir_duplicados=filtro.excluir_duplicados,
        solo_amenazadas=filtro.solo_amenazadas,
        excluir_domesticas=filtro.excluir_domesticas,
        excluir_retirados=filtro.excluir_retirados,
        uso=filtro.uso,
    )
    if not ocurrencias:
        return ""
    df = pd.DataFrame([fila_exportacion(o) for o in ocurrencias])
    ruta = CARPETA_SALIDAS / "_informe_mapa_tmp.html"
    try:
        exportar_mapa_html(df, ruta, especie=especie)
    except ValueError:
        return ""
    contenido = ruta.read_text(encoding="utf-8")
    return html.escape(contenido, quote=True)


def _fotos_informe(session: Session, filtro: FiltroKpi, limite: int = 24) -> tuple[list[dict], list[dict]]:
    repo = BiodiversidadRepository(session)
    ocurrencias = repo.buscar_ocurrencias(
        paises=filtro.paises,
        solo_lobo_silvestre=filtro.solo_lobo_silvestre,
        anio_min=filtro.anio_min,
        anio_max=filtro.anio_max,
        fecha_desde=filtro.fecha_desde,
        fecha_hasta=filtro.fecha_hasta,
        comunidad=filtro.comunidad,
        taxon_key=filtro.taxon_key,
        taxon_keys=filtro.taxon_keys,
        familia=filtro.familia,
        clase=filtro.clase,
        limite=800,
        excluir_graves=filtro.excluir_graves,
        excluir_duplicados=filtro.excluir_duplicados,
        solo_amenazadas=filtro.solo_amenazadas,
        excluir_domesticas=filtro.excluir_domesticas,
        excluir_retirados=filtro.excluir_retirados,
        uso=filtro.uso,
    )
    incrustables: list[dict] = []
    enlazadas: list[dict] = []
    omitidas_nc = 0
    for occ in ocurrencias:
        for media in medias_still(occ.raw_json):
            item = {
                "key": occ.occurrence_key,
                "nombre": occ.scientific_name,
                "url": media.get("identifier"),
                "autor": autor_media(media),
                "licencia": licencia_media(media),
                "thumb": url_miniatura_gbif(int(occ.occurrence_key), media["identifier"]),
                "b64": None,
            }
            if filtro.uso == "comercial" and normalizar_licencia(item["licencia"]) == "CC-BY-NC":
                omitidas_nc += 1
                continue
            if foto_permitida(item["licencia"], filtro.uso) and len(incrustables) < 6:
                try:
                    ruta = cargar_miniatura(int(occ.occurrence_key), media["identifier"])
                    item["b64"] = base64.b64encode(ruta.read_bytes()).decode("ascii")
                except Exception:
                    pass
                incrustables.append(item)
            else:
                enlazadas.append(item)
            if len(incrustables) + len(enlazadas) >= limite:
                return incrustables, enlazadas, omitidas_nc
    return incrustables, enlazadas, omitidas_nc


def _resumen_taxon(session: Session, filtro: FiltroKpi) -> dict[str, Any]:
    clave = filtro.taxon_key
    if not clave and filtro.taxon_keys and len(filtro.taxon_keys) == 1:
        clave = filtro.taxon_keys[0]
    if not clave:
        return {
            "cientifico": filtro.clase or filtro.familia,
            "comun": None,
            "uicn": None,
            "especies": None,
        }
    taxon = session.get(Taxon, clave)
    if not taxon:
        return {"cientifico": str(clave), "comun": None, "uicn": None, "especies": 1}
    vernaculo = taxon.nombre_comun_es
    if not vernaculo:
        for v in getattr(taxon, "vernaculos", []) or []:
            if getattr(v, "idioma", "") in ("spa", "es", "esp"):
                vernaculo = v.nombre
                break
    return {
        "cientifico": taxon.canonical_name or taxon.scientific_name,
        "comun": vernaculo,
        "uicn": taxon.iucn_categoria,
        "especies": 1,
    }


def _contar(repo: BiodiversidadRepository, filtro: FiltroKpi, **overrides) -> int:
    f = replace(filtro, **overrides) if overrides else filtro
    return repo.contar_ocurrencias(
        paises=f.paises,
        solo_lobo_silvestre=f.solo_lobo_silvestre,
        anio_min=f.anio_min,
        anio_max=f.anio_max,
        fecha_desde=f.fecha_desde,
        fecha_hasta=f.fecha_hasta,
        comunidad=f.comunidad,
        taxon_key=f.taxon_key,
        taxon_keys=f.taxon_keys,
        familia=f.familia,
        clase=f.clase,
        excluir_graves=f.excluir_graves,
        excluir_duplicados=f.excluir_duplicados,
        solo_amenazadas=f.solo_amenazadas,
        excluir_domesticas=f.excluir_domesticas,
        excluir_retirados=f.excluir_retirados,
        uso=f.uso,
    )


def generar_informe(
    session: Session,
    filtro: FiltroKpi,
    *,
    titulo: str | None = None,
    destino: Path | None = None,
    comparar: tuple[tuple[int, int], tuple[int, int]] | None = None,
) -> dict[str, Any]:
    """Escribe el HTML (y CSV derivado si no hay DOI). Devuelve rutas y cifras."""
    CARPETA_SALIDAS.mkdir(parents=True, exist_ok=True)
    repo = BiodiversidadRepository(session)

    if comparar:
        (a0, a1), (b0, b1) = comparar
        filtro = replace(
            filtro,
            periodo_a_desde=a0,
            periodo_a_hasta=a1,
            periodo_b_desde=b0,
            periodo_b_hasta=b1,
        )

    registros = _contar(repo, filtro)
    ficha = _resumen_taxon(session, filtro)
    especies = ficha["especies"]
    if especies is None:
        especies = session.scalar(
            aplicar(
                select(func.count(func.distinct(func.coalesce(Ocurrencia.species_key, Ocurrencia.taxon_key)))),
                session,
                filtro,
            )
        ) or 0

    base_sin = replace(
        filtro,
        excluir_graves=False,
        excluir_duplicados=False,
        excluir_domesticas=False,
        excluir_atipicas=False,
        excluir_incertidumbre=False,
        excluir_retirados=False,
    )
    total_bruto = _contar(repo, base_sin)
    calidad = {
        "bruto": total_bruto,
        "graves": max(0, total_bruto - _contar(repo, base_sin, excluir_graves=True)),
        "duplicados": max(0, total_bruto - _contar(repo, base_sin, excluir_duplicados=True)),
        "domesticas": max(0, total_bruto - _contar(repo, base_sin, excluir_domesticas=True)),
        "retirados": max(0, total_bruto - _contar(repo, base_sin, excluir_retirados=True)),
        "atipicas": 0,
        "incertidumbre": 0,
    }

    filtro_espacial = replace(
        filtro,
        excluir_domesticas=True,
        excluir_graves=True,
        excluir_duplicados=True,
        excluir_atipicas=True,
        excluir_incertidumbre=True,
    )
    espacial = espacial_por_especie(session, filtro_espacial)
    if espacial.especies:
        atip = incert = 0
        for esp in espacial.especies:
            if esp.medidas:
                ex = esp.medidas[0].exclusiones
                atip += ex.atipicas
                incert += ex.incertidumbre
        calidad["atipicas"] = atip
        calidad["incertidumbre"] = incert

    tendencias = por_tendencia(session, replace(filtro, solo_peninsula=True))
    diversidad = por_unidad(session, filtro, unidad="comunidad") if _es_grupo(filtro) else None

    figuras = {
        "tendencias": paneles_base64("tendencias", session, replace(filtro, solo_peninsula=True)),
        "espacial": paneles_base64("espacial", session, filtro_espacial),
        "publicadores": paneles_base64("publicadores", session, filtro),
        "diversidad": [],
    }
    if diversidad is not None:
        figuras["diversidad"] = paneles_base64("diversidad", session, filtro)

    mapa = _mapa_srcdoc(session, filtro, ficha.get("cientifico"))
    fotos_ok, fotos_link, fotos_omitidas_nc = _fotos_informe(session, filtro)
    ingestas = ingestas_del_filtro(session, filtro)
    dois = citas_doi(ingestas)
    csv_ruta = None
    if not dois:
        filas_ds = conteo_por_dataset(session, filtro)
        csv_ruta = CARPETA_SALIDAS / f"conjunto_derivado_{date.today().isoformat()}.csv"
        escribir_csv_derivado(csv_ruta, filas_ds)

    datasets = por_dataset(session, filtro, limite=10)
    organizaciones = por_organizacion(session, filtro)[:10]
    licencias = por_licencia(session, filtro)
    frase_comercial = (
        "Datos de GBIF con licencia CC0 o CC BY; se cita a los publicadores como exige la licencia"
        if filtro.uso == "comercial"
        else ""
    )

    slug = (ficha.get("cientifico") or filtro.familia or filtro.clase or "informe").replace(" ", "_")
    destino = destino or (CARPETA_SALIDAS / f"informe_{slug}_{date.today().isoformat()}.html")
    env = Environment(loader=FileSystemLoader(str(_PLANTILLAS)), autoescape=select_autoescape(["html"]))
    plantilla = env.get_template("informe.html.j2")
    html_txt = plantilla.render(
        titulo=titulo or f"Informe — {ficha.get('cientifico') or 'grupo'}",
        ambito=_ambito(filtro),
        periodo=_periodo(filtro),
        registros=registros,
        especies=especies,
        ficha=ficha,
        nota_uicn="La categoría UICN es la global, no la del Catálogo Español de Especies Amenazadas.",
        calidad=calidad,
        licencias=licencias,
        frase_comercial=frase_comercial,
        aviso_licencia=texto_exclusion_licencia(session, filtro),
        mapa_srcdoc=mapa,
        espacial=espacial,
        tendencias=tendencias,
        diversidad=diversidad,
        figuras=figuras,
        datasets=datasets,
        organizaciones=organizaciones,
        fotos_ok=fotos_ok,
        fotos_link=fotos_link,
        fotos_omitidas_nc=fotos_omitidas_nc,
        citas_doi=dois,
        texto_sin_doi=None if dois else texto_sin_doi(),
        csv_derivado=csv_ruta.name if csv_ruta else None,
        ingestas=ingestas,
        generado=date.today().isoformat(),
    )
    destino.write_text(html_txt, encoding="utf-8")

    try:
        from informes.pdf import intentar_pdf

        intentar_pdf(destino)
    except Exception:
        pass

    return {
        "html": destino,
        "csv": csv_ruta,
        "registros": registros,
        "fotos_incrustadas": len(fotos_ok),
        "fotos_enlazadas": len(fotos_link),
        "citas_doi": dois,
        "bytes": destino.stat().st_size,
        "tiene_diversidad": diversidad is not None,
    }

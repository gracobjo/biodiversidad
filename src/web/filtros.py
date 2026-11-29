"""Barra lateral con los filtros de Indicadores y st.query_params para compartir la vista."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import streamlit as st

from gui.comun import ControlesIndicador, filtro_kpi, nombres_de_familia, opciones_familias
from kpis.filtros import FiltroKpi
from web.datos import catalogo_web


def _qp_get(clave: str, defecto: str = "") -> str:
    valor = st.query_params.get(clave, defecto)
    if isinstance(valor, list):
        return str(valor[0]) if valor else defecto
    return str(valor) if valor is not None else defecto


def _qp_bool(clave: str, defecto: bool = False) -> bool:
    texto = _qp_get(clave, "1" if defecto else "0").strip().lower()
    return texto in {"1", "true", "si", "sí", "yes"}


def _escribir_query(valores: dict[str, str]) -> None:
    actual = {k: (v[0] if isinstance(v, list) else str(v)) for k, v in st.query_params.items()}
    if actual == valores:
        return
    st.query_params.clear()
    st.query_params.update(valores)


def barra_lateral() -> FiltroKpi:
    """Dibuja los filtros y devuelve un FiltroKpi. Persiste la vista en la URL."""
    cat = catalogo_web()
    mapa = cat["mapa_taxones"]
    taxones_kpi = cat["taxones_kpi"]
    paises_bd = cat["paises"]
    comunidades = cat["comunidades"]

    opciones_pais = ["Todos", "ES + PT", *sorted(paises_bd)]
    familias = opciones_familias(taxones_kpi)

    with st.sidebar:
        st.header("Filtros")
        pais = st.selectbox(
            "País",
            opciones_pais,
            index=max(0, opciones_pais.index(_qp_get("pais", "ES + PT")))
            if _qp_get("pais", "ES + PT") in opciones_pais
            else 1,
        )
        desde = st.text_input("Desde", value=_qp_get("desde", ""))
        hasta = st.text_input("Hasta", value=_qp_get("hasta", ""))
        comunidad = st.selectbox(
            "Comunidad",
            ["Todas las comunidades", *comunidades],
            index=0
            if _qp_get("comunidad") not in comunidades
            else comunidades.index(_qp_get("comunidad")) + 1,
        )
        provincias = cat["provincias"].get(comunidad if comunidad != "Todas las comunidades" else "", [])
        if comunidad == "Todas las comunidades":
            provincias = cat["provincias_todas"]
        provincia = st.selectbox(
            "Provincia",
            ["Todas las provincias", *provincias],
            index=0
            if _qp_get("provincia") not in provincias
            else provincias.index(_qp_get("provincia")) + 1,
        )
        familia = st.selectbox(
            "Familia",
            familias,
            index=familias.index(_qp_get("familia", "Todas las familias"))
            if _qp_get("familia", "Todas las familias") in familias
            else 0,
        )
        nombres_esp = nombres_de_familia(taxones_kpi, familia)
        pre = [n for n in _qp_get("especies", "").split("|") if n and n in nombres_esp]
        especies = st.multiselect("Especies", nombres_esp, default=pre)
        excluir_graves = st.checkbox("Excluir problemas graves", value=_qp_bool("graves"))
        excluir_duplicados = st.checkbox("Excluir duplicados probables", value=_qp_bool("duplicados"))
        solo_amenazadas = st.checkbox("Solo amenazadas (CR, EN, VU)", value=_qp_bool("amenazadas"))
        excluir_domesticas = st.checkbox("Excluir especies domésticas", value=_qp_bool("domesticas"))
        excluir_retirados = st.checkbox("Excluir retirados", value=_qp_bool("retirados", True))
        st.caption("Solo lectura: las ingestas siguen en la GUI Tkinter y en la CLI.")

    controles = ControlesIndicador(
        pais=pais,
        desde=desde,
        hasta=hasta,
        comunidad=comunidad,
        provincia=provincia,
        familia=familia,
        especies=tuple(especies),
        solo_lobo=False,
        mapa_taxones=mapa,
        excluir_graves=excluir_graves,
        excluir_duplicados=excluir_duplicados,
        solo_amenazadas=solo_amenazadas,
        excluir_domesticas=excluir_domesticas,
        excluir_retirados=excluir_retirados,
    )
    try:
        filtro = filtro_kpi(controles)
    except ValueError as exc:
        st.sidebar.error(str(exc))
        filtro = FiltroKpi()

    _escribir_query(
        {
            "pais": pais,
            "desde": desde,
            "hasta": hasta,
            "comunidad": "" if comunidad == "Todas las comunidades" else comunidad,
            "provincia": "" if provincia == "Todas las provincias" else provincia,
            "familia": familia,
            "especies": "|".join(especies),
            "graves": "1" if excluir_graves else "0",
            "duplicados": "1" if excluir_duplicados else "0",
            "amenazadas": "1" if solo_amenazadas else "0",
            "domesticas": "1" if excluir_domesticas else "0",
            "retirados": "1" if excluir_retirados else "0",
        }
    )
    st.session_state["filtro_web"] = filtro
    st.session_state["controles_web"] = controles
    return filtro


def filtro_actual() -> FiltroKpi:
    if "filtro_web" in st.session_state:
        return st.session_state["filtro_web"]
    return barra_lateral()


def kwargs_ocurrencias(filtro: FiltroKpi) -> dict[str, Any]:
    """Argumentos comunes de buscar/contar a partir del FiltroKpi."""
    return {
        "paises": filtro.paises,
        "solo_lobo_silvestre": filtro.solo_lobo_silvestre,
        "anio_min": filtro.anio_min,
        "anio_max": filtro.anio_max,
        "fecha_desde": filtro.fecha_desde,
        "fecha_hasta": filtro.fecha_hasta,
        "comunidad": filtro.comunidad,
        "provincia": filtro.provincia,
        "taxon_key": filtro.taxon_key,
        "taxon_keys": filtro.taxon_keys,
        "familia": filtro.familia,
        "clase": filtro.clase,
        "excluir_graves": filtro.excluir_graves,
        "excluir_duplicados": filtro.excluir_duplicados,
        "solo_amenazadas": filtro.solo_amenazadas,
        "excluir_domesticas": filtro.excluir_domesticas,
        "excluir_retirados": filtro.excluir_retirados,
    }


def clave_cache(filtro: FiltroKpi) -> tuple:
    """Tupla estable para st.cache_data."""
    d = asdict(filtro)
    for k, v in list(d.items()):
        if isinstance(v, (list, tuple)):
            d[k] = tuple(v) if v is not None else None
        elif hasattr(v, "isoformat"):
            d[k] = v.isoformat()
    return tuple(sorted(d.items()))

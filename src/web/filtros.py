"""Barra lateral con los filtros de Indicadores y st.query_params para compartir la vista."""

from __future__ import annotations

from dataclasses import asdict, replace
from typing import Any

import streamlit as st

from gui.comun import ControlesIndicador, filtro_kpi, nombres_de_familia, opciones_familias
from kpis.filtros import FiltroKpi
from web.datos import catalogo_web, provincias_web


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


def _nombre_cientifico(etiqueta: str) -> str:
    """«Lynx pardinus — Lince ibérico» o «… (lince)» → «Lynx pardinus»."""
    texto = etiqueta.strip()
    for sep in (" — ", " – ", " - ", " ("):
        if sep in texto:
            return texto.split(sep, 1)[0].strip()
    return texto


def _coincide_especie(pedido: str, etiqueta: str) -> bool:
    pedido = pedido.strip()
    if not pedido:
        return False
    if etiqueta == pedido:
        return True
    cientifico = _nombre_cientifico(etiqueta)
    if cientifico.lower() == pedido.lower():
        return True
    bajo = etiqueta.lower()
    prefijo = pedido.lower()
    return bajo.startswith(prefijo + " —") or bajo.startswith(prefijo + " –") or bajo.startswith(
        prefijo + " -"
    ) or bajo.startswith(prefijo + " (")


def _etiquetas_desde_qp(
    taxones_kpi: list[tuple[int, str, str | None]],
    pedido_especie: str,
    pedido_especies: str,
) -> list[str]:
    """Resuelve especie= / especies= a etiquetas del catálogo."""
    pedidos: list[str] = []
    if pedido_especie.strip():
        pedidos.append(pedido_especie.strip())
    pedidos.extend(p for p in pedido_especies.split("|") if p.strip())
    if not pedidos:
        return []
    etiquetas = [et for _k, et, _f in taxones_kpi]
    elegidas: list[str] = []
    for pedido in pedidos:
        for et in etiquetas:
            if _coincide_especie(pedido, et) and et not in elegidas:
                elegidas.append(et)
                break
    return elegidas


def _familia_de_etiquetas(
    taxones_kpi: list[tuple[int, str, str | None]], etiquetas: list[str]
) -> str | None:
    familias = {fam for _k, et, fam in taxones_kpi if et in etiquetas and fam}
    if len(familias) == 1:
        return next(iter(familias))
    return None


def barra_lateral() -> FiltroKpi:
    """Dibuja los filtros y devuelve un FiltroKpi. Persiste la vista en la URL."""
    cat = catalogo_web()
    mapa = cat["mapa_taxones"]
    taxones_kpi = cat["taxones_kpi"]
    paises_bd = cat["paises"]
    comunidades = cat["comunidades"]

    opciones_pais = ["Todos", "ES + PT", *sorted(paises_bd)]
    familias = opciones_familias(taxones_kpi)

    qp_especie = _qp_get("especie")
    qp_grupo = _qp_get("grupo")
    qp_especies = _qp_get("especies")
    pre_etiquetas = _etiquetas_desde_qp(taxones_kpi, qp_especie, qp_especies)
    familia_qp = _qp_get("familia", "Todas las familias")
    if pre_etiquetas and familia_qp in ("", "Todas las familias"):
        fam_auto = _familia_de_etiquetas(taxones_kpi, pre_etiquetas)
        if fam_auto and fam_auto in familias:
            familia_qp = fam_auto
    if qp_grupo and qp_grupo in familias and familia_qp in ("", "Todas las familias"):
        familia_qp = qp_grupo

    ayuda_fecha = "Año (2015) o fecha (2015-03-01). Vacío no pone límite."
    with st.sidebar:
        # Párrafo, no encabezado: el título de la página (h1) debe ir primero.
        st.markdown("**Filtros**")
        pais = st.selectbox(
            "País",
            opciones_pais,
            index=max(0, opciones_pais.index(_qp_get("pais", "ES + PT")))
            if _qp_get("pais", "ES + PT") in opciones_pais
            else 1,
        )
        desde = st.text_input(
            "Desde",
            value=_qp_get("desde", ""),
            placeholder="2015 o 2015-03-01",
            help=ayuda_fecha,
        )
        hasta = st.text_input(
            "Hasta",
            value=_qp_get("hasta", ""),
            placeholder="2015 o 2015-03-01",
            help=ayuda_fecha,
        )
        comunidad = st.selectbox(
            "Comunidad",
            ["Todas las comunidades", *comunidades],
            index=0
            if _qp_get("comunidad") not in comunidades
            else comunidades.index(_qp_get("comunidad")) + 1,
        )
        # Sin comunidad elegida no listamos las 500+ provincias (DISTINCT ~5 s en MySQL).
        if comunidad == "Todas las comunidades":
            provincias: list[str] = []
        else:
            provincias = provincias_web(comunidad)
        qp_prov = _qp_get("provincia")
        sin_comunidad = comunidad == "Todas las comunidades"
        provincia = st.selectbox(
            "Provincia",
            ["Todas las provincias", *provincias],
            index=0 if qp_prov not in provincias else provincias.index(qp_prov) + 1,
            disabled=sin_comunidad,
            help="Elige antes una comunidad." if sin_comunidad else None,
        )
        if sin_comunidad:
            st.caption("Elige una comunidad para ver sus provincias.")
        familia = st.selectbox(
            "Familia",
            familias,
            index=familias.index(familia_qp) if familia_qp in familias else 0,
        )
        nombres_esp = nombres_de_familia(taxones_kpi, familia)
        # Si la especie de la URL está en otra familia, ampliar opciones para mostrarla.
        for et in pre_etiquetas:
            if et not in nombres_esp:
                nombres_esp = [*nombres_esp, et]
        pre = [n for n in pre_etiquetas if n in nombres_esp]
        especies = st.multiselect("Especies", nombres_esp, default=pre)
        excluir_graves = st.checkbox(
            "Excluir problemas graves",
            value=_qp_bool("graves"),
            help="Coordenada inválida, país que no cuadra o fecha inválida.",
        )
        excluir_duplicados = st.checkbox(
            "Excluir duplicados probables",
            value=_qp_bool("duplicados"),
            help="Mismo taxón, mismo día y mismo lugar, publicados en datasets distintos.",
        )
        solo_amenazadas = st.checkbox(
            "Solo amenazadas (CR, EN, VU)",
            value=_qp_bool("amenazadas"),
            help="Categoría global de la UICN, no la del Catálogo Español.",
        )
        excluir_domesticas = st.checkbox(
            "Excluir especies domésticas",
            value=_qp_bool("domesticas"),
            help="Persona, ganado y mascotas. El jabalí se queda.",
        )
        excluir_retirados = st.checkbox(
            "Excluir retirados",
            value=_qp_bool("retirados", True),
            help="Viene marcada: oculta registros que GBIF ya ha retirado.",
        )
        uso_comercial = st.checkbox(
            "Solo uso comercial (CC0 y CC BY)",
            value=_qp_bool("comercial"),
            help=(
                "Deja fuera CC BY-NC, otras licencias y las desconocidas. "
                "Lo que no se puede comprobar no se trata como uso comercial."
            ),
        )
        st.caption("Solo lectura. Las descargas se hacen en la ventana de escritorio o con la consola.")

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
        uso="comercial" if uso_comercial else "todo",
    )
    try:
        filtro = filtro_kpi(controles)
    except ValueError as exc:
        st.sidebar.error(str(exc))
        filtro = FiltroKpi()

    # grupo= en URL (clase o familia) si no hay especies seleccionadas.
    if qp_grupo and not especies and filtro.taxon_keys is None and filtro.taxon_key is None:
        if qp_grupo in familias:
            filtro = replace(filtro, familia=qp_grupo, clase=None)
        else:
            filtro = replace(filtro, familia=None, clase=qp_grupo)

    especie_url = ""
    if len(especies) == 1:
        especie_url = _nombre_cientifico(especies[0])
    elif qp_especie and not especies:
        especie_url = qp_especie
    grupo_url = ""
    if not especies:
        if filtro.clase:
            grupo_url = filtro.clase
        elif filtro.familia:
            grupo_url = filtro.familia
        elif qp_grupo:
            grupo_url = qp_grupo

    _escribir_query(
        {
            "pais": pais,
            "desde": desde,
            "hasta": hasta,
            "comunidad": "" if comunidad == "Todas las comunidades" else comunidad,
            "provincia": "" if provincia == "Todas las provincias" else provincia,
            "familia": familia,
            "especie": especie_url,
            "grupo": grupo_url,
            "especies": "|".join(_nombre_cientifico(e) for e in especies),
            "graves": "1" if excluir_graves else "0",
            "duplicados": "1" if excluir_duplicados else "0",
            "amenazadas": "1" if solo_amenazadas else "0",
            "domesticas": "1" if excluir_domesticas else "0",
            "retirados": "1" if excluir_retirados else "0",
            "comercial": "1" if uso_comercial else "0",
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
        "uso": filtro.uso,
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

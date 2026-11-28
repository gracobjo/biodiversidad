"""Una función de cada módulo de indicadores, sobre la muestra y sin red."""

from __future__ import annotations

from collections import Counter

from kpis.calidad import fotos_y_habitat
from kpis.cobertura import cobertura_campos
from kpis.evidencia import por_evidencia
from kpis.publicadores import por_dataset
from kpis.taxonomia import lobo_y_perro
from kpis.territorio import por_comunidad
from kpis.vista import TEMAS, filas_indicador
from kpis.volumen import por_pais


def _nivel(registro: dict, nivel: str) -> str | None:
    nodo = (registro.get("gadm") or {}).get(nivel) or {}
    nombre = nodo.get("name") if isinstance(nodo, dict) else None
    return nombre or None


def test_volumen_territorio_y_evidencia(repo):
    sesion = repo.session
    paises = por_pais(sesion)
    assert sum(fila.total for fila in paises) == repo.contar_ocurrencias(paises=None, solo_lobo_silvestre=False)
    assert por_comunidad(sesion)
    assert por_evidencia(sesion)


def test_taxonomia_separa_lobo_y_perro(repo, muestra):
    resultado = lobo_y_perro(repo.session)
    lobos = sum(
        1
        for r in muestra["ocurrencias"]
        if r.get("specificEpithet") == "lupus" and (r.get("infraspecificEpithet") or "") != "familiaris"
    )
    perros = sum(
        1
        for r in muestra["ocurrencias"]
        if r.get("specificEpithet") == "familiaris" or r.get("infraspecificEpithet") == "familiaris"
    )
    assert resultado.lobo_silvestre == lobos
    assert resultado.perro_domestico == perros
    assert resultado.total == len(muestra["ocurrencias"])


def test_cobertura_calidad_y_publicadores(repo, muestra):
    sesion = repo.session
    campos = {fila.campo: fila.con_valor for fila in cobertura_campos(sesion)}
    assert campos["Fotografía"] == sum(1 for r in muestra["ocurrencias"] if r.get("media"))
    assert campos["Hábitat"] == sum(1 for r in muestra["ocurrencias"] if r.get("habitat"))
    presencia = fotos_y_habitat(sesion)
    assert presencia.con_fotografia == campos["Fotografía"]
    assert presencia.con_habitat == campos["Hábitat"]
    datasets = por_dataset(sesion)
    assert datasets
    assert sum(fila.registros for fila in datasets) <= presencia.total


def test_volumen_cuadra_con_la_muestra(repo, muestra):
    esperado = Counter((r.get("countryCode") or "Sin país") for r in muestra["ocurrencias"])
    obtenido = {fila.clave: fila.total for fila in por_pais(repo.session)}
    assert obtenido == dict(esperado)
    assert sum(obtenido.values()) == len(muestra["ocurrencias"])


def test_territorio_cuadra_con_la_muestra(repo, muestra):
    esperado = Counter((_nivel(r, "level1") or "Sin comunidad") for r in muestra["ocurrencias"])
    obtenido = {fila.clave: fila.total for fila in por_comunidad(repo.session)}
    assert obtenido == dict(esperado)


def test_evidencia_cuadra_con_la_muestra(repo, muestra):
    esperado = Counter((r.get("basisOfRecord") or "Sin evidencia") for r in muestra["ocurrencias"])
    obtenido = {fila.clave: fila.total for fila in por_evidencia(repo.session)}
    assert obtenido == dict(esperado)


def test_publicadores_cuadran_con_la_muestra(repo, muestra):
    titulos = {d["key"]: d["title"] for d in muestra["datasets"]}
    esperado = Counter(
        titulos[r["datasetKey"]] for r in muestra["ocurrencias"] if r.get("datasetKey") in titulos
    )
    obtenido = {fila.titulo: fila.registros for fila in por_dataset(repo.session)}
    assert obtenido == dict(esperado)


def test_filas_indicador_de_cada_tema(repo, muestra):
    total = len(muestra["ocurrencias"])
    for clave, _titulo in TEMAS:
        nodos, estado = filas_indicador(clave, repo.session)
        assert nodos
        assert f"{total:,}" in estado

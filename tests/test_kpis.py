"""Una función de cada módulo de indicadores, sobre la muestra y sin red."""

from __future__ import annotations

from kpis.calidad import fotos_y_habitat
from kpis.cobertura import cobertura_campos
from kpis.evidencia import por_evidencia
from kpis.publicadores import por_dataset
from kpis.taxonomia import lobo_y_perro
from kpis.territorio import por_comunidad
from kpis.volumen import por_pais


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

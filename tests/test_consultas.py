"""buscar_ocurrencias, contar_ocurrencias y los listados, con cada filtro."""

from __future__ import annotations

from datetime import date

def _dia(registro: dict) -> date | None:
    if registro.get("year") and registro.get("month") and registro.get("day"):
        return date(int(registro["year"]), int(registro["month"]), int(registro["day"]))
    return None


def test_buscar_por_cada_filtro(repo, muestra):
    crudos = muestra["ocurrencias"]
    todos = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False)
    assert len(todos) == len(crudos)

    de_espana = [r for r in crudos if r.get("countryCode") == "ES"]
    assert len(repo.buscar_ocurrencias(paises=("ES",), solo_lobo_silvestre=False)) == len(de_espana)

    lobos = [
        r
        for r in crudos
        if r.get("specificEpithet") == "lupus" and (r.get("infraspecificEpithet") or "") != "familiaris"
    ]
    assert len(repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=True)) == len(lobos)

    anios = sorted({int(r["year"]) for r in crudos if r.get("year")})
    minimo = anios[0]
    assert all(
        fila.year is not None and fila.year >= minimo
        for fila in repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, anio_min=minimo)
    )
    maximo = anios[-1]
    assert all(
        fila.year is not None and fila.year <= maximo
        for fila in repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, anio_max=maximo)
    )

    con_gadm = next(r for r in crudos if (r.get("gadm") or {}).get("level1"))
    comunidad = con_gadm["gadm"]["level1"]["name"]
    en_comunidad = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, comunidad=comunidad)
    assert en_comunidad
    assert {fila.comunidad_gadm for fila in en_comunidad} == {comunidad}

    del_taxon = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, taxon_key=5219173)
    assert del_taxon
    assert {fila.taxon_key for fila in del_taxon} == {5219173}

    con_dia = next(r for r in crudos if _dia(r))
    dia = _dia(con_dia)
    assert dia is not None
    del_dia = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, fecha_desde=dia, fecha_hasta=dia)
    assert del_dia
    assert all(fila.year == dia.year and fila.month == dia.month and fila.day == dia.day for fila in del_dia)

    recorte = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, limite=3)
    assert len(recorte) == 3


def test_contar_coincide_con_la_busqueda(repo):
    assert repo.contar_ocurrencias(paises=None, solo_lobo_silvestre=False) == len(
        repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False)
    )
    assert repo.contar_ocurrencias(paises=("ES",), solo_lobo_silvestre=True) == len(
        repo.buscar_ocurrencias(paises=("ES",), solo_lobo_silvestre=True)
    )


def test_listados(repo):
    taxones = repo.listar_taxones()
    assert taxones == [(5219173, "Canis lupus")]
    con_familia = repo.listar_taxones_con_familia()
    assert con_familia[0][0] == 5219173
    assert con_familia[0][1] == "Canis lupus"

    paises = repo.listar_paises()
    assert paises
    assert all(len(codigo) == 2 for codigo in paises)

    comunidades = repo.listar_comunidades(paises=None)
    assert comunidades
    assert repo.listar_provincias()
    assert repo.listar_provincias(comunidad=comunidades[0])

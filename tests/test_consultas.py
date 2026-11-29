"""buscar_ocurrencias, contar_ocurrencias y los listados, con cada filtro."""

from __future__ import annotations

from collections import Counter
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
    assert all(fila.species_key == 5219173 or fila.taxon_key == 5219173 for fila in del_taxon)
    assert len(del_taxon) == sum(
        1 for r in crudos if r.get("taxonKey") == 5219173 or r.get("speciesKey") == 5219173
    )

    con_dia = next(r for r in crudos if _dia(r))
    dia = _dia(con_dia)
    assert dia is not None
    del_dia = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, fecha_desde=dia, fecha_hasta=dia)
    assert del_dia
    assert all(fila.year == dia.year and fila.month == dia.month and fila.day == dia.day for fila in del_dia)

    recorte = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, limite=3)
    assert len(recorte) == 3


def test_buscar_con_offset(repo):
    todos = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, limite=10)
    assert len(todos) >= 2
    pagina = repo.buscar_ocurrencias(paises=None, solo_lobo_silvestre=False, limite=2, offset=1)
    assert len(pagina) == 2
    assert pagina[0].occurrence_key == todos[1].occurrence_key
    assert pagina[1].occurrence_key == todos[2].occurrence_key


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
    assert isinstance(repo.listar_localidades(comunidad=comunidades[0]), list)


def _coincide(repo, **filtro) -> list:
    limite = filtro.pop("limite", None)
    total = repo.contar_ocurrencias(**filtro)
    filas = list(repo.buscar_ocurrencias(**filtro, limite=limite))
    if limite is None:
        assert len(filas) == total
    else:
        assert len(filas) == min(limite, total)
        assert total >= len(filas)
    return filas


def _nivel(registro: dict, nivel: str) -> str | None:
    nodo = (registro.get("gadm") or {}).get(nivel) or {}
    nombre = nodo.get("name") if isinstance(nodo, dict) else None
    return nombre or None


def test_filtro_especie(repo, muestra):
    esperadas = sum(
        1 for r in muestra["ocurrencias"] if r.get("taxonKey") == 5219173 or r.get("speciesKey") == 5219173
    )
    filas = _coincide(repo, paises=None, solo_lobo_silvestre=False, taxon_key=5219173)
    assert len(filas) == esperadas
    assert all(fila.species_key == 5219173 or fila.taxon_key == 5219173 for fila in filas)


def test_filtro_un_pais(repo, muestra):
    esperadas = sum(1 for r in muestra["ocurrencias"] if r.get("countryCode") == "ES")
    filas = _coincide(repo, paises=("ES",), solo_lobo_silvestre=False)
    assert len(filas) == esperadas


def test_filtro_varios_paises(repo, muestra):
    codigos = {"ES", "PT"}
    esperadas = sum(1 for r in muestra["ocurrencias"] if r.get("countryCode") in codigos)
    filas = _coincide(repo, paises=("ES", "PT"), solo_lobo_silvestre=False)
    assert len(filas) == esperadas


def test_filtro_un_anio(repo, muestra):
    anio = next(int(r["year"]) for r in muestra["ocurrencias"] if r.get("year"))
    esperadas = sum(1 for r in muestra["ocurrencias"] if r.get("year") == anio)
    filas = _coincide(repo, paises=None, solo_lobo_silvestre=False, anio_min=anio, anio_max=anio)
    assert len(filas) == esperadas


def test_filtro_intervalo_de_anios(repo, muestra):
    anios = sorted(int(r["year"]) for r in muestra["ocurrencias"] if r.get("year"))
    inicio, fin = anios[0], anios[-1]
    esperadas = sum(1 for r in muestra["ocurrencias"] if r.get("year") and inicio <= int(r["year"]) <= fin)
    filas = _coincide(repo, paises=None, solo_lobo_silvestre=False, anio_min=inicio, anio_max=fin)
    assert len(filas) == esperadas


def test_filtro_intervalo_de_fechas(repo, muestra):
    dias = [dia for r in muestra["ocurrencias"] if (dia := _dia(r))]
    inicio, fin = min(dias), max(dias)
    filas = _coincide(repo, paises=None, solo_lobo_silvestre=False, fecha_desde=inicio, fecha_hasta=fin)
    assert filas
    assert all(
        fila.year and date(fila.year, fila.month or 1, fila.day or 1) >= date(inicio.year, 1, 1)
        for fila in filas
    )


def test_filtro_comunidad(repo, muestra):
    nombre = next(_nivel(r, "level1") for r in muestra["ocurrencias"] if _nivel(r, "level1"))
    esperadas = sum(1 for r in muestra["ocurrencias"] if _nivel(r, "level1") == nombre)
    filas = _coincide(repo, paises=None, solo_lobo_silvestre=False, comunidad=nombre)
    assert len(filas) == esperadas


def test_filtro_provincia(repo, muestra):
    nombre = next(_nivel(r, "level2") for r in muestra["ocurrencias"] if _nivel(r, "level2"))
    esperadas = sum(1 for r in muestra["ocurrencias"] if _nivel(r, "level2") == nombre)
    filas = _coincide(repo, paises=None, solo_lobo_silvestre=False, provincia=nombre)
    assert len(filas) == esperadas
    assert {fila.provincia_gadm for fila in filas} == {nombre}


def test_filtro_lobo_frente_a_perro(repo, muestra):
    lobos = sum(
        1
        for r in muestra["ocurrencias"]
        if r.get("specificEpithet") == "lupus" and (r.get("infraspecificEpithet") or "") != "familiaris"
    )
    todos = _coincide(repo, paises=None, solo_lobo_silvestre=False)
    solo_lobo = _coincide(repo, paises=None, solo_lobo_silvestre=True)
    assert len(solo_lobo) == lobos
    assert len(solo_lobo) < len(todos)


def test_filtro_limite(repo):
    filas = _coincide(repo, paises=None, solo_lobo_silvestre=False, limite=2)
    assert len(filas) == 2


def test_filtro_combinado(repo, muestra):
    comunidad = next(_nivel(r, "level1") for r in muestra["ocurrencias"] if _nivel(r, "level1") and r.get("countryCode") == "ES" and r.get("year"))
    anio = next(
        int(r["year"])
        for r in muestra["ocurrencias"]
        if _nivel(r, "level1") == comunidad and r.get("countryCode") == "ES" and r.get("year")
    )
    filas = _coincide(
        repo,
        paises=("ES",),
        solo_lobo_silvestre=False,
        anio_min=anio,
        anio_max=anio,
        comunidad=comunidad,
    )
    assert filas
    assert all(fila.country_code == "ES" and fila.year == anio and fila.comunidad_gadm == comunidad for fila in filas)


def test_resumenes_y_publicadores(repo, muestra):
    resumen = repo.resumen_conteo_tablas()
    fichas = {muestra["taxon"]["usageKey"]}
    for registro in muestra["ocurrencias"]:
        if registro.get("taxonKey"):
            fichas.add(registro["taxonKey"])
        if registro.get("speciesKey"):
            fichas.add(registro["speciesKey"])
    assert resumen == {
        "taxones": len(fichas),
        "organizaciones": len(muestra["organizaciones"]),
        "datasets": len(muestra["datasets"]),
        "ocurrencias": len(muestra["ocurrencias"]),
    }
    claves_dataset = {d["key"] for d in muestra["datasets"]}
    por_region: Counter[tuple[str, str]] = Counter()
    for registro in muestra["ocurrencias"]:
        if registro.get("countryCode") != "ES":
            continue
        region = _nivel(registro, "level1") or registro.get("stateProvince") or "Sin asignar"
        evidencia = registro.get("basisOfRecord") or "N/D"
        por_region[(region, evidencia)] += 1
    territorial = {(region, evidencia, total) for region, evidencia, total, _desde, _hasta in repo.resumen_territorial("ES")}
    assert {(region, evidencia, total) for (region, evidencia), total in por_region.items()} == territorial

    por_comunidad: Counter[tuple[str, str]] = Counter()
    for registro in muestra["ocurrencias"]:
        if registro.get("countryCode") != "ES":
            continue
        por_comunidad[(_nivel(registro, "level1") or "Sin especificar", registro.get("basisOfRecord") or "N/D")] += 1
    assert {(r, e, t) for r, e, t in repo.conteo_por_comunidad("ES")} == {(r, e, t) for (r, e), t in por_comunidad.items()}

    por_dataset: Counter[str] = Counter()
    for registro in muestra["ocurrencias"]:
        if registro.get("datasetKey") in claves_dataset:
            por_dataset[registro["datasetKey"]] += 1
    titulos = {d["key"]: d["title"] for d in muestra["datasets"]}
    obtenidos = {titulo: total for titulo, _org, _pais, _licencia, total in repo.top_datasets_publicadores()}
    assert obtenidos == {titulos[clave]: total for clave, total in por_dataset.items()}

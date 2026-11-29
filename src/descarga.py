"""Descarga de ocurrencias con un tope configurable y el techo de GBIF.

La búsqueda de GBIF no admite offset + limit por encima de 100.000.
Cada página pide como mucho 300, que es el tamaño máximo de una respuesta.
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

import requests

from gbif_cliente import GBIF_API, ClienteGbif

PAGINA_GBIF = 300
TOPE_DURO = 100_000
DESCARGA_MAX_DEFECTO = 20_000
RANGOS_GRUPO = frozenset({"CLASS", "ORDER", "FAMILY"})
_GID = re.compile(r"^[A-Z]+(?:\.[0-9]+)+_[0-9]+$")


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def descarga_max() -> int:
    """DESCARGA_MAX del entorno, o 20.000. Nunca pasa del tope duro."""
    texto = os.getenv("DESCARGA_MAX", "").strip()
    if not texto:
        return DESCARGA_MAX_DEFECTO
    if not texto.isdigit() or int(texto) < 1:
        return DESCARGA_MAX_DEFECTO
    return min(int(texto), TOPE_DURO)


def leer_maximo_registros(texto: str) -> int:
    """El campo de la ventana. Vacío usa DESCARGA_MAX. Por encima de 100.000, no."""
    texto = texto.strip()
    if not texto:
        return descarga_max()
    if not texto.isdigit() or int(texto) < 1:
        raise ValueError("El máximo de registros tiene que ser un número entero mayor que cero.")
    valor = int(texto)
    if valor > TOPE_DURO:
        raise ValueError(
            f"La búsqueda de GBIF no admite offset + limit por encima de {TOPE_DURO:,}. "
            "Parte la consulta por años; la descarga completa llega en la Fase 8."
        )
    return valor


def planificar(total_gbif: int, maximo: int) -> tuple[int, str | None]:
    """Cuántos registros traer. Si GBIF pasa de 100.000, no se empieza."""
    if total_gbif > TOPE_DURO:
        return 0, (
            f"GBIF anuncia {total_gbif:,} registros y la búsqueda no admite pasar de {TOPE_DURO:,} "
            "(offset + limit). Parte la consulta por años; la descarga completa llega en la Fase 8."
        )
    return min(total_gbif, maximo), None


def tamano_pagina(offset: int, restantes: int) -> int:
    """La página cabe en los 300 de GBIF y en lo que falta hasta el tope duro."""
    if restantes <= 0 or offset >= TOPE_DURO:
        return 0
    return min(PAGINA_GBIF, restantes, TOPE_DURO - offset)


def aviso_de_cuota(total_gbif: int, a_traer: int) -> str:
    return f"GBIF anuncia {total_gbif:,}. Se van a traer {a_traer:,}."


@dataclass(frozen=True)
class ResumenDescarga:
    taxon_key: int
    nombre: str
    rango: str
    total_gbif: int
    descargados: int
    guardados: int
    fichas_nuevas: int
    especies: int
    enriquecidos: int
    llamadas_enriquecimiento: int
    segundos: float
    estado: str
    aviso: str | None = None


def _parametros(
    taxon_key: int,
    pais: str,
    anios: dict[str, str],
    gadm_gid: str | None,
    tiene_coordenadas: bool,
    limite: int,
    offset: int,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "taxonKey": taxon_key,
        "country": pais,
        "limit": limite,
        "offset": offset,
    }
    if tiene_coordenadas:
        params["hasCoordinate"] = "true"
    if gadm_gid:
        params["gadmGid"] = gadm_gid
    params.update(anios)
    return params


def contar_en_gbif(
    sesion: requests.Session,
    taxon_key: int,
    paises: list[str],
    anios: dict[str, str],
    gadm_gid: str | None,
    tiene_coordenadas: bool = True,
) -> int:
    """Suma el count de la primera página de cada país, con los mismos filtros."""
    total = 0
    for pais in paises:
        respuesta = sesion.get(
            f"{GBIF_API}/occurrence/search",
            params=_parametros(taxon_key, pais, anios, gadm_gid, tiene_coordenadas, 1, 0),
            timeout=40,
        )
        respuesta.raise_for_status()
        total += int(respuesta.json().get("count") or 0)
    return total


def paginar_ocurrencias(
    sesion: requests.Session,
    taxon_key: int,
    paises: list[str],
    anios: dict[str, str],
    a_traer: int,
    gadm_gid: str | None = None,
    tiene_coordenadas: bool = True,
    on_pagina: Callable[[str, int, int], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> list[dict[str, Any]]:
    """Pide páginas de 300 hasta a_traer. El tope es de toda la consulta, no de cada país."""
    registros: list[dict[str, Any]] = []
    for pais in paises:
        offset = 0
        while len(registros) < a_traer:
            if cancelado is not None and cancelado():
                return registros
            limite = tamano_pagina(offset, a_traer - len(registros))
            if limite <= 0:
                return registros
            respuesta = sesion.get(
                f"{GBIF_API}/occurrence/search",
                params=_parametros(taxon_key, pais, anios, gadm_gid, tiene_coordenadas, limite, offset),
                timeout=40,
            )
            respuesta.raise_for_status()
            payload = respuesta.json()
            lote = payload.get("results") or []
            if not lote:
                break
            registros.extend(lote[: a_traer - len(registros)])
            offset += len(lote)
            if on_pagina is not None:
                on_pagina(pais, len(registros), a_traer)
            if payload.get("endOfRecords", False):
                break
            time.sleep(0.2)
    return registros


def resolver_gadm(
    texto: str | None,
    conocidos: list[tuple[str, str]],
    sesion: requests.Session | None = None,
) -> tuple[str | None, str | None]:
    """Devuelve (gid, nombre). Acepta un gid, «Galicia» o «Galicia (ESP.12_1)»."""
    texto = (texto or "").strip()
    if not texto:
        return None, None
    compuesto = re.fullmatch(r"(.+?) \(([A-Z0-9._]+)\)", texto)
    if compuesto:
        return compuesto.group(2), compuesto.group(1).strip()
    if _GID.fullmatch(texto):
        nombre = next((nombre for gid, nombre in conocidos if gid == texto), None)
        return texto, nombre
    for gid, nombre in conocidos:
        if nombre.casefold() == texto.casefold():
            return gid, nombre
    if sesion is not None:
        respuesta = sesion.get(
            f"{GBIF_API}/geocode/gadm/search",
            params={"q": texto, "limit": 20},
            timeout=20,
        )
        if respuesta.ok:
            datos = respuesta.json()
            filas = datos.get("results") if isinstance(datos, dict) else datos
            if isinstance(filas, list):
                for fila in filas:
                    if not isinstance(fila, dict):
                        continue
                    gid = str(fila.get("gid") or fila.get("id") or "")
                    nombre = str(fila.get("name") or fila.get("title") or texto)
                    if gid and nombre.casefold() == texto.casefold() and _GID.fullmatch(gid):
                        return gid, nombre
                for fila in filas:
                    if not isinstance(fila, dict):
                        continue
                    gid = str(fila.get("gid") or "")
                    if _GID.fullmatch(gid) and gid.startswith("ESP."):
                        return gid, str(fila.get("name") or texto)
    raise ValueError(
        f"No encuentro el código GADM de nivel 1 de «{texto}». "
        "Usa el gid, por ejemplo ESP.12_1."
    )


def listar_gadm_nivel1(session) -> list[tuple[str, str]]:
    """Códigos de GADM nivel 1 ya guardados en las ocurrencias.

    Solo lee ``raw_json`` de una fila por comunidad (antes: una consulta
    completa por nombre, o un EXTRACT sobre toda la tabla).
    """
    from sqlalchemy import func, select

    from models import Ocurrencia

    representates = (
        select(func.min(Ocurrencia.occurrence_key).label("occurrence_key"))
        .where(Ocurrencia.comunidad_gadm.is_not(None), Ocurrencia.comunidad_gadm != "")
        .group_by(Ocurrencia.comunidad_gadm)
        .subquery()
    )
    stmt = (
        select(Ocurrencia.comunidad_gadm, Ocurrencia.raw_json)
        .join(representates, Ocurrencia.occurrence_key == representates.c.occurrence_key)
        .order_by(Ocurrencia.comunidad_gadm)
    )
    pares: list[tuple[str, str]] = []
    for nombre, crudo in session.execute(stmt).all():
        if not nombre:
            continue
        if isinstance(crudo, str):
            import json

            try:
                crudo = json.loads(crudo)
            except json.JSONDecodeError:
                crudo = None
        gid = None
        if isinstance(crudo, dict):
            gid = ((crudo.get("gadm") or {}).get("level1") or {}).get("gid")
        if gid:
            pares.append((str(gid), str(nombre)))
    return pares


def _estado(descargados: int, total_gbif: int, cancelada: bool) -> str:
    if cancelada:
        return "cancelada"
    if total_gbif <= 0 or descargados <= 0:
        return "vacia"
    if descargados < total_gbif:
        return "truncada"
    return "completa"


def _claves_de_registros(registros: list[dict[str, Any]]) -> list[int]:
    vistas: list[int] = []
    ya: set[int] = set()
    for registro in registros:
        clave = registro.get("speciesKey") or registro.get("taxonKey")
        if clave is None:
            continue
        numero = int(clave)
        if numero not in ya:
            ya.add(numero)
            vistas.append(numero)
    return vistas


def _especies_distintas(registros: list[dict[str, Any]]) -> int:
    claves = set()
    for registro in registros:
        clave = registro.get("speciesKey")
        if clave is None and str(registro.get("taxonRank") or "").upper() == "SPECIES":
            clave = registro.get("taxonKey")
        if clave is not None:
            claves.add(int(clave))
    return len(claves)


def ejecutar_descarga(
    nombre: str,
    paises: list[str],
    anios: dict[str, str],
    maximo: int,
    gadm: str | None,
    *,
    sesion_bd,
    on_log: Callable[[str], None],
    on_progreso: Callable[[int, int, str], None],
    cancelado: Callable[[], bool],
) -> ResumenDescarga:
    """Resuelve el taxón, pagina la búsqueda, guarda y anota la ingesta."""
    from sqlalchemy import func, select

    from models import Taxon
    from repository import BiodiversidadRepository

    inicio_reloj = time.perf_counter()
    inicio = _ahora()
    cliente = ClienteGbif()
    on_log(f"Resolviendo «{nombre}» en GBIF...")
    on_progreso(0, 1, "Resolviendo el nombre en GBIF...")
    taxon = cliente.match_especie(nombre)
    usage_key = taxon.get("usageKey")
    if not usage_key:
        raise ValueError(f"GBIF no reconoce el nombre «{nombre}».")
    rango = str(taxon.get("rank") or "")
    cientifico = str(taxon.get("canonicalName") or taxon.get("scientificName") or nombre)
    on_log(f"Taxón: {cientifico} (clave {usage_key}, rango {rango or 'sin rango'}).")

    conocidos: list[tuple[str, str]] = []
    with sesion_bd() as session:
        conocidos = listar_gadm_nivel1(session)
    gadm_gid, gadm_nombre = resolver_gadm(gadm, conocidos, cliente.sesion)
    if gadm_gid:
        on_log(f"Comunidad: {gadm_nombre or gadm_gid} ({gadm_gid}).")

    if cancelado():
        return _resumen_cancelado(int(usage_key), cientifico, rango, inicio_reloj)

    total_gbif = contar_en_gbif(cliente.sesion, int(usage_key), paises, anios, gadm_gid)
    a_traer, bloqueo = planificar(total_gbif, maximo)
    if bloqueo:
        on_log(bloqueo)
        on_progreso(0, 1, "GBIF pasa del tope de 100.000.")
        return ResumenDescarga(
            int(usage_key), cientifico, rango, total_gbif, 0, 0, 0, 0, 0, 0,
            round(time.perf_counter() - inicio_reloj, 1), "bloqueada", bloqueo,
        )
    on_log(aviso_de_cuota(total_gbif, a_traer))
    on_progreso(0, max(a_traer, 1), aviso_de_cuota(total_gbif, a_traer))
    if a_traer <= 0:
        _anotar(
            sesion_bd, int(usage_key), paises, anios, gadm_gid, gadm_nombre, rango, cientifico,
            total_gbif, 0, inicio, "vacia",
        )
        on_log("GBIF no anuncia registros con esos filtros.")
        return ResumenDescarga(
            int(usage_key), cientifico, rango, total_gbif, 0, 0, 0, 0, 0, 0,
            round(time.perf_counter() - inicio_reloj, 1), "vacia",
        )

    def _pagina(pais: str, llevados: int, objetivo: int) -> None:
        on_log(f"{pais}: {llevados:,} de {objetivo:,}")
        on_progreso(llevados, objetivo, f"{pais}: {llevados:,} de {objetivo:,}")

    registros = paginar_ocurrencias(
        cliente.sesion, int(usage_key), paises, anios, a_traer, gadm_gid,
        on_pagina=_pagina, cancelado=cancelado,
    )
    if cancelado():
        _anotar(
            sesion_bd, int(usage_key), paises, anios, gadm_gid, gadm_nombre, rango, cientifico,
            total_gbif, 0, inicio, "cancelada",
        )
        on_log("Descarga cancelada. No se ha escrito nada.")
        return _resumen_cancelado(int(usage_key), cientifico, rango, inicio_reloj, total_gbif)

    unicos = _unicos(registros)
    estado = _estado(len(unicos), total_gbif, False)
    if not unicos:
        _anotar(
            sesion_bd, int(usage_key), paises, anios, gadm_gid, gadm_nombre, rango, cientifico,
            total_gbif, 0, inicio, estado,
        )
        on_log("GBIF no ha devuelto registros con esos filtros.")
        return ResumenDescarga(
            int(usage_key), cientifico, rango, total_gbif, 0, 0, 0, 0, 0, 0,
            round(time.perf_counter() - inicio_reloj, 1), estado,
        )

    on_log("Descargando organizaciones y datasets...")
    on_progreso(0, 1, "Guardando catálogos...")
    orgs, datasets = _catalogos(cliente.sesion, unicos, cancelado)
    if cancelado():
        _anotar(
            sesion_bd, int(usage_key), paises, anios, gadm_gid, gadm_nombre, rango, cientifico,
            total_gbif, 0, inicio, "cancelada",
        )
        return _resumen_cancelado(int(usage_key), cientifico, rango, inicio_reloj, total_gbif)

    enriquecidos = 0
    llamadas_antes = cliente.llamadas
    with sesion_bd() as session:
        repo = BiodiversidadRepository(session)
        antes = int(session.scalar(select(func.count()).select_from(Taxon)) or 0)
        repo.upsert_taxon(taxon)
        repo.upsert_organizaciones(orgs)
        repo.upsert_datasets(datasets)
        guardados = repo.upsert_ocurrencias(unicos)
        despues = int(session.scalar(select(func.count()).select_from(Taxon)) or 0)
        fichas_nuevas = max(0, despues - antes)
        for clave in _claves_de_registros(unicos):
            if cancelado():
                break
            try:
                if repo.enriquecer_taxon(clave, cliente):
                    enriquecidos += 1
            except requests.RequestException as exc:
                on_log(f"No se ha podido enriquecer {clave}: {exc}")
        repo.anotar_ingesta(
            taxon_key=int(usage_key),
            filtros=_filtros(paises, anios, gadm_gid, gadm_nombre, rango, cientifico),
            total_gbif=total_gbif,
            descargados=len(unicos),
            inicio=inicio,
            fin=_ahora(),
            estado=estado,
        )
    llamadas = cliente.llamadas - llamadas_antes
    on_log(
        f"Listo: {guardados:,} ocurrencias guardadas o actualizadas. "
        f"Fichas nuevas: {fichas_nuevas}. Especies: {_especies_distintas(unicos)}. "
        f"Enriquecidas: {enriquecidos}. Llamadas de enriquecimiento: {llamadas}."
    )
    on_progreso(1, 1, f"Listo: {guardados:,} ocurrencias.")
    return ResumenDescarga(
        int(usage_key),
        cientifico,
        rango,
        total_gbif,
        len(unicos),
        guardados,
        fichas_nuevas,
        _especies_distintas(unicos),
        enriquecidos,
        llamadas,
        round(time.perf_counter() - inicio_reloj, 1),
        estado,
    )


def _resumen_cancelado(clave: int, nombre: str, rango: str, inicio_reloj: float, total: int = 0) -> ResumenDescarga:
    return ResumenDescarga(
        clave, nombre, rango, total, 0, 0, 0, 0, 0, 0,
        round(time.perf_counter() - inicio_reloj, 1), "cancelada",
    )


def _unicos(registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    vistos: set[int] = set()
    salida: list[dict[str, Any]] = []
    for registro in registros:
        clave = registro.get("key")
        if not clave or int(clave) in vistos:
            continue
        vistos.add(int(clave))
        salida.append(registro)
    return salida


def _filtros(
    paises: list[str],
    anios: dict[str, str],
    gadm_gid: str | None,
    gadm_nombre: str | None,
    rango: str,
    nombre: str,
) -> dict[str, Any]:
    return {
        "paises": list(paises),
        "year": anios.get("year"),
        "eventDate": anios.get("eventDate"),
        "gadm_gid": gadm_gid,
        "gadm_nombre": gadm_nombre,
        "rango": rango,
        "nombre": nombre,
    }


def _anotar(
    sesion_bd,
    taxon_key: int,
    paises: list[str],
    anios: dict[str, str],
    gadm_gid: str | None,
    gadm_nombre: str | None,
    rango: str,
    nombre: str,
    total_gbif: int,
    descargados: int,
    inicio: datetime,
    estado: str,
) -> None:
    from repository import BiodiversidadRepository

    with sesion_bd() as session:
        BiodiversidadRepository(session).anotar_ingesta(
            taxon_key=taxon_key,
            filtros=_filtros(paises, anios, gadm_gid, gadm_nombre, rango, nombre),
            total_gbif=total_gbif,
            descargados=descargados,
            inicio=inicio,
            fin=_ahora(),
            estado=estado,
        )


def _catalogos(
    sesion: requests.Session,
    registros: list[dict[str, Any]],
    cancelado: Callable[[], bool],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Pide al Registry los datasets citados y las organizaciones publicadoras.

    El DWCA a menudo trae datasetKey pero no publishingOrgKey: la org se toma
    de publishingOrganizationKey del dataset.
    """
    datasets: list[dict[str, Any]] = []
    org_keys = {r["publishingOrgKey"] for r in registros if r.get("publishingOrgKey")}
    for clave in {r["datasetKey"] for r in registros if r.get("datasetKey")}:
        if cancelado():
            return [], datasets
        respuesta = sesion.get(f"{GBIF_API}/dataset/{clave}", timeout=20)
        if not respuesta.ok:
            continue
        ficha = respuesta.json()
        pub = ficha.get("publishingOrganizationKey")
        if pub:
            org_keys.add(pub)
        datasets.append(ficha)
    orgs: list[dict[str, Any]] = []
    for clave in org_keys:
        if cancelado():
            return orgs, datasets
        respuesta = sesion.get(f"{GBIF_API}/organization/{clave}", timeout=20)
        if respuesta.ok:
            orgs.append(respuesta.json())
    return orgs, datasets


def aplicar_org_desde_datasets(registros: list[dict[str, Any]], datasets: list[dict[str, Any]]) -> None:
    """Si falta publishingOrgKey, usa publishingOrganizationKey del dataset del Registry."""
    por_clave = {
        d.get("key"): d.get("publishingOrganizationKey")
        for d in datasets
        if d.get("key") and d.get("publishingOrganizationKey")
    }
    for registro in registros:
        if registro.get("publishingOrgKey"):
            continue
        org = por_clave.get(registro.get("datasetKey"))
        if org:
            registro["publishingOrgKey"] = org


def completar_publishing_org(
    repo: Any,
    registros: list[dict[str, Any]],
    *,
    sesion_http: requests.Session | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> None:
    """Rellena publishingOrgKey desde datasets.organization_key o el Registry."""
    from models import Dataset

    cancelado = cancelado or (lambda: False)
    faltan_dataset: set[str] = set()
    for registro in registros:
        if registro.get("publishingOrgKey"):
            continue
        dataset_key = registro.get("datasetKey")
        if not dataset_key:
            continue
        dataset = repo.session.get(Dataset, dataset_key)
        if dataset and dataset.organization_key:
            registro["publishingOrgKey"] = dataset.organization_key
        else:
            faltan_dataset.add(str(dataset_key))
    if not faltan_dataset or sesion_http is None:
        return
    stub = [{"datasetKey": clave} for clave in faltan_dataset]
    orgs, datasets = _catalogos(sesion_http, stub, cancelado)
    if orgs:
        repo.upsert_organizaciones(orgs)
    if datasets:
        repo.upsert_datasets(datasets)
    aplicar_org_desde_datasets(registros, datasets)
    # Segunda pasada por si el upsert dejó organization_key en la tabla
    for registro in registros:
        if registro.get("publishingOrgKey") or not registro.get("datasetKey"):
            continue
        dataset = repo.session.get(Dataset, registro["datasetKey"])
        if dataset and dataset.organization_key:
            registro["publishingOrgKey"] = dataset.organization_key


def ambito_cubre(filtros_ingesta: dict[str, Any] | None, filtro) -> bool:
    """La ingesta incluye el recorte del indicador: países, periodo y comunidad."""
    filtros_ingesta = filtros_ingesta or {}
    paises_ingesta = {str(pais).upper() for pais in (filtros_ingesta.get("paises") or [])}
    if filtro.paises:
        if not set(filtro.paises).issubset(paises_ingesta):
            return False
    elif paises_ingesta:
        return False
    year = filtros_ingesta.get("year")
    if filtro.anio_min is not None or filtro.anio_max is not None:
        if not _year_cubre(year, filtro.anio_min, filtro.anio_max):
            return False
    elif year or filtros_ingesta.get("eventDate"):
        return False
    gadm_nombre = filtros_ingesta.get("gadm_nombre")
    if filtro.comunidad:
        if gadm_nombre and gadm_nombre.casefold() != filtro.comunidad.casefold():
            return False
    elif gadm_nombre or filtros_ingesta.get("gadm_gid"):
        return False
    return True


def _year_cubre(year: str | None, minimo: int | None, maximo: int | None) -> bool:
    if not year:
        return False
    partes = [parte.strip() for parte in str(year).split(",") if parte.strip()]
    if len(partes) == 1 and partes[0].isdigit():
        inicio = fin = int(partes[0])
    elif len(partes) == 2 and all(parte.isdigit() for parte in partes):
        inicio, fin = int(partes[0]), int(partes[1])
    else:
        return False
    if minimo is not None and minimo < inicio:
        return False
    if maximo is not None and maximo > fin:
        return False
    return True


def grupo_cubre_especie(filtros_ingesta: dict[str, Any] | None, taxon_key: int, clase, orden, familia, clave_especie: int) -> bool:
    """La fila de ingesta es esa especie o un grupo que la contiene."""
    filtros_ingesta = filtros_ingesta or {}
    if int(taxon_key) == int(clave_especie):
        return True
    rango = str(filtros_ingesta.get("rango") or "").upper()
    nombre = str(filtros_ingesta.get("nombre") or "")
    if rango == "CLASS":
        return clase == nombre
    if rango == "ORDER":
        return orden == nombre
    if rango == "FAMILY":
        return familia == nombre
    return False

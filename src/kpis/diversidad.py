"""Riqueza, índices y curva de acumulación por unidad espacial.

Los índices de Shannon, Pielou y Simpson se calculan con la proporción de
registros de cada especie. Miden publicación, no individuos.

Chao1 usa otra abundancia: los días-localidad distintos de cada especie
(la fecha y las coordenadas redondeadas a 3 decimales). Así un observador
que repite el mismo sitio el mismo día no infla el estimador. La fórmula es
la de Chao con corrección de sesgo, S + f1(f1−1) / (2(f2+1)), que sigue
definida cuando f2 es 0.

La cuadrícula queda reservada para la Fase 6.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from descarga import RANGOS_GRUPO, ambito_cubre, grupo_cubre_especie
from kpis.filtros import FiltroKpi, aplicar
from kpis.taxonomia import clave_de_especie
from models import Ingesta, Ocurrencia, Taxon

NOTA_REGISTROS = "Índices sobre registros, no sobre individuos."
NOTA_LISTA = "Riqueza sobre las especies descargadas, no sobre todas las del territorio."
NOTA_UNA_ESPECIE = "El filtro deja una sola especie; los índices de diversidad no se calculan."
NOTA_CUADRICULA = "La cuadrícula llega en la Fase 6."
UMBRAL_PENDIENTE = 0.01
SEMILLA = 42
PERMUTACIONES = 50
UNIDADES = ("comunidad", "provincia", "municipio", "cuadricula")
_COLUMNAS = {
    "comunidad": Ocurrencia.comunidad_gadm,
    "provincia": Ocurrencia.provincia_gadm,
    "municipio": Ocurrencia.municipio_gadm,
}


@dataclass(frozen=True)
class Indices:
    shannon: float
    pielou: float
    simpson: float
    simpson_inverso: float


@dataclass(frozen=True)
class Curva:
    media: tuple[float, ...]
    bajo: tuple[float, ...]
    alto: tuple[float, ...]
    pendiente: float
    muestreo: str


@dataclass(frozen=True)
class DiversidadUnidad:
    unidad: str
    registros: int
    riqueza: int
    shannon: float | None
    pielou: float | None
    simpson: float | None
    simpson_inverso: float | None
    chao1: float | None
    fiable: bool
    muestreo: str
    avisos: tuple[str, ...]
    curva: Curva | None


@dataclass(frozen=True)
class ResultadoDiversidad:
    unidades: tuple[DiversidadUnidad, ...]
    registros: int
    nota_lista: str | None
    truncadas: tuple[str, ...]
    avisos: tuple[str, ...]


def indices_de_registros(conteos: list[int]) -> Indices:
    """H', J, Simpson y su inverso a partir de cuántos registros aporta cada especie."""
    totales = [int(valor) for valor in conteos if int(valor) > 0]
    if len(totales) < 2:
        raise ValueError("Hacen falta al menos dos especies con registros.")
    pesos = np.asarray(totales, dtype=float)
    proporcion = pesos / pesos.sum()
    shannon = float(-np.sum(proporcion * np.log(proporcion)))
    pielou = shannon / float(np.log(len(totales)))
    suma_cuadrados = float(np.sum(proporcion ** 2))
    return Indices(shannon, pielou, 1.0 - suma_cuadrados, 1.0 / suma_cuadrados)


def chao1(riqueza: int, f1: int, f2: int) -> float:
    """Chao1 con corrección de sesgo. Si f2 es 0, el denominador pasa a ser 2."""
    if f1 <= 1:
        return float(riqueza)
    return float(riqueza) + (f1 * (f1 - 1)) / (2 * (f2 + 1))


def curva_acumulacion(
    codigos: list[int],
    permutaciones: int = PERMUTACIONES,
    semilla: int = SEMILLA,
    umbral: float = UMBRAL_PENDIENTE,
) -> Curva:
    """Especies acumuladas frente a registros. La semilla fija deja la curva repetible."""
    serie = np.asarray(codigos, dtype=int)
    n = int(serie.size)
    if n < 2:
        return Curva(tuple(float(valor) for valor in serie), (), (), 0.0, "insuficiente")
    generador = np.random.default_rng(semilla)
    curvas = np.empty((permutaciones, n), dtype=float)
    for indice in range(permutaciones):
        orden = generador.permutation(serie)
        visto: set[int] = set()
        acumulado = 0
        for posicion, codigo in enumerate(orden):
            if int(codigo) not in visto:
                visto.add(int(codigo))
                acumulado += 1
            curvas[indice, posicion] = acumulado
    media = curvas.mean(axis=0)
    bajo = np.percentile(curvas, 2.5, axis=0)
    alto = np.percentile(curvas, 97.5, axis=0)
    corte = max(1, int(n * 0.9))
    tramo = n - corte
    pendiente = float((media[-1] - media[corte - 1]) / tramo) if tramo else 0.0
    muestreo = "muestreo suficiente" if pendiente < umbral else "insuficiente"
    return Curva(
        tuple(float(valor) for valor in media),
        tuple(float(valor) for valor in bajo),
        tuple(float(valor) for valor in alto),
        pendiente,
        muestreo,
    )


def clave_localidad(fecha: str | None, latitud, longitud, occurrence_key: int) -> tuple:
    """Día y coordenadas a 3 decimales. Sin coordenadas, el registro no se funde con otro."""
    dia = (fecha or "")[:10]
    if latitud is None or longitud is None:
        return ("sin_coordenadas", int(occurrence_key))
    return (dia, round(float(latitud), 3), round(float(longitud), 3))


def por_unidad(
    session: Session,
    filtro: FiltroKpi | None = None,
    unidad: str = "comunidad",
    umbral: float = UMBRAL_PENDIENTE,
    semilla: int = SEMILLA,
) -> ResultadoDiversidad:
    """Indicadores de una unidad espacial. «cuadricula» queda para la Fase 6."""
    filtro = filtro or FiltroKpi()
    registros = _total_filtro(session, filtro)
    if unidad == "cuadricula":
        return ResultadoDiversidad((), registros, None, (), (NOTA_CUADRICULA,))
    if unidad not in _COLUMNAS:
        raise ValueError(f"Unidad desconocida: {unidad}.")
    filas = _leer(session, filtro, unidad)
    from repository import BiodiversidadRepository

    repo = BiodiversidadRepository(session)
    truncadas = repo.especies_truncadas(filtro)
    nombres_truncadas = tuple(nombre for _clave, nombre in truncadas)
    aviso_truncado = None
    if nombres_truncadas:
        aviso_truncado = (
            "Descarga cortada, índices no fiables: " + ", ".join(nombres_truncadas) + "."
        )
    nota = None if _viene_de_grupo(session, filtro, filas) else NOTA_LISTA
    avisos: list[str] = [NOTA_REGISTROS]
    if nota:
        avisos.append(nota)
    if aviso_truncado:
        avisos.append(aviso_truncado)
    unidades = tuple(
        _unidad(nombre, grupo, fiable=not nombres_truncadas, umbral=umbral, semilla=semilla)
        for nombre, grupo in _agrupar(filas, filtro.separar_lobo_perro)
    )
    return ResultadoDiversidad(unidades, registros, nota, nombres_truncadas, tuple(avisos))


def _total_filtro(session: Session, filtro: FiltroKpi) -> int:
    consulta = aplicar(select(func.count()).select_from(Ocurrencia), session, filtro)
    return int(session.scalar(consulta) or 0)


def _leer(session: Session, filtro: FiltroKpi, unidad: str) -> list[dict]:
    especie = clave_de_especie()
    rango = func.upper(func.coalesce(Taxon.taxon_rank, ""))
    estado = func.upper(func.coalesce(Taxon.taxonomic_status, ""))
    consulta = (
        select(
            Ocurrencia.occurrence_key,
            especie,
            Ocurrencia.specific_epithet,
            Ocurrencia.infraspecific_epithet,
            Ocurrencia.event_date,
            Ocurrencia.decimal_latitude,
            Ocurrencia.decimal_longitude,
            _COLUMNAS[unidad],
            Taxon.canonical_name,
            Taxon.scientific_name,
            Taxon.class_name,
            Taxon.order_name,
            Taxon.family,
        )
        .select_from(Ocurrencia)
        .join(Taxon, Taxon.taxon_key == especie)
        .where(and_(rango == "SPECIES", estado == "ACCEPTED"))
        .order_by(Ocurrencia.occurrence_key)
    )
    salida = []
    for fila in session.execute(aplicar(consulta, session, filtro)):
        salida.append(
            {
                "occurrence_key": int(fila[0]),
                "especie": int(fila[1]) if fila[1] is not None else None,
                "epiteto": fila[2],
                "infra": fila[3],
                "fecha": fila[4],
                "latitud": fila[5],
                "longitud": fila[6],
                "unidad": fila[7] or "Sin especificar",
                "nombre": fila[8] or fila[9] or str(fila[1]),
                "clase": fila[10],
                "orden": fila[11],
                "familia": fila[12],
            }
        )
    return salida


def _agrupar(filas: list[dict], separar: bool) -> list[tuple[str, list[dict]]]:
    grupos: dict[str, list[dict]] = {}
    for fila in filas:
        if fila["especie"] is None:
            continue
        identidad, nombre = _identidad(fila, separar)
        fila = {**fila, "identidad": identidad, "nombre_indice": nombre}
        grupos.setdefault(str(fila["unidad"]), []).append(fila)
    return sorted(grupos.items(), key=lambda par: (-len(par[1]), par[0]))


def _identidad(fila: dict, separar: bool) -> tuple[int, str]:
    epiteto = (fila["epiteto"] or "").strip().lower()
    infra = (fila["infra"] or "").strip().lower()
    if separar and (epiteto == "familiaris" or infra == "familiaris"):
        return -1, "Canis familiaris"
    return int(fila["especie"]), fila["nombre"]


def _unidad(nombre: str, filas: list[dict], fiable: bool, umbral: float, semilla: int) -> DiversidadUnidad:
    conteos: dict[int, int] = {}
    localidades: dict[int, set] = {}
    orden: list[int] = []
    for fila in filas:
        codigo = int(fila["identidad"])
        conteos[codigo] = conteos.get(codigo, 0) + 1
        localidades.setdefault(codigo, set()).add(
            clave_localidad(fila["fecha"], fila["latitud"], fila["longitud"], fila["occurrence_key"])
        )
        orden.append(codigo)
    riqueza = len(conteos)
    avisos: list[str] = []
    shannon = pielou = simpson = inverso = estimado = None
    muestreo = "no calculado"
    curva = None
    if riqueza < 2:
        avisos.append(NOTA_UNA_ESPECIE)
    else:
        indices = indices_de_registros(list(conteos.values()))
        shannon, pielou, simpson, inverso = (
            indices.shannon,
            indices.pielou,
            indices.simpson,
            indices.simpson_inverso,
        )
        abundancias = [len(sitios) for sitios in localidades.values()]
        f1 = sum(1 for sitios in abundancias if sitios == 1)
        f2 = sum(1 for sitios in abundancias if sitios == 2)
        estimado = chao1(riqueza, f1, f2)
        curva = curva_acumulacion(orden, umbral=umbral, semilla=semilla)
        muestreo = curva.muestreo
    if not fiable:
        avisos.append("Índices no fiables: hay especies con la descarga cortada.")
    return DiversidadUnidad(
        nombre,
        len(filas),
        riqueza,
        shannon,
        pielou,
        simpson,
        inverso,
        estimado,
        fiable,
        muestreo,
        tuple(avisos),
        curva,
    )


def _viene_de_grupo(session: Session, filtro: FiltroKpi, filas: list[dict]) -> bool:
    """True cuando el recorte cabe en una descarga de clase, orden o familia ya completa."""
    if filtro.taxon_keys or (filtro.taxon_key is not None and not filtro.clase and not filtro.familia):
        return False
    if not filas:
        return False
    ingestas = list(session.scalars(select(Ingesta).order_by(Ingesta.id.desc())))
    especies = {}
    for fila in filas:
        if fila["especie"] is None:
            continue
        especies[int(fila["especie"])] = fila
    if not especies:
        return False
    for ingesta in ingestas:
        filtros = ingesta.filtros or {}
        rango = str(filtros.get("rango") or "").upper()
        if rango not in RANGOS_GRUPO or ingesta.descargados < ingesta.total_gbif:
            continue
        if not ambito_cubre(filtros, filtro):
            continue
        if filtro.clase and not (rango == "CLASS" and filtros.get("nombre") == filtro.clase):
            continue
        if filtro.familia and not (rango == "FAMILY" and filtros.get("nombre") == filtro.familia):
            continue
        if all(
            grupo_cubre_especie(filtros, ingesta.taxon_key, fila["clase"], fila["orden"], fila["familia"], clave)
            for clave, fila in especies.items()
        ):
            return True
    return False

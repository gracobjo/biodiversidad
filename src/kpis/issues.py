"""Problemas de calidad según los issues de GBIF."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kpis.catalogo_issues import GRAVEDAD_AVISO, GRAVEDAD_GRAVE, GRAVEDAD_INFO, codigos_de, tiene_grave, traducir
from kpis.filtros import FiltroKpi, aplicar, porcentaje
from models import Dataset, Ocurrencia


@dataclass(frozen=True)
class ConteoIssue:
    codigo: str
    texto: str
    gravedad: str
    total: int
    porcentaje: float


@dataclass(frozen=True)
class ConteoGravedad:
    gravedad: str
    total: int
    porcentaje: float


@dataclass(frozen=True)
class ProblemasDataset:
    titulo: str
    registros: int
    graves: int
    porcentaje: float


def _filas(session: Session, filtro: FiltroKpi | None):
    consulta = (
        select(Ocurrencia.issues, Ocurrencia.dataset_key, Dataset.title)
        .outerjoin(Dataset, Dataset.dataset_key == Ocurrencia.dataset_key)
    )
    return session.execute(aplicar(consulta, session, filtro)).all()


def total_registros(session: Session, filtro: FiltroKpi | None = None) -> int:
    consulta = aplicar(select(func.count()).select_from(Ocurrencia), session, filtro)
    return int(session.scalar(consulta) or 0)


def por_codigo(session: Session, filtro: FiltroKpi | None = None) -> list[ConteoIssue]:
    """Registros que traen cada código. Un registro con dos códigos cuenta en los dos."""
    filas = _filas(session, filtro)
    total = len(filas)
    cuentas: dict[str, int] = {}
    for issues, _dataset, _titulo in filas:
        for codigo in set(codigos_de(issues)):
            cuentas[codigo] = cuentas.get(codigo, 0) + 1
    ordenados = sorted(cuentas.items(), key=lambda par: (-par[1], par[0]))
    return [
        ConteoIssue(codigo, traducir(codigo).texto, traducir(codigo).gravedad, cuenta, porcentaje(cuenta, total))
        for codigo, cuenta in ordenados
    ]


def por_gravedad(session: Session, filtro: FiltroKpi | None = None) -> list[ConteoGravedad]:
    """Registros con al menos un issue de esa gravedad. Uno puede estar en varias."""
    filas = _filas(session, filtro)
    total = len(filas)
    cuentas = {GRAVEDAD_GRAVE: 0, GRAVEDAD_AVISO: 0, GRAVEDAD_INFO: 0}
    for issues, _dataset, _titulo in filas:
        gravedades = {traducir(codigo).gravedad for codigo in codigos_de(issues)}
        for gravedad in gravedades:
            cuentas[gravedad] = cuentas.get(gravedad, 0) + 1
    return [
        ConteoGravedad(gravedad, cuentas.get(gravedad, 0), porcentaje(cuentas.get(gravedad, 0), total))
        for gravedad in (GRAVEDAD_GRAVE, GRAVEDAD_AVISO, GRAVEDAD_INFO)
    ]


def por_dataset(session: Session, filtro: FiltroKpi | None = None) -> list[ProblemasDataset]:
    """Datasets con más registros que traen algún issue."""
    filas = _filas(session, filtro)
    total = len(filas)
    acumulado: dict[str, list[int]] = {}
    for issues, _dataset, titulo in filas:
        if not codigos_de(issues):
            continue
        nombre = titulo or "Sin dataset"
        registros, graves = acumulado.get(nombre, [0, 0])
        acumulado[nombre] = [registros + 1, graves + (1 if tiene_grave(issues) else 0)]
    ordenados = sorted(acumulado.items(), key=lambda par: (-par[1][0], par[0]))
    return [
        ProblemasDataset(nombre, registros, graves, porcentaje(registros, total))
        for nombre, (registros, graves) in ordenados
    ]

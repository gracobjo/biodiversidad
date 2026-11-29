"""Lobo y perro, fichas del catálogo y registros que se quedaron sin taxón."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from models import Ocurrencia, Taxon
from kpis.filtros import FiltroKpi, aplicar, porcentaje
from repository import clausula_lobo, clausula_perro


@dataclass(frozen=True)
class LoboYPerro:
    lobo_silvestre: int
    perro_domestico: int
    otros: int

    @property
    def total(self) -> int:
        return self.lobo_silvestre + self.perro_domestico + self.otros

    def porcentaje_perro(self) -> float:
        return porcentaje(self.perro_domestico, self.total)


def clave_de_especie():
    """La especie del registro: species_key y, si no viene, el taxón concreto."""
    return func.coalesce(Ocurrencia.species_key, Ocurrencia.taxon_key)


ORDEN_UICN = ("EX", "EW", "CR", "EN", "VU", "NT", "LC", "DD", "NE", "Sin categoría")


@dataclass(frozen=True)
class CategoriaUicn:
    categoria: str
    registros: int
    especies: int


def por_categoria_uicn(session: Session, filtro: FiltroKpi | None = None) -> list[CategoriaUicn]:
    """Registros y especies distintas por categoría global de la UICN.

    Un taxón aún no enriquecido sale como «Sin categoría», no como NE.
    """
    especie = clave_de_especie()
    consulta = (
        select(
            Taxon.iucn_categoria,
            func.count(Ocurrencia.occurrence_key).label("registros"),
            func.count(func.distinct(especie)).label("especies"),
        )
        .select_from(Ocurrencia)
        .outerjoin(Taxon, Taxon.taxon_key == especie)
        .group_by(Taxon.iucn_categoria)
    )
    filas = {
        fila.iucn_categoria or "Sin categoría": (int(fila.registros), int(fila.especies))
        for fila in session.execute(aplicar(consulta, session, filtro))
    }
    ordenadas = [
        CategoriaUicn(codigo, filas[codigo][0], filas[codigo][1]) for codigo in ORDEN_UICN if codigo in filas
    ]
    for codigo, (registros, especies) in filas.items():
        if codigo not in ORDEN_UICN:
            ordenadas.append(CategoriaUicn(codigo, registros, especies))
    return ordenadas


def lobo_y_perro(session: Session, filtro: FiltroKpi | None = None) -> LoboYPerro:
    """Separa lobo silvestre de perro (epíteto familiaris, específico o infraespecífico)."""
    perro = session.scalar(aplicar(select(func.count()).select_from(Ocurrencia).where(clausula_perro()), session, filtro)) or 0
    lobo = session.scalar(aplicar(select(func.count()).select_from(Ocurrencia).where(clausula_lobo()), session, filtro)) or 0
    total = session.scalar(aplicar(select(func.count()).select_from(Ocurrencia), session, filtro)) or 0
    return LoboYPerro(lobo, perro, total - lobo - perro)


@dataclass(frozen=True)
class OcurrenciasPorTaxon:
    taxon_key: int | None
    nombre: str
    rango: str | None
    total: int


def comparar_especies(session: Session, filtro: FiltroKpi | None = None) -> list[OcurrenciasPorTaxon]:
    """Conteos de las especies elegidas, o de una familia, incluidas las que quedan a cero."""
    filtro = filtro or FiltroKpi()
    if filtro.taxon_keys:
        claves = list(filtro.taxon_keys)
    elif filtro.familia:
        consulta_claves = select(Taxon.taxon_key).distinct()
        if filtro.familia == "Sin familia":
            consulta_claves = consulta_claves.where(Taxon.family.is_(None))
        else:
            consulta_claves = consulta_claves.where(Taxon.family == filtro.familia)
        consulta_claves = consulta_claves.join(Ocurrencia, clave_de_especie() == Taxon.taxon_key)
        claves = list(session.scalars(consulta_claves).all())
    else:
        return []
    if len(claves) < 2:
        return []
    agrupadas: dict[int | None, list[OcurrenciasPorTaxon]] = {}
    for fila in por_taxon(session, filtro):
        agrupadas.setdefault(fila.taxon_key, []).append(fila)
    catalogo = {
        fila.taxon_key: (fila.nombre, fila.taxon_rank)
        for fila in session.execute(
            select(
                Taxon.taxon_key,
                func.coalesce(Taxon.canonical_name, Taxon.scientific_name).label("nombre"),
                Taxon.taxon_rank,
            ).where(Taxon.taxon_key.in_(tuple(claves)))
        ).all()
    }
    filas: list[OcurrenciasPorTaxon] = []
    for clave in claves:
        encontradas = agrupadas.get(clave, [])
        if encontradas:
            filas.extend(encontradas)
            continue
        nombre, rango = catalogo.get(clave, (str(clave), None))
        filas.append(OcurrenciasPorTaxon(clave, nombre, rango, 0))
    filas.sort(key=lambda fila: (-fila.total, fila.nombre))
    return filas


def _nombre_de_ranking(nombre: str, es_perro: bool) -> str:
    """Lobo y perro van en filas distintas. El resto conserva el nombre de la ficha."""
    if es_perro:
        return "Canis lupus familiaris — perro"
    base = (nombre or "").strip()
    if base.lower() == "canis lupus" or base.lower().startswith("canis lupus "):
        return "Canis lupus — lobo"
    return base or "Sin nombre"


def por_taxon(session: Session, filtro: FiltroKpi | None = None) -> list[OcurrenciasPorTaxon]:
    """Registros por especie. Una subespecie cuenta en su species_key.

    El perro (epíteto familiaris) no se suma al lobo: sale en su propia fila.
    Con excluir_domesticas el filtro ya lo ha quitado y Canis lupus son solo lobos.
    """
    especie = clave_de_especie()
    es_perro = clausula_perro()
    consulta = (
        select(
            especie.label("taxon_key"),
            es_perro.label("es_perro"),
            func.coalesce(
                func.max(Taxon.canonical_name),
                func.max(Taxon.scientific_name),
                func.max(Ocurrencia.scientific_name),
                "Sin nombre",
            ).label("nombre"),
            func.max(Taxon.taxon_rank).label("taxon_rank"),
            func.count(Ocurrencia.occurrence_key).label("total"),
        )
        .outerjoin(Taxon, Taxon.taxon_key == especie)
        .group_by(especie, es_perro)
        .order_by(func.count(Ocurrencia.occurrence_key).desc())
    )
    consulta = aplicar(consulta, session, filtro)
    return [
        OcurrenciasPorTaxon(
            fila.taxon_key,
            _nombre_de_ranking(fila.nombre, bool(fila.es_perro)),
            fila.taxon_rank,
            int(fila.total),
        )
        for fila in session.execute(consulta).all()
    ]


def sin_taxon_en_catalogo(session: Session, filtro: FiltroKpi | None = None) -> int:
    """Ocurrencias sin species_key ni taxon_key."""
    return (
        session.scalar(
            aplicar(
                select(func.count()).select_from(Ocurrencia).where(clave_de_especie().is_(None)),
                session,
                filtro,
            )
        )
        or 0
    )


def taxones_sin_ocurrencias(session: Session) -> list[tuple[int, str]]:
    """Fichas del catálogo que no tienen ninguna ocurrencia enlazada."""
    nombre = func.coalesce(Taxon.canonical_name, Taxon.scientific_name).label("nombre")
    consulta = (
        select(Taxon.taxon_key, nombre)
        .outerjoin(
            Ocurrencia,
            or_(Ocurrencia.taxon_key == Taxon.taxon_key, Ocurrencia.species_key == Taxon.taxon_key),
        )
        .group_by(Taxon.taxon_key, nombre)
        .having(func.count(Ocurrencia.occurrence_key) == 0)
        .order_by(nombre)
    )
    return [(fila.taxon_key, fila.nombre) for fila in session.execute(consulta).all()]

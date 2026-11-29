"""Duplicados probables: mismo taxón, mismo día y coordenadas a unos 100 m, en datasets distintos."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from itertools import combinations

from sqlalchemy import select
from sqlalchemy.orm import Session

from kpis.filtros import FiltroKpi
from models import Dataset, Ocurrencia


@dataclass(frozen=True)
class MiembroDuplicado:
    occurrence_key: int
    dataset_key: str | None
    dataset: str | None
    incertidumbre: float | None
    tiene_foto: bool


@dataclass(frozen=True)
class GrupoDuplicado:
    taxon_key: int | None
    dia: str
    latitud: float
    longitud: float
    miembros: tuple[MiembroDuplicado, ...]

    def conservado(self) -> MiembroDuplicado:
        """El de menor incertidumbre; a igualdad, el que tenga foto."""

        def orden(miembro: MiembroDuplicado) -> tuple:
            incertidumbre = miembro.incertidumbre if miembro.incertidumbre is not None else float("inf")
            return (incertidumbre, 0 if miembro.tiene_foto else 1, miembro.occurrence_key)

        return min(self.miembros, key=orden)


@dataclass(frozen=True)
class ParDatasets:
    dataset_a: str
    dataset_b: str
    grupos: int
    registros: int


def dia_de(event_date: str | None, year: int | None, month: int | None, day: int | None) -> str | None:
    """Deja la fecha en AAAA-MM-DD. Sin día completo no hay duplicado."""
    if event_date:
        texto = str(event_date).strip()
        if len(texto) >= 10 and texto[4] == "-" and texto[7] == "-":
            try:
                date.fromisoformat(texto[:10])
            except ValueError:
                pass
            else:
                return texto[:10]
    if year and month and day:
        return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
    return None


def tiene_foto(raw: dict | None) -> bool:
    if not isinstance(raw, dict):
        return False
    media = raw.get("media") or []
    return bool(isinstance(media, list) and media and isinstance(media[0], dict) and media[0].get("identifier"))


def agrupar(miembros: list[tuple]) -> list[GrupoDuplicado]:
    """Cada tupla es (key, taxon, dia, lat, lon, dataset_key, dataset, incertidumbre, foto)."""
    cubos: dict[tuple, list[MiembroDuplicado]] = {}
    for clave, taxon, dia, lat, lon, dataset_key, dataset, incertidumbre, foto in miembros:
        if dia is None or lat is None or lon is None:
            continue
        redondeada = (round(float(lat), 3), round(float(lon), 3))
        cubos.setdefault((taxon, dia, *redondeada), []).append(
            MiembroDuplicado(int(clave), dataset_key, dataset, _float(incertidumbre), bool(foto))
        )
    grupos = []
    for (taxon, dia, lat, lon), lista in cubos.items():
        if len({miembro.dataset_key for miembro in lista}) < 2:
            continue
        grupos.append(GrupoDuplicado(taxon, dia, lat, lon, tuple(lista)))
    grupos.sort(key=lambda grupo: (grupo.dia, grupo.latitud, grupo.longitud, grupo.taxon_key or 0))
    return grupos


def claves_a_descartar(session: Session, clausulas: list) -> set[int]:
    """Claves que sobran cuando se conserva uno por grupo. No vuelve a aplicar el filtro."""
    descartadas: set[int] = set()
    for grupo in _grupos_con_clausulas(session, clausulas):
        queda = grupo.conservado().occurrence_key
        descartadas.update(miembro.occurrence_key for miembro in grupo.miembros if miembro.occurrence_key != queda)
    return descartadas


def grupos(session: Session, filtro: FiltroKpi | None = None) -> list[GrupoDuplicado]:
    from dataclasses import replace

    from kpis.filtros import condiciones

    filtro = filtro or FiltroKpi()
    return _grupos_con_clausulas(session, condiciones(session, replace(filtro, excluir_duplicados=False)))


def pares_de_datasets(session: Session, filtro: FiltroKpi | None = None) -> list[ParDatasets]:
    cuentas: dict[tuple[str, str], list[int]] = {}
    for grupo in grupos(session, filtro):
        nombres = sorted({miembro.dataset or miembro.dataset_key or "Sin dataset" for miembro in grupo.miembros})
        for izquierda, derecha in combinations(nombres, 2):
            grupos_par, registros = cuentas.get((izquierda, derecha), [0, 0])
            cuentas[(izquierda, derecha)] = [grupos_par + 1, registros + len(grupo.miembros)]
    ordenados = sorted(cuentas.items(), key=lambda par: (-par[1][0], -par[1][1], par[0]))
    return [
        ParDatasets(izquierda, derecha, grupos_par, registros)
        for (izquierda, derecha), (grupos_par, registros) in ordenados
    ]


def _grupos_con_clausulas(session: Session, clausulas: list) -> list[GrupoDuplicado]:
    consulta = select(
        Ocurrencia.occurrence_key,
        Ocurrencia.taxon_key,
        Ocurrencia.event_date,
        Ocurrencia.year,
        Ocurrencia.month,
        Ocurrencia.day,
        Ocurrencia.decimal_latitude,
        Ocurrencia.decimal_longitude,
        Ocurrencia.dataset_key,
        Dataset.title,
        Ocurrencia.coordinate_uncertainty_m,
        Ocurrencia.raw_json,
    ).outerjoin(Dataset, Dataset.dataset_key == Ocurrencia.dataset_key)
    if clausulas:
        consulta = consulta.where(*clausulas)
    filas = []
    for fila in session.execute(consulta).all():
        filas.append(
            (
                fila.occurrence_key,
                fila.taxon_key,
                dia_de(fila.event_date, fila.year, fila.month, fila.day),
                fila.decimal_latitude,
                fila.decimal_longitude,
                fila.dataset_key,
                fila.title,
                fila.coordinate_uncertainty_m,
                tiene_foto(fila.raw_json if isinstance(fila.raw_json, dict) else None),
            )
        )
    return agrupar(filas)


def _float(valor) -> float | None:
    if valor is None:
        return None
    return float(valor)

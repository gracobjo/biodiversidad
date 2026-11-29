"""Citas GBIF: DOI de descarga o CSV de conjunto derivado."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from models import Ingesta, Ocurrencia, Taxon
from kpis.filtros import FiltroKpi, aplicar


def ingestas_del_filtro(session: Session, filtro: FiltroKpi) -> list[Ingesta]:
    """Ingestas del taxón o grupo del informe, no de toda la base."""
    consulta = select(Ingesta).order_by(Ingesta.id.desc())
    if filtro.taxon_key is not None:
        consulta = consulta.where(Ingesta.taxon_key == filtro.taxon_key)
    elif filtro.taxon_keys:
        consulta = consulta.where(Ingesta.taxon_key.in_(tuple(filtro.taxon_keys)))
    elif filtro.clase:
        claves = select(Taxon.taxon_key).where(
            or_(
                Taxon.canonical_name == filtro.clase,
                Taxon.scientific_name == filtro.clase,
                Taxon.class_name == filtro.clase,
            ),
            Taxon.taxon_rank.in_(("CLASS", "Class", "class")),
        )
        # También acepta el usageKey de la clase aunque el rank no esté relleno.
        consulta = consulta.where(
            or_(
                Ingesta.taxon_key.in_(claves),
                Ingesta.taxon_key.in_(
                    select(Taxon.taxon_key).where(
                        or_(Taxon.canonical_name == filtro.clase, Taxon.scientific_name == filtro.clase)
                    )
                ),
            )
        )
    elif filtro.familia:
        claves = select(Taxon.taxon_key).where(
            or_(Taxon.canonical_name == filtro.familia, Taxon.family == filtro.familia)
        )
        consulta = consulta.where(Ingesta.taxon_key.in_(claves))
    else:
        return []
    return list(session.scalars(consulta.limit(50)))


def citas_doi(ingestas: list[Ingesta]) -> list[str]:
    salida = []
    for fila in ingestas:
        doi = (fila.doi or "").strip()
        if not doi:
            continue
        if not doi.startswith("http"):
            doi = f"https://doi.org/{doi.removeprefix('doi:').strip()}"
        fecha = (fila.fin or fila.inicio or date.today())
        if hasattr(fecha, "date"):
            fecha = fecha.date()
        salida.append(f"GBIF.org ({fecha.isoformat()}) GBIF Occurrence Download {doi}")
    return salida


def conteo_por_dataset(session: Session, filtro: FiltroKpi) -> list[tuple[str, int]]:
    consulta = (
        select(Ocurrencia.dataset_key, func.count())
        .select_from(Ocurrencia)
        .group_by(Ocurrencia.dataset_key)
        .order_by(func.count().desc())
    )
    filas = []
    for clave, total in session.execute(aplicar(consulta, session, filtro)):
        if clave:
            filas.append((str(clave), int(total)))
    return filas


def escribir_csv_derivado(ruta: Path, filas: list[tuple[str, int]]) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    lineas = ["datasetKey,n"]
    for clave, total in filas:
        lineas.append(f"{clave},{total}")
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return ruta


def texto_sin_doi() -> str:
    return (
        "Estos datos salieron de la API de búsqueda de GBIF y no tienen DOI de descarga. "
        "GBIF pide registrar un conjunto de datos derivado en "
        "https://www.gbif.org/derived-dataset con un CSV de datasetKey y número de registros "
        "(adjunto a este informe), un título, una descripción y la URL pública del archivo. "
        "Así se obtiene un DOI para citar."
    )

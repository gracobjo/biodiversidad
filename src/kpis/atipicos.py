"""Coordenadas atípicas: lejos de la mediana de su especie, o fuera del país si no hay GADM."""

from __future__ import annotations

import math
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from kpis.catalogo_issues import codigos_de
from kpis.filtros import FiltroKpi, aplicar
from models import Ocurrencia

MOTIVO_LEJOS = "lejos de la mediana de la especie"
MOTIVO_PAIS = "fuera del país declarado, sin GADM"


@dataclass(frozen=True)
class Punto:
    occurrence_key: int
    taxon_key: int | None
    especie: str
    latitud: float
    longitud: float
    gadm_vacio: bool
    issues: str | None


@dataclass(frozen=True)
class PuntoAtipico:
    occurrence_key: int
    taxon_key: int | None
    especie: str
    distancia_km: float | None
    umbral_km: float | None
    motivo: str


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radio = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lon / 2) ** 2
    return 2 * radio * math.asin(math.sqrt(a))


def percentil(valores: list[float], corte: float) -> float:
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    if len(ordenados) == 1:
        return ordenados[0]
    posicion = (len(ordenados) - 1) * corte
    bajo = int(posicion)
    alto = min(bajo + 1, len(ordenados) - 1)
    peso = posicion - bajo
    return ordenados[bajo] * (1 - peso) + ordenados[alto] * peso


def marcar(puntos: list[Punto]) -> list[PuntoAtipico]:
    """Un punto es atípico si se aleja de la mediana (Q3 + 3·IQR) o si GBIF lo sitúa fuera del país y no hay GADM."""
    por_especie: dict[tuple, list[Punto]] = {}
    for punto in puntos:
        por_especie.setdefault((punto.taxon_key, punto.especie), []).append(punto)
    marcados: list[PuntoAtipico] = []
    for grupo in por_especie.values():
        umbral, mediana = _umbral(grupo)
        for punto in grupo:
            motivos = []
            distancia = None
            if mediana is not None:
                distancia = haversine_km(punto.latitud, punto.longitud, mediana[0], mediana[1])
                if umbral is not None and distancia > umbral:
                    motivos.append(MOTIVO_LEJOS)
            if punto.gadm_vacio and "COUNTRY_COORDINATE_MISMATCH" in codigos_de(punto.issues):
                motivos.append(MOTIVO_PAIS)
            for motivo in motivos:
                marcados.append(
                    PuntoAtipico(
                        punto.occurrence_key,
                        punto.taxon_key,
                        punto.especie,
                        None if distancia is None else round(distancia, 1),
                        None if umbral is None else round(umbral, 1),
                        motivo,
                    )
                )
    marcados.sort(key=lambda punto: (punto.especie, punto.occurrence_key, punto.motivo))
    return marcados


def listar(session: Session, filtro: FiltroKpi | None = None) -> list[PuntoAtipico]:
    consulta = aplicar(
        select(
            Ocurrencia.occurrence_key,
            Ocurrencia.taxon_key,
            Ocurrencia.scientific_name,
            Ocurrencia.decimal_latitude,
            Ocurrencia.decimal_longitude,
            Ocurrencia.comunidad_gadm,
            Ocurrencia.provincia_gadm,
            Ocurrencia.municipio_gadm,
            Ocurrencia.issues,
        ),
        session,
        filtro,
    )
    puntos = []
    for fila in session.execute(consulta).all():
        if fila.decimal_latitude is None or fila.decimal_longitude is None:
            continue
        puntos.append(
            Punto(
                int(fila.occurrence_key),
                fila.taxon_key,
                fila.scientific_name or "Sin nombre",
                float(fila.decimal_latitude),
                float(fila.decimal_longitude),
                not (fila.comunidad_gadm or fila.provincia_gadm or fila.municipio_gadm),
                fila.issues,
            )
        )
    return marcar(puntos)


def claves_atipicas(session: Session, filtro: FiltroKpi | None = None) -> set[int]:
    return {punto.occurrence_key for punto in listar(session, filtro)}


def _umbral(grupo: list[Punto]) -> tuple[float | None, tuple[float, float] | None]:
    if len(grupo) < 4:
        return None, None
    mediana = (percentil([p.latitud for p in grupo], 0.5), percentil([p.longitud for p in grupo], 0.5))
    distancias = [haversine_km(p.latitud, p.longitud, mediana[0], mediana[1]) for p in grupo]
    q1 = percentil(distancias, 0.25)
    q3 = percentil(distancias, 0.75)
    return q3 + 3 * (q3 - q1), mediana

"""Traducción y gravedad de los códigos de issues de GBIF."""

from __future__ import annotations

from dataclasses import dataclass

GRAVEDAD_GRAVE = "grave"
GRAVEDAD_AVISO = "aviso"
GRAVEDAD_INFO = "informativo"

GRAVES = frozenset(
    {
        "ZERO_COORDINATE",
        "COORDINATE_OUT_OF_RANGE",
        "COORDINATE_INVALID",
        "COUNTRY_COORDINATE_MISMATCH",
        "PRESUMED_SWAPPED_COORDINATE",
        "PRESUMED_NEGATED_LATITUDE",
        "PRESUMED_NEGATED_LONGITUDE",
        "RECORDED_DATE_INVALID",
    }
)

# texto, gravedad. Los de GRAVES se fuerzan a grave aunque aquí digan otra cosa.
_TEXTOS: dict[str, tuple[str, str]] = {
    "ZERO_COORDINATE": ("Coordenada en el punto cero", GRAVEDAD_GRAVE),
    "COORDINATE_OUT_OF_RANGE": ("Coordenada fuera de rango", GRAVEDAD_GRAVE),
    "COORDINATE_INVALID": ("Coordenada inválida", GRAVEDAD_GRAVE),
    "COUNTRY_COORDINATE_MISMATCH": ("La coordenada no cae en el país declarado", GRAVEDAD_GRAVE),
    "PRESUMED_SWAPPED_COORDINATE": ("Latitud y longitud posiblemente intercambiadas", GRAVEDAD_GRAVE),
    "PRESUMED_NEGATED_LATITUDE": ("Latitud posiblemente con el signo cambiado", GRAVEDAD_GRAVE),
    "PRESUMED_NEGATED_LONGITUDE": ("Longitud posiblemente con el signo cambiado", GRAVEDAD_GRAVE),
    "RECORDED_DATE_INVALID": ("Fecha del registro inválida", GRAVEDAD_GRAVE),
    "COORDINATE_ROUNDED": ("Coordenada redondeada", GRAVEDAD_AVISO),
    "COORDINATE_REPROJECTED": ("Coordenada reproyectada", GRAVEDAD_AVISO),
    "COORDINATE_PRECISION_INVALID": ("Precisión de la coordenada inválida", GRAVEDAD_AVISO),
    "COORDINATE_UNCERTAINTY_METERS_INVALID": ("Incertidumbre de la coordenada inválida", GRAVEDAD_AVISO),
    "GEODETIC_DATUM_INVALID": ("Datum geodésico inválido", GRAVEDAD_AVISO),
    "GEODETIC_DATUM_ASSUMED_WGS84": ("Se asume el datum WGS84", GRAVEDAD_INFO),
    "COUNTRY_DERIVED_FROM_COORDINATES": ("País deducido de las coordenadas", GRAVEDAD_INFO),
    "COUNTRY_INVALID": ("Código de país inválido", GRAVEDAD_AVISO),
    "CONTINENT_DERIVED_FROM_COORDINATES": ("Continente deducido de las coordenadas", GRAVEDAD_INFO),
    "CONTINENT_INVALID": ("Continente inválido", GRAVEDAD_AVISO),
    "CONTINENT_COUNTRY_MISMATCH": ("El continente no coincide con el país", GRAVEDAD_AVISO),
    "TAXON_MATCH_FUZZY": ("Coincidencia aproximada del taxón", GRAVEDAD_AVISO),
    "TAXON_MATCH_HIGHERRANK": ("El taxón se resolvió a un rango superior", GRAVEDAD_AVISO),
    "TAXON_MATCH_NONE": ("El taxón no se ha podido resolver", GRAVEDAD_AVISO),
    "TAXON_ID_NOT_FOUND": ("Identificador de taxón no encontrado", GRAVEDAD_AVISO),
    "RECORDED_DATE_MISMATCH": ("La fecha no coincide con el año, el mes o el día", GRAVEDAD_AVISO),
    "RECORDED_DATE_UNLIKELY": ("Fecha del registro poco verosímil", GRAVEDAD_AVISO),
    "IDENTIFIED_DATE_INVALID": ("Fecha de identificación inválida", GRAVEDAD_AVISO),
    "IDENTIFIED_DATE_UNLIKELY": ("Fecha de identificación poco verosímil", GRAVEDAD_AVISO),
    "MODIFIED_DATE_INVALID": ("Fecha de modificación inválida", GRAVEDAD_AVISO),
    "MODIFIED_DATE_UNLIKELY": ("Fecha de modificación poco verosímil", GRAVEDAD_AVISO),
    "BASIS_OF_RECORD_INVALID": ("Tipo de evidencia inválido", GRAVEDAD_AVISO),
    "INDIVIDUAL_COUNT_INVALID": ("Número de individuos inválido", GRAVEDAD_AVISO),
    "OCCURRENCE_STATUS_INFERRED_FROM_INDIVIDUAL_COUNT": (
        "Estado de presencia deducido del número de individuos",
        GRAVEDAD_INFO,
    ),
    "MULTIMEDIA_DATE_INVALID": ("Fecha del multimedia inválida", GRAVEDAD_AVISO),
    "MULTIMEDIA_URI_INVALID": ("Enlace de multimedia inválido", GRAVEDAD_AVISO),
    "REFERENCES_URI_INVALID": ("Enlace de referencias inválido", GRAVEDAD_AVISO),
    "ELEVATION_MIN_MAX_SWAPPED": ("Elevación mínima y máxima intercambiadas", GRAVEDAD_AVISO),
    "ELEVATION_NON_NUMERIC": ("Elevación no numérica", GRAVEDAD_AVISO),
    "ELEVATION_NOT_METRIC": ("Elevación que no está en metros", GRAVEDAD_AVISO),
    "ELEVATION_UNLIKELY": ("Elevación poco verosímil", GRAVEDAD_AVISO),
    "DEPTH_MIN_MAX_SWAPPED": ("Profundidad mínima y máxima intercambiadas", GRAVEDAD_AVISO),
    "DEPTH_NON_NUMERIC": ("Profundidad no numérica", GRAVEDAD_AVISO),
    "DEPTH_NOT_METRIC": ("Profundidad que no está en metros", GRAVEDAD_AVISO),
    "DEPTH_UNLIKELY": ("Profundidad poco verosímil", GRAVEDAD_AVISO),
    "FOOTPRINT_WKT_INVALID": ("Huella WKT inválida", GRAVEDAD_AVISO),
    "AMBIGUOUS_INSTITUTION": ("Institución ambigua", GRAVEDAD_AVISO),
    "AMBIGUOUS_COLLECTION": ("Colección ambigua", GRAVEDAD_AVISO),
    "INSTITUTION_MATCH_FUZZY": ("Coincidencia aproximada de la institución", GRAVEDAD_AVISO),
    "INSTITUTION_MATCH_NONE": ("Institución no encontrada", GRAVEDAD_AVISO),
    "COLLECTION_MATCH_FUZZY": ("Coincidencia aproximada de la colección", GRAVEDAD_AVISO),
    "COLLECTION_MATCH_NONE": ("Colección no encontrada", GRAVEDAD_AVISO),
    "INTERPRETATION_ERROR": ("Error al interpretar el registro", GRAVEDAD_AVISO),
}


@dataclass(frozen=True)
class FichaIssue:
    codigo: str
    texto: str
    gravedad: str


def traducir(codigo: str) -> FichaIssue:
    """Un código desconocido se muestra tal cual y como informativo."""
    texto, gravedad = _TEXTOS.get(codigo, (codigo.replace("_", " ").capitalize(), GRAVEDAD_INFO))
    if codigo in GRAVES:
        gravedad = GRAVEDAD_GRAVE
    return FichaIssue(codigo, texto, gravedad)


def unir_codigos(origen: dict | list | None) -> str | None:
    """Lista de issues de GBIF a una cadena de códigos separados por comas."""
    if isinstance(origen, dict):
        lista = origen.get("issues") or []
    elif isinstance(origen, list):
        lista = origen
    else:
        return None
    vistos: list[str] = []
    for item in lista:
        if not isinstance(item, str):
            continue
        codigo = item.strip()
        if codigo and codigo not in vistos:
            vistos.append(codigo)
    return ",".join(vistos) or None


def codigos_de(issues: str | None) -> list[str]:
    if not issues:
        return []
    return [codigo.strip() for codigo in issues.split(",") if codigo.strip()]


def describir(issues: str | None) -> list[str]:
    """Líneas «texto (gravedad)» para la ficha."""
    return [f"{ficha.texto} ({ficha.gravedad})" for ficha in (traducir(codigo) for codigo in codigos_de(issues))]


def tiene_grave(issues: str | None) -> bool:
    return any(codigo in GRAVES for codigo in codigos_de(issues))


def clausula_sin_graves():
    """Filas que no traen ningún código grave. Sirve para MySQL y para SQLite."""
    from sqlalchemy import literal, or_
    from sqlalchemy.sql import func

    from models import Ocurrencia

    bolsa = literal(",") + func.coalesce(Ocurrencia.issues, "") + literal(",")
    return ~or_(*(bolsa.contains(f",{codigo},") for codigo in sorted(GRAVES)))

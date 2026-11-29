"""Riqueza, índices y curva de acumulación por unidad espacial.

Los índices de Shannon, Pielou y Simpson se calculan con la proporción de
registros de cada especie. Miden publicación, no individuos.

Chao1 usa otra abundancia: los días-localidad distintos de cada especie
(la fecha y las coordenadas redondeadas a 3 decimales). Así un observador
que repite el mismo sitio el mismo día no infla el estimador. La fórmula es
la de Chao con corrección de sesgo, S + f1(f1−1) / (2(f2+1)), que sigue
definida cuando f2 es 0. El intervalo del 95 % usa la varianza de Chao 1987
y una transformación logarítmica; el límite inferior no baja de S.

Una unidad sin nombre no entra en la tabla, ni una cuyo país GADM (nivel 0)
queda fuera de los países del filtro. Por debajo del umbral de registros o
de especies se enseña S y «datos insuficientes», sin índices.

La cuadrícula es la de 10 km de la Agencia Europea de Medio Ambiente.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, replace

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
DATOS_INSUFICIENTES = "datos insuficientes"
UMBRAL_PENDIENTE = 0.01
MIN_REGISTROS = 50
MIN_ESPECIES = 3
MIN_REGISTROS_CELDA = 20
MIN_ESPECIES_CELDA = 3
SEMILLA = 42
PERMUTACIONES = 50
UNIDADES = ("comunidad", "provincia", "municipio", "cuadricula")
_COLUMNAS = {
    "comunidad": Ocurrencia.comunidad_gadm,
    "provincia": Ocurrencia.provincia_gadm,
    "municipio": Ocurrencia.municipio_gadm,
}
_ETIQUETA = {
    "comunidad": "comunidad",
    "provincia": "provincia",
    "municipio": "municipio",
    "cuadricula": "celda",
}
# GADM nivel 0 usa ISO 3166-1 alfa-3. El filtro de la ventana usa alfa-2.
_ISO3 = {
    "AND": "AD", "ALB": "AL", "AUT": "AT", "BLR": "BY", "BEL": "BE", "BIH": "BA",
    "BGR": "BG", "HRV": "HR", "CYP": "CY", "CZE": "CZ", "DNK": "DK", "EST": "EE",
    "FIN": "FI", "FRA": "FR", "DEU": "DE", "GRC": "GR", "HUN": "HU", "ISL": "IS",
    "IRL": "IE", "ITA": "IT", "LVA": "LV", "LIE": "LI", "LTU": "LT", "LUX": "LU",
    "MLT": "MT", "MDA": "MD", "MCO": "MC", "MNE": "ME", "NLD": "NL", "MKD": "MK",
    "NOR": "NO", "POL": "PL", "PRT": "PT", "ROU": "RO", "RUS": "RU", "SMR": "SM",
    "SRB": "RS", "SVK": "SK", "SVN": "SI", "ESP": "ES", "SWE": "SE", "CHE": "CH",
    "UKR": "UA", "GBR": "GB", "VAT": "VA", "GIB": "GI", "FRO": "FO", "XKX": "XK",
    "MAR": "MA", "DZA": "DZ", "TUN": "TN", "LBY": "LY", "EGY": "EG", "TUR": "TR",
    "GEO": "GE", "ARM": "AM", "AZE": "AZ", "ISR": "IL", "LBN": "LB",
    "USA": "US", "CAN": "CA", "MEX": "MX", "BRA": "BR", "ARG": "AR", "CHL": "CL",
    "COL": "CO", "PER": "PE", "URY": "UY", "PRY": "PY", "BOL": "BO", "ECU": "EC",
    "VEN": "VE", "AUS": "AU", "NZL": "NZ", "ZAF": "ZA", "CHN": "CN", "JPN": "JP",
    "IND": "IN", "KOR": "KR", "SEN": "SN", "CPV": "CV", "GRL": "GL",
    "GLP": "GP", "MTQ": "MQ", "GUF": "GF", "REU": "RE", "MYT": "YT", "NCL": "NC",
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
    chao1_inf: float | None
    chao1_sup: float | None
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
    sin_unidad: int = 0
    fuera: int = 0
    linea_sin_unidad: str | None = None
    linea_fuera: str | None = None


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


def varianza_chao1(riqueza: int, f1: int, f2: int) -> float:
    """Varianza de Chao1 (Chao 1987). Con f2 = 0 usa la versión corregida."""
    if f1 <= 1:
        return 0.0
    if f2 > 0:
        return (
            f1 * (f1 - 1) / (2 * (f2 + 1))
            + f1 * (2 * f1 - 1) ** 2 / (4 * (f2 + 1) ** 2)
            + (f1 ** 2) * f2 * (f1 - 1) ** 2 / (4 * (f2 + 1) ** 4)
        )
    estimado = chao1(riqueza, f1, f2)
    if estimado <= 0:
        return 0.0
    return f1 * (f1 - 1) / 2 + f1 * (2 * f1 - 1) ** 2 / 4 - (f1 ** 4) / (4 * estimado)


def intervalo_chao1(riqueza: int, f1: int, f2: int) -> tuple[float, float, float]:
    """Chao1 y su intervalo del 95 % por transformación logarítmica.

    Devuelve (estimado, inferior, superior). El inferior no baja de S.
    Si no hay especies raras, el intervalo es el propio S.
    """
    estimado = chao1(riqueza, f1, f2)
    diferencia = estimado - riqueza
    varianza = varianza_chao1(riqueza, f1, f2)
    if diferencia <= 0 or varianza <= 0:
        return estimado, float(riqueza), float(estimado)
    factor = math.exp(1.96 * math.sqrt(math.log(1 + varianza / (diferencia ** 2))))
    inferior = max(float(riqueza), riqueza + diferencia / factor)
    superior = riqueza + diferencia * factor
    return estimado, inferior, superior


def texto_chao(estimado: float | None, inferior: float | None, superior: float | None) -> str:
    """Chao1 listo para la tabla: «12.0 [10.4–15.2]»."""
    if estimado is None:
        return "—"
    if inferior is None or superior is None:
        return f"{estimado:.1f}"
    return f"{estimado:.1f} [{inferior:.1f}–{superior:.1f}]"


def iso2_de_gadm(gid: str | None) -> str | None:
    """Pasa el gid GADM de nivel 0 (ESP, PRT, FRA) al código de dos letras del filtro."""
    if not gid:
        return None
    codigo = str(gid).strip().strip('"').upper()
    return _ISO3.get(codigo)


def _umbral_entero(nombre: str, defecto: int) -> int:
    texto = os.getenv(nombre, "").strip()
    if texto.isdigit() and int(texto) >= 1:
        return int(texto)
    return defecto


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
    min_registros: int | None = None,
    min_especies: int | None = None,
) -> ResultadoDiversidad:
    """Indicadores de una unidad espacial. «cuadricula» usa celdas de 10 km."""
    filtro = filtro or FiltroKpi()
    registros = _total_filtro(session, filtro)
    if unidad not in _COLUMNAS and unidad != "cuadricula":
        raise ValueError(f"Unidad desconocida: {unidad}.")
    if unidad == "cuadricula":
        env_n, env_s = "DIVERSIDAD_MIN_REGISTROS_CELDA", "DIVERSIDAD_MIN_ESPECIES_CELDA"
        defecto_n, defecto_s = MIN_REGISTROS_CELDA, MIN_ESPECIES_CELDA
    else:
        env_n, env_s = "DIVERSIDAD_MIN_REGISTROS", "DIVERSIDAD_MIN_ESPECIES"
        defecto_n, defecto_s = MIN_REGISTROS, MIN_ESPECIES
    minimo_n = min_registros if min_registros is not None else _umbral_entero(env_n, defecto_n)
    minimo_s = min_especies if min_especies is not None else _umbral_entero(env_s, defecto_s)
    filas = _leer(session, filtro, unidad)
    if unidad == "cuadricula":
        from espacial import max_incertidumbre_10km_m

        tope = max_incertidumbre_10km_m()
        filas = [fila for fila in filas if fila["incertidumbre"] is None or fila["incertidumbre"] <= tope]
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
    validas, sin_nombre, de_borde = _repartir(filas, filtro)
    unidades = tuple(
        _unidad(
            nombre,
            grupo,
            fiable=not nombres_truncadas,
            umbral=umbral,
            semilla=semilla,
            min_registros=minimo_n,
            min_especies=minimo_s,
        )
        for nombre, grupo in _agrupar(validas, filtro.separar_lobo_perro)
    )
    if nota:
        unidades = tuple(_ocultar_veredicto(fila) for fila in unidades)
    paises = tuple(filtro.paises or ())
    return ResultadoDiversidad(
        unidades,
        registros,
        nota,
        nombres_truncadas,
        tuple(avisos),
        sin_unidad=len(sin_nombre),
        fuera=len(de_borde),
        linea_sin_unidad=_linea_sin_unidad(len(sin_nombre), unidad),
        linea_fuera=_linea_fuera(len(de_borde), paises),
    )


def _total_filtro(session: Session, filtro: FiltroKpi) -> int:
    consulta = aplicar(select(func.count()).select_from(Ocurrencia), session, filtro)
    return int(session.scalar(consulta) or 0)


def _nombre_unidad(unidad: str, fila) -> str:
    if unidad != "cuadricula":
        return (fila[7] or "").strip()
    if fila[5] is None or fila[6] is None:
        return ""
    from espacial import celda_10km, proyectar

    return celda_10km(*proyectar(float(fila[5]), float(fila[6])))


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
            Ocurrencia.decimal_latitude if unidad == "cuadricula" else _COLUMNAS[unidad],
            Taxon.canonical_name,
            Taxon.scientific_name,
            Taxon.class_name,
            Taxon.order_name,
            Taxon.family,
            Ocurrencia.raw_json["gadm"]["level0"]["gid"].as_string(),
            Ocurrencia.coordinate_uncertainty_m,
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
                "unidad": _nombre_unidad(unidad, fila),
                "nombre": fila[8] or fila[9] or str(fila[1]),
                "clase": fila[10],
                "orden": fila[11],
                "familia": fila[12],
                "gadm0": (str(fila[13]).strip().strip('"').upper() if fila[13] else ""),
                "incertidumbre": None if fila[14] is None else float(fila[14]),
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


def _repartir(filas: list[dict], filtro: FiltroKpi) -> tuple[list[dict], list[dict], list[dict]]:
    """Separa registros sin unidad y los que caen fuera de los países del filtro.

    Sin nombre de unidad no es un efecto de borde: va a su propia línea.
    Si el gid de nivel 0 no está en el mapa, tampoco se calcula: no se puede
    asegurar que el país sea uno de los pedidos.
    """
    paises = {pais.upper() for pais in (filtro.paises or ())}
    validas: list[dict] = []
    sin_nombre: list[dict] = []
    de_borde: list[dict] = []
    for fila in filas:
        if not fila["unidad"]:
            sin_nombre.append(fila)
            continue
        if paises and _cae_fuera(fila.get("gadm0") or "", paises):
            de_borde.append(fila)
            continue
        validas.append(fila)
    return validas, sin_nombre, de_borde


def _cae_fuera(gid: str, paises: set[str]) -> bool:
    if not gid:
        return False
    iso2 = iso2_de_gadm(gid)
    if iso2 is None:
        return True
    return iso2 not in paises


def _linea_sin_unidad(cantidad: int, unidad: str) -> str | None:
    if cantidad <= 0:
        return None
    return f"{cantidad} registros sin {_ETIQUETA[unidad]}"


def _linea_fuera(cantidad: int, paises: tuple[str, ...]) -> str | None:
    if cantidad <= 0:
        return None
    lista = ", ".join(paises) if paises else "los países del filtro"
    return f"{cantidad} registros fuera de {lista} por la coordenada (efecto de borde)"


def _ocultar_veredicto(fila: DiversidadUnidad) -> DiversidadUnidad:
    """Con una lista a mano, la curva no dice si el muestreo basta."""
    if fila.muestreo in ("muestreo suficiente", "insuficiente"):
        return replace(fila, muestreo="—")
    return fila


def _unidad(
    nombre: str,
    filas: list[dict],
    fiable: bool,
    umbral: float,
    semilla: int,
    min_registros: int,
    min_especies: int,
) -> DiversidadUnidad:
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
    shannon = pielou = simpson = inverso = None
    estimado = inferior = superior = None
    muestreo = "no calculado"
    curva = None
    if len(filas) < min_registros or riqueza < min_especies:
        muestreo = DATOS_INSUFICIENTES
        if riqueza < 2:
            avisos.append(NOTA_UNA_ESPECIE)
    elif riqueza < 2:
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
        estimado, inferior, superior = intervalo_chao1(riqueza, f1, f2)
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
        inferior,
        superior,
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

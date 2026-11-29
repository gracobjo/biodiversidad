"""Tendencias normalizadas por esfuerzo de muestreo y fenología.

Los registros brutos de una especie crecen con los usuarios de iNaturalist.
El denominador es el total del grupo de referencia (la misma clase): primero
la tabla esfuerzo_referencia (facetas de GBIF). Solo si hay una ingesta de
esa clase que cubre el ámbito se usa lo descargado; si no, la proporción
queda en blanco.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from math import atan2, cos, degrees, erfc, exp, pi, sin, sqrt

import numpy as np
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from kpis.filtros import FiltroKpi, aplicar
from kpis.taxonomia import clave_de_especie
from models import EsfuerzoReferencia, Ingesta, Ocurrencia, Taxon

NOTA_BASE = (
    "El esfuerzo de referencia sale de lo descargado en la base, "
    "no del total de GBIF para esa clase."
)
NOTA_SIN_ESFUERZO = "Sin esfuerzo de referencia: ejecuta herramientas.esfuerzo"
NOTA_ANIO_CURSO = "El año en curso queda fuera del cálculo de la tendencia."
NOTA_SERIE_CORTA = "Serie corta: hacen falta al menos 6 años cerrados con datos."
NOTA_RETRASO = (
    "Los dos últimos años cerrados pueden estar incompletos "
    "por el retraso de publicación en GBIF."
)
NOTA_INSUFICIENTE = "Datos insuficientes: hacen falta al menos 30 registros."
DIAS_CACHE = 30
MIN_ANIOS_TENDENCIA = 6
MIN_REGISTROS_FENOLOGIA = 30
FENOLOGIA_MIN_R_DEFECTO = 0.25
# Por defecto GBIF usa facetLimit=10; hacen falta ≥12 meses y ≥ años del intervalo.
FACET_LIMIT = 100
AMBITO_COMPLETO = "completo"
AMBITO_PENINSULA = "peninsula"
# Restar islas al país entero: 3+2 facetas extra frente a ~15+18 regiones peninsulares.
ISLAS_GADM: dict[str, tuple[str, ...]] = {
    "ES": ("ESP.13_1", "ESP.14_1", "ESP.7_1"),  # Baleares, Canarias, Ceuta y Melilla
    "PT": ("PRT.2_1", "PRT.13_1"),  # Azores, Madeira
}
ISLAS_COMUNIDAD = frozenset(
    {
        "islas canarias",
        "canarias",
        "islas baleares",
        "illes balears",
        "ceuta",
        "melilla",
        "ceuta y melilla",
        "azores",
        "madeira",
    }
)


@dataclass(frozen=True)
class ResultadoTendencia:
    pendiente: float
    intercepto: float
    s: int
    z: float
    p_valor: float
    tendencia: str


@dataclass(frozen=True)
class AnioSerie:
    anio: int
    registros: int
    esfuerzo: int
    proporcion: float | None
    celdas_10km: int
    en_curso: bool
    fiable: bool = True
    sin_mes: int = 0
    registros_con_mes: int | None = None


@dataclass(frozen=True)
class MesFenologia:
    mes: int
    registros: int
    esfuerzo: int
    proporcion: float | None


@dataclass(frozen=True)
class FaseVitalMes:
    fase: str
    mes: int
    registros: int


@dataclass(frozen=True)
class ResultadoTendencias:
    clase: str | None
    fuente_esfuerzo: str
    serie: tuple[AnioSerie, ...]
    tendencia_bruta: ResultadoTendencia | None
    tendencia_normalizada: ResultadoTendencia | None
    fenologia: tuple[MesFenologia, ...]
    mes_pico: int | None
    direccion_media: float | None
    concentracion_r: float | None
    p_rayleigh: float | None
    fases: tuple[FaseVitalMes, ...]
    muertos: tuple[MesFenologia, ...]
    muertos_total: int
    registros: int
    avisos: tuple[str, ...]
    exclusiones: tuple[ExclusionAnio, ...] = ()
    datasets_excluidos: tuple[str, ...] = ()
    sin_mes: int = 0


@dataclass(frozen=True)
class ResumenEsfuerzo:
    tocadas: int
    llamadas: int
    anios_consultados: tuple[int, ...]
    anios_en_cache: tuple[int, ...]
    ambito: str = AMBITO_COMPLETO
    exclusiones: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExclusionAnio:
    anio: int
    especie: int
    esfuerzo: int


def theil_sen(x: list[float] | np.ndarray, y: list[float] | np.ndarray) -> tuple[float, float]:
    """Pendiente e intercepto de Theil-Sen. La pendiente es la mediana de las pendientes por pares."""
    xs = np.asarray(x, dtype=float)
    ys = np.asarray(y, dtype=float)
    if xs.size != ys.size:
        raise ValueError("x e y tienen que tener la misma longitud.")
    if xs.size < 2:
        return 0.0, float(ys[0]) if ys.size else 0.0
    pendientes = []
    for i in range(xs.size - 1):
        for j in range(i + 1, xs.size):
            dx = xs[j] - xs[i]
            if dx == 0:
                continue
            pendientes.append((ys[j] - ys[i]) / dx)
    if not pendientes:
        return 0.0, float(np.median(ys))
    pendiente = float(np.median(pendientes))
    intercepto = float(np.median(ys - pendiente * xs))
    return pendiente, intercepto


def mann_kendall(valores: list[float] | np.ndarray) -> ResultadoTendencia:
    """Prueba de Mann-Kendall con corrección por empates en la varianza de S."""
    ys = np.asarray(valores, dtype=float)
    n = int(ys.size)
    if n < 2:
        return ResultadoTendencia(0.0, float(ys[0]) if n else 0.0, 0, 0.0, 1.0, "sin datos")
    s = 0
    for i in range(n - 1):
        diferencias = ys[i + 1 :] - ys[i]
        s += int(np.sum(np.sign(diferencias)))
    _, cuentas = np.unique(ys, return_counts=True)
    termino_empates = 0
    for cuenta in cuentas:
        if int(cuenta) > 1:
            c = int(cuenta)
            termino_empates += c * (c - 1) * (2 * c + 5)
    var_s = (n * (n - 1) * (2 * n + 5) - termino_empates) / 18.0
    if var_s <= 0:
        z = 0.0
    elif s > 0:
        z = (s - 1) / sqrt(var_s)
    elif s < 0:
        z = (s + 1) / sqrt(var_s)
    else:
        z = 0.0
    p_valor = float(erfc(abs(z) / sqrt(2.0)))
    xs = np.arange(n, dtype=float)
    pendiente, intercepto = theil_sen(xs, ys)
    if p_valor >= 0.05:
        etiqueta = "sin tendencia significativa"
    elif pendiente > 0:
        etiqueta = "creciente"
    elif pendiente < 0:
        etiqueta = "decreciente"
    else:
        etiqueta = "sin tendencia significativa"
    return ResultadoTendencia(pendiente, intercepto, s, float(z), p_valor, etiqueta)


def fenologia_min_r() -> float:
    """Umbral de r para mostrar la dirección media. FENOLOGIA_MIN_R, o 0,25."""
    texto = os.getenv("FENOLOGIA_MIN_R", "").strip().replace(",", ".")
    try:
        valor = float(texto)
    except ValueError:
        return FENOLOGIA_MIN_R_DEFECTO
    if 0.0 <= valor <= 1.0:
        return valor
    return FENOLOGIA_MIN_R_DEFECTO


def prueba_rayleigh(n: int, r: float) -> tuple[float, float]:
    """Prueba de Rayleigh: Z = n·r² y p ≈ exp(-Z) bajo uniformidad circular."""
    if n <= 0:
        return 0.0, 1.0
    z = float(n) * float(r) * float(r)
    p_valor = float(exp(-z))
    return z, p_valor


def estadistica_circular(meses: list[int]) -> tuple[float | None, float | None]:
    """Dirección media (mes 1-12) y concentración r (0 a 1) de una lista de meses."""
    if not meses:
        return None, None
    c = s = 0.0
    for mes in meses:
        angulo = 2.0 * pi * (int(mes) - 1) / 12.0
        c += cos(angulo)
        s += sin(angulo)
    n = float(len(meses))
    r = sqrt(c * c + s * s) / n
    if r == 0:
        return None, 0.0
    media = (degrees(atan2(s, c)) % 360.0) / 30.0 + 1.0
    if media > 12.0:
        media -= 12.0
    return media, float(r)


def nota_sin_estacionalidad(r: float) -> str:
    return f"Sin estacionalidad marcada (r = {r:.3f})"


def es_comunidad_insular(nombre: str | None) -> bool:
    """True si el nombre GADM de nivel 1 es Canarias, Baleares, Ceuta, Melilla, Azores o Madeira."""
    if not nombre:
        return False
    return nombre.strip().casefold() in ISLAS_COMUNIDAD


def ambito_de_filtro(filtro: FiltroKpi) -> str:
    """Ámbito de esfuerzo: península si la casilla está activa y no hay comunidad concreta."""
    if filtro.comunidad:
        return AMBITO_COMPLETO
    if filtro.solo_peninsula:
        return AMBITO_PENINSULA
    return AMBITO_COMPLETO


def por_tendencia(session: Session, filtro: FiltroKpi | None = None) -> ResultadoTendencias:
    """Serie anual normalizada, tendencia y fenología del filtro."""
    filtro = filtro or FiltroKpi()
    avisos: list[str] = [NOTA_ANIO_CURSO, NOTA_RETRASO]
    clase = _clase_referencia(session, filtro)
    if clase is None:
        registros = int(
            session.scalar(aplicar(select(func.count()).select_from(Ocurrencia), session, _conteo(filtro))) or 0
        )
        return _vacio(None, "ninguna", registros, avisos + ["Sin clase de referencia."])
    esfuerzo, fuente = _esfuerzo(session, clase, filtro)
    if fuente == "base":
        avisos.append(NOTA_BASE)
    elif fuente == "ninguna":
        avisos.append(NOTA_SIN_ESFUERZO)
    if filtro.solo_peninsula and not filtro.comunidad:
        avisos.append("Ámbito: solo península (sin Canarias, Baleares, Ceuta, Melilla, Azores ni Madeira).")
    filas_brutas = _leer_especie(session, filtro, aplicar_exclusiones=False)
    filas = _aplicar_filtros_tendencia(filas_brutas, filtro)
    esfuerzo_neto = esfuerzo
    quitados_esfuerzo: dict[int, int] = {}
    if filtro.excluir_datasets and fuente != "ninguna":
        esfuerzo_neto, quitados_esfuerzo, n_ll = _restar_datasets_de_esfuerzo(
            esfuerzo, clase, filtro, sesion_http=None
        )
        if n_ll:
            avisos.append(f"Esfuerzo ajustado restando {len(filtro.excluir_datasets)} dataset(s) ({n_ll} llamadas).")
    exclusiones_anio, datasets_excluidos = _resumen_exclusiones(
        filas_brutas, filas, quitados_esfuerzo, filtro
    )
    if datasets_excluidos:
        avisos.append(
            "Datasets excluidos: "
            + ", ".join(datasets_excluidos)
            + ". "
            + "; ".join(
                f"{fila.anio}: especie -{fila.especie}, esfuerzo -{fila.esfuerzo}"
                for fila in exclusiones_anio
                if fila.especie or fila.esfuerzo
            )
        )
    esfuerzo = esfuerzo_neto
    registros = len(filas)
    filas_con_mes = [fila for fila in filas if _tiene_mes(fila)]
    sin_mes_total = registros - len(filas_con_mes)
    if sin_mes_total:
        avisos.append(
            f"{sin_mes_total} registros de la especie sin mes: "
            "entran en la serie bruta y quedan fuera de la normalizada y de la fenología."
        )
    if len(filas_con_mes) < MIN_REGISTROS_FENOLOGIA:
        avisos.append(NOTA_INSUFICIENTE)
    truncadas = _anios_truncados(session, filtro)
    anio_curso = datetime.now().year
    por_anio: dict[int, list[dict]] = {}
    for fila in filas:
        if fila["year"] is None:
            continue
        por_anio.setdefault(int(fila["year"]), []).append(fila)
    serie: list[AnioSerie] = []
    for anio in sorted(por_anio):
        grupo = por_anio[anio]
        con_mes = [fila for fila in grupo if _tiene_mes(fila)]
        bruto = len(grupo)
        n_con_mes = len(con_mes)
        n_sin_mes = bruto - n_con_mes
        den = _suma_esfuerzo(esfuerzo, anio=anio) if fuente != "ninguna" else 0
        # La proporción usa solo registros con mes, igual que el denominador (facetas month).
        proporcion = None if fuente == "ninguna" or den <= 0 else n_con_mes / den
        serie.append(
            AnioSerie(
                anio,
                bruto,
                den,
                proporcion,
                _celdas(grupo),
                anio == anio_curso,
                anio not in truncadas,
                n_sin_mes,
                n_con_mes,
            )
        )
    cerrados = [punto for punto in serie if not punto.en_curso]
    tendencia_bruta = _tendencia_de([float(p.registros) for p in cerrados], [float(p.anio) for p in cerrados], avisos)
    con_prop = [punto for punto in cerrados if punto.proporcion is not None]
    tendencia_norm = _tendencia_de(
        [float(p.proporcion) for p in con_prop if p.proporcion is not None],
        [float(p.anio) for p in con_prop],
        avisos if fuente != "ninguna" else None,
    )
    if any(not punto.fiable for punto in serie):
        avisos.append("Hay años con descarga cortada: esos puntos no son fiables.")
    fenologia = _fenologia(filas_con_mes, esfuerzo if fuente != "ninguna" else {})
    mes_pico = None
    if len(filas_con_mes) >= MIN_REGISTROS_FENOLOGIA and fenologia:
        mes_pico = max(
            fenologia,
            key=lambda fila: (
                fila.proporcion is not None if fuente != "ninguna" else True,
                fila.proporcion if fila.proporcion is not None else fila.registros,
                -fila.mes,
            ),
        ).mes
    meses_obs = [fila["month"] for fila in filas_con_mes if fila["month"] is not None and 1 <= fila["month"] <= 12]
    direccion: float | None = None
    r: float | None = None
    p_rayleigh: float | None = None
    if len(filas_con_mes) >= MIN_REGISTROS_FENOLOGIA and meses_obs:
        media_calc, r = estadistica_circular(meses_obs)
        _z, p_rayleigh = prueba_rayleigh(len(meses_obs), float(r or 0.0))
        umbral_r = fenologia_min_r()
        if r is not None and r < umbral_r:
            avisos.append(nota_sin_estacionalidad(r))
        elif (
            media_calc is not None
            and r is not None
            and r >= umbral_r
            and p_rayleigh is not None
            and p_rayleigh < 0.05
        ):
            direccion = media_calc
    fases = _fases(filas_con_mes) if len(filas_con_mes) >= MIN_REGISTROS_FENOLOGIA else ()
    muertos = _muertos(filas_con_mes)
    muertos_total = sum(fila.registros for fila in muertos)
    return ResultadoTendencias(
        clase,
        fuente,
        tuple(serie),
        tendencia_bruta,
        tendencia_norm,
        fenologia,
        mes_pico,
        direccion,
        r,
        p_rayleigh,
        fases,
        muertos,
        muertos_total,
        registros,
        tuple(dict.fromkeys(avisos)),
        tuple(exclusiones_anio),
        tuple(datasets_excluidos),
        sin_mes_total,
    )


def esfuerzo_desde_base(
    session: Session, clase: str, filtro: FiltroKpi | None = None
) -> dict[tuple[str, int, int], int]:
    """Opción B: totales de la clase en lo ya descargado, por país, año y mes."""
    filtro = filtro or FiltroKpi()
    condiciones = [
        func.upper(func.coalesce(Taxon.class_name, "")) == clase.upper(),
        Ocurrencia.year.is_not(None),
        Ocurrencia.month.is_not(None),
    ]
    if filtro.solo_peninsula and not filtro.comunidad:
        condiciones.append(
            or_(
                Ocurrencia.comunidad_gadm.is_(None),
                Ocurrencia.comunidad_gadm == "",
                ~func.lower(Ocurrencia.comunidad_gadm).in_(sorted(ISLAS_COMUNIDAD)),
            )
        )
    if filtro.excluir_datasets:
        condiciones.append(
            or_(
                Ocurrencia.dataset_key.is_(None),
                ~func.lower(Ocurrencia.dataset_key).in_(
                    [str(d).strip().lower() for d in filtro.excluir_datasets if str(d).strip()]
                ),
            )
        )
    consulta = (
        select(
            Ocurrencia.country_code,
            Ocurrencia.year,
            Ocurrencia.month,
            func.count(Ocurrencia.occurrence_key),
        )
        .select_from(Ocurrencia)
        .join(Taxon, Taxon.taxon_key == clave_de_especie())
        .where(and_(*condiciones))
        .group_by(Ocurrencia.country_code, Ocurrencia.year, Ocurrencia.month)
    )
    base = replace(
        filtro,
        taxon_key=None,
        taxon_keys=None,
        familia=None,
        clase=None,
        solo_amenazadas=False,
        excluir_domesticas=False,
        excluir_graves=False,
        excluir_duplicados=False,
    )
    salida: dict[tuple[str, int, int], int] = {}
    for pais, anio, mes, total in session.execute(aplicar(consulta, session, base)):
        if not pais or anio is None or mes is None:
            continue
        salida[(str(pais).upper(), int(anio), int(mes))] = int(total)
    return salida


def hay_ingesta_de_grupo(session: Session, clase: str, filtro: FiltroKpi) -> bool:
    """True si hay una descarga de esa clase que cubre país, comunidad y años del filtro."""
    from descarga import ambito_cubre

    for ingesta in session.scalars(select(Ingesta).order_by(Ingesta.id.desc())):
        filtros = ingesta.filtros or {}
        if str(filtros.get("rango") or "").upper() != "CLASS":
            continue
        if str(filtros.get("nombre") or "").casefold() != clase.casefold():
            continue
        if ambito_cubre(filtros, filtro):
            return True
    return False


def leer_esfuerzo_tabla(
    session: Session,
    clase: str,
    paises: tuple[str, ...] | None = None,
    gadm_gid: str | None = None,
    ambito: str = AMBITO_COMPLETO,
) -> dict[tuple[str, int, int], int]:
    """Lee esfuerzo_referencia. Vacío si la tabla no tiene filas de esa clase."""
    gid = _gid(gadm_gid)
    consulta = select(
        EsfuerzoReferencia.pais,
        EsfuerzoReferencia.anio,
        EsfuerzoReferencia.mes,
        EsfuerzoReferencia.total,
    ).where(
        and_(
            func.upper(EsfuerzoReferencia.clase) == clase.upper(),
            EsfuerzoReferencia.gadm_gid == gid,
            EsfuerzoReferencia.ambito == ambito,
        )
    )
    if paises:
        consulta = consulta.where(EsfuerzoReferencia.pais.in_([pais.upper() for pais in paises]))
    return {
        (str(pais).upper(), int(anio), int(mes)): int(total)
        for pais, anio, mes, total in session.execute(consulta)
    }


def guardar_esfuerzo(
    session: Session,
    clase: str,
    filas: dict[tuple[str, int, int], int],
    *,
    gadm_gid: str | None = None,
    ambito: str = AMBITO_COMPLETO,
    consultado_en: datetime | None = None,
) -> int:
    """Escribe o actualiza filas de esfuerzo_referencia. Devuelve cuántas toca."""
    cuando = consultado_en or datetime.now(timezone.utc).replace(tzinfo=None)
    gid = _gid(gadm_gid)
    tocadas = 0
    for (pais, anio, mes), total in filas.items():
        clave = (clase, pais.upper(), gid, ambito, int(anio), int(mes))
        fila = session.get(EsfuerzoReferencia, clave)
        if fila is None:
            session.add(
                EsfuerzoReferencia(
                    clase=clase,
                    pais=pais.upper(),
                    gadm_gid=gid,
                    ambito=ambito,
                    anio=int(anio),
                    mes=int(mes),
                    total=int(total),
                    consultado_en=cuando,
                )
            )
        else:
            fila.total = int(total)
            fila.consultado_en = cuando
        tocadas += 1
    session.flush()
    return tocadas


def consultar_esfuerzo_gbif(
    class_key: int,
    pais: str,
    *,
    sesion_http=None,
    anio_min: int | None = None,
    anio_max: int | None = None,
    gadm_gid: str | None = None,
    anios: list[int] | None = None,
    solo_peninsula: bool = False,
    excluir_datasets: tuple[str, ...] | list[str] = (),
) -> tuple[dict[tuple[str, int, int], int], int, tuple[str, ...]]:
    """Opción A: facetas month de GBIF. Devuelve (filas, llamadas, notas de exclusión).

    Solo península: total del país menos las facetas de las islas (menos llamadas
    que pedir cada región peninsular).
    """
    from gbif_cliente import GBIF_API, crear_sesion

    http = sesion_http or crear_sesion()
    pais = pais.upper()
    base = {
        "classKey": str(int(class_key)),
        "country": pais,
        "hasCoordinate": "true",
        "occurrenceStatus": "PRESENT",
        "limit": 0,
        "facetLimit": str(FACET_LIMIT),
    }
    if gadm_gid:
        base["gadmGid"] = gadm_gid
        solo_peninsula = False
    llamadas = 0
    notas: list[str] = []
    if anios is None:
        anios_dict = _facet_counts(http, GBIF_API + "/occurrence/search", {**base, "facet": "year"}, "year")
        llamadas += 1
        anios = sorted(anios_dict)
        if anio_min is not None:
            anios = [anio for anio in anios if anio >= anio_min]
        if anio_max is not None:
            anios = [anio for anio in anios if anio <= anio_max]
    salida: dict[tuple[str, int, int], int] = {}
    islas = ISLAS_GADM.get(pais, ()) if solo_peninsula else ()
    excluidos = tuple(dict.fromkeys(str(d).strip().lower() for d in excluir_datasets if str(d).strip()))
    for anio in anios:
        meses = _facet_counts(
            http,
            GBIF_API + "/occurrence/search",
            {**base, "year": str(anio), "facet": "month"},
            "month",
        )
        llamadas += 1
        por_mes = {mes: total for mes, total in meses.items() if 1 <= mes <= 12}
        for gid_isla in islas:
            restar = _facet_counts(
                http,
                GBIF_API + "/occurrence/search",
                {**base, "gadmGid": gid_isla, "year": str(anio), "facet": "month"},
                "month",
            )
            llamadas += 1
            for mes, total in restar.items():
                if 1 <= mes <= 12:
                    por_mes[mes] = max(0, por_mes.get(mes, 0) - total)
        for dataset in excluidos:
            restar = _facet_counts(
                http,
                GBIF_API + "/occurrence/search",
                {**base, "datasetKey": dataset, "year": str(anio), "facet": "month"},
                "month",
            )
            llamadas += 1
            for mes, total in restar.items():
                if 1 <= mes <= 12:
                    por_mes[mes] = max(0, por_mes.get(mes, 0) - total)
        for mes, total in por_mes.items():
            salida[(pais, anio, mes)] = total
    if islas:
        notas.append(f"{pais}: restadas islas {', '.join(islas)}")
    if excluidos:
        notas.append(f"{pais}: restados datasets {', '.join(excluidos)}")
    return salida, llamadas, tuple(notas)


def clave_clase_gbif(nombre: str, *, sesion_http=None) -> int | None:
    """usageKey de species/match para una clase (p. ej. Mammalia)."""
    from gbif_cliente import GBIF_API, crear_sesion

    http = sesion_http or crear_sesion()
    respuesta = http.get(
        f"{GBIF_API}/species/match",
        params={"name": nombre, "rank": "CLASS", "strict": "true"},
        timeout=60,
    )
    respuesta.raise_for_status()
    payload = respuesta.json()
    if not isinstance(payload, dict):
        return None
    clave = payload.get("usageKey") or payload.get("nubKey")
    return int(clave) if clave is not None else None


def actualizar_esfuerzo_gbif(
    session: Session,
    clase: str,
    paises: list[str],
    *,
    sesion_http=None,
    anio_min: int | None = None,
    anio_max: int | None = None,
    gadm_gid: str | None = None,
    solo_peninsula: bool = False,
    excluir_datasets: tuple[str, ...] | list[str] = (),
    ahora: datetime | None = None,
) -> ResumenEsfuerzo:
    """Rellena esfuerzo_referencia con caché de 30 días (salvo los dos últimos años cerrados)."""
    momento = ahora or datetime.now(timezone.utc).replace(tzinfo=None)
    anio_curso = momento.year
    desde = anio_min or anio_curso - 20
    hasta = anio_max or anio_curso - 1
    ambito = AMBITO_PENINSULA if solo_peninsula and not gadm_gid else AMBITO_COMPLETO
    excluidos = tuple(dict.fromkeys(str(d).strip().lower() for d in excluir_datasets if str(d).strip()))
    plan: list[tuple[str, list[int], list[int]]] = []
    for pais in paises:
        pedir, cache = _anios_a_consultar(
            session, clase, pais, gadm_gid, ambito, desde, hasta, momento
        )
        plan.append((pais.upper(), pedir, cache))
    en_cache = sorted({anio for _pais, _pedir, cache in plan for anio in cache})
    if not any(pedir for _pais, pedir, _cache in plan):
        return ResumenEsfuerzo(0, 0, (), tuple(en_cache), ambito)
    clave = clave_clase_gbif(clase, sesion_http=sesion_http)
    if clave is None:
        raise ValueError(f"GBIF no reconoce la clase «{clase}».")
    tocadas = 0
    llamadas = 0
    consultados: list[int] = []
    notas: list[str] = []
    for pais, pedir, _cache in plan:
        if not pedir:
            continue
        filas, n_llamadas, notas_pais = consultar_esfuerzo_gbif(
            clave,
            pais,
            sesion_http=sesion_http,
            gadm_gid=gadm_gid,
            anios=pedir,
            solo_peninsula=solo_peninsula and not gadm_gid,
            excluir_datasets=excluidos,
        )
        llamadas += n_llamadas
        tocadas += guardar_esfuerzo(
            session, clase, filas, gadm_gid=gadm_gid, ambito=ambito, consultado_en=momento
        )
        consultados.extend(pedir)
        notas.extend(notas_pais)
    return ResumenEsfuerzo(
        tocadas,
        llamadas,
        tuple(sorted(set(consultados))),
        tuple(en_cache),
        ambito,
        tuple(dict.fromkeys(notas)),
    )


def _anios_a_consultar(
    session: Session,
    clase: str,
    pais: str,
    gadm_gid: str | None,
    ambito: str,
    desde: int,
    hasta: int,
    ahora: datetime,
) -> tuple[list[int], list[int]]:
    anio_curso = ahora.year
    recientes = {anio_curso - 1, anio_curso - 2}
    limite = ahora - timedelta(days=DIAS_CACHE)
    gid = _gid(gadm_gid)
    filas = session.execute(
        select(EsfuerzoReferencia.anio, func.max(EsfuerzoReferencia.consultado_en))
        .where(
            and_(
                func.upper(EsfuerzoReferencia.clase) == clase.upper(),
                EsfuerzoReferencia.pais == pais.upper(),
                EsfuerzoReferencia.gadm_gid == gid,
                EsfuerzoReferencia.ambito == ambito,
                EsfuerzoReferencia.anio >= desde,
                EsfuerzoReferencia.anio <= hasta,
            )
        )
        .group_by(EsfuerzoReferencia.anio)
    ).all()
    consultado = {int(anio): cuando for anio, cuando in filas}
    pedir: list[int] = []
    cache: list[int] = []
    for anio in range(desde, hasta + 1):
        cuando = consultado.get(anio)
        if anio in recientes:
            pedir.append(anio)
            continue
        if cuando is None or cuando < limite:
            pedir.append(anio)
        else:
            cache.append(anio)
    return pedir, cache


def _facet_counts(http, url: str, params: dict, nombre: str) -> dict[int, int]:
    respuesta = http.get(url, params=params, timeout=120)
    respuesta.raise_for_status()
    payload = respuesta.json()
    for faceta in payload.get("facets") or []:
        campo = str(faceta.get("field") or "")
        if campo.lower() != nombre.lower() and campo.upper() != nombre.upper():
            continue
        salida: dict[int, int] = {}
        for fila in faceta.get("counts") or []:
            try:
                clave = int(str(fila.get("name")))
            except (TypeError, ValueError):
                continue
            salida[clave] = int(fila.get("count") or 0)
        return salida
    return {}


def _tiene_mes(fila: dict) -> bool:
    mes = fila.get("month")
    return mes is not None and 1 <= int(mes) <= 12


def _vacio(clase, fuente, registros, avisos) -> ResultadoTendencias:
    return ResultadoTendencias(
        clase,
        fuente,
        (),
        None,
        None,
        (),
        None,
        None,
        None,
        None,
        (),
        (),
        0,
        registros,
        tuple(avisos),
        (),
        (),
        0,
    )


def _tendencia_de(
    valores: list[float], anios: list[float], avisos: list[str] | None
) -> ResultadoTendencia | None:
    if len(valores) < MIN_ANIOS_TENDENCIA:
        if avisos is not None and NOTA_SERIE_CORTA not in avisos:
            avisos.append(NOTA_SERIE_CORTA)
        return None
    mk = mann_kendall(valores)
    pendiente, intercepto = theil_sen(anios, valores)
    return ResultadoTendencia(pendiente, intercepto, mk.s, mk.z, mk.p_valor, mk.tendencia)


def _clase_referencia(session: Session, filtro: FiltroKpi) -> str | None:
    if filtro.clase:
        return filtro.clase.strip()
    consulta = (
        select(Taxon.class_name, func.count(Ocurrencia.occurrence_key))
        .select_from(Ocurrencia)
        .join(Taxon, Taxon.taxon_key == clave_de_especie())
        .where(Taxon.class_name.is_not(None), Taxon.class_name != "")
        .group_by(Taxon.class_name)
        .order_by(func.count(Ocurrencia.occurrence_key).desc())
    )
    fila = session.execute(aplicar(consulta, session, _conteo(filtro))).first()
    return None if fila is None else str(fila[0])


def _esfuerzo(
    session: Session, clase: str, filtro: FiltroKpi
) -> tuple[dict[tuple[str, int, int], int], str]:
    paises = tuple(pais.upper() for pais in (filtro.paises or ())) or None
    gadm_gid = _gadm_del_filtro(session, filtro)
    ambito = ambito_de_filtro(filtro) if not gadm_gid else AMBITO_COMPLETO
    tabla = leer_esfuerzo_tabla(session, clase, paises, gadm_gid, ambito=ambito)
    if tabla:
        return tabla, "gbif"
    if hay_ingesta_de_grupo(session, clase, filtro):
        return esfuerzo_desde_base(session, clase, filtro), "base"
    return {}, "ninguna"


def _gadm_del_filtro(session: Session, filtro: FiltroKpi) -> str | None:
    if not filtro.comunidad:
        return None
    from descarga import listar_gadm_nivel1

    for gid, nombre in listar_gadm_nivel1(session):
        if nombre.casefold() == filtro.comunidad.casefold():
            return gid
    return None


def _gid(gadm_gid: str | None) -> str:
    return (gadm_gid or "").strip()


def _suma_esfuerzo(
    esfuerzo: dict[tuple[str, int, int], int],
    *,
    anio: int | None = None,
    mes: int | None = None,
) -> int:
    total = 0
    for (_pais, anio_fila, mes_fila), valor in esfuerzo.items():
        if anio is not None and anio_fila != anio:
            continue
        if mes is not None and mes_fila != mes:
            continue
        total += valor
    return total


def _conteo(filtro: FiltroKpi) -> FiltroKpi:
    """El recuento del estado usa graves/duplicados/domésticas del filtro, sin atípicos SQL."""
    return filtro


def _leer_especie(
    session: Session, filtro: FiltroKpi, *, aplicar_exclusiones: bool = True
) -> list[dict]:
    consulta = (
        select(
            Ocurrencia.occurrence_key,
            Ocurrencia.year,
            Ocurrencia.month,
            Ocurrencia.decimal_latitude,
            Ocurrencia.decimal_longitude,
            Ocurrencia.life_stage,
            Ocurrencia.vitality,
            Ocurrencia.coordinate_uncertainty_m,
            Ocurrencia.comunidad_gadm,
            Ocurrencia.dataset_key,
        )
        .select_from(Ocurrencia)
        .order_by(Ocurrencia.occurrence_key)
    )
    # Atípicos se restan después: el filtro SQL no los conoce.
    sql = replace(filtro, excluir_atipicas=False, excluir_incertidumbre=False)
    salida = []
    for fila in session.execute(aplicar(consulta, session, sql)):
        salida.append(
            {
                "occurrence_key": int(fila[0]),
                "year": None if fila[1] is None else int(fila[1]),
                "month": None if fila[2] is None else int(fila[2]),
                "latitud": None if fila[3] is None else float(fila[3]),
                "longitud": None if fila[4] is None else float(fila[4]),
                "fase": (fila[5] or "").strip() or None,
                "vitalidad": (fila[6] or "").strip().upper() or None,
                "incertidumbre": None if fila[7] is None else float(fila[7]),
                "comunidad": (fila[8] or "").strip() or None,
                "dataset_key": (str(fila[9]).strip().lower() if fila[9] else None),
            }
        )
    if getattr(filtro, "excluir_atipicas", False):
        from kpis.atipicos import claves_atipicas

        sobran = claves_atipicas(session, replace(filtro, excluir_atipicas=False))
        salida = [fila for fila in salida if fila["occurrence_key"] not in sobran]
    if aplicar_exclusiones:
        salida = _aplicar_filtros_tendencia(salida, filtro)
    return salida


def _aplicar_filtros_tendencia(filas: list[dict], filtro: FiltroKpi) -> list[dict]:
    """Solo registros con coordenadas (como el esfuerzo de GBIF con hasCoordinate=true)."""
    excluidos = {str(d).strip().lower() for d in (filtro.excluir_datasets or ()) if str(d).strip()}
    salida = []
    for fila in filas:
        if fila.get("latitud") is None or fila.get("longitud") is None:
            continue
        if filtro.solo_peninsula and not filtro.comunidad and es_comunidad_insular(fila.get("comunidad")):
            continue
        if excluidos and fila.get("dataset_key") in excluidos:
            continue
        salida.append(fila)
    return salida


def _resumen_exclusiones(
    brutas: list[dict],
    filtradas: list[dict],
    quitados_esfuerzo: dict[int, int],
    filtro: FiltroKpi,
) -> tuple[list[ExclusionAnio], list[str]]:
    claves = {fila["occurrence_key"] for fila in filtradas}
    por_anio_sp: dict[int, int] = {}
    for fila in brutas:
        if fila["occurrence_key"] in claves or fila.get("year") is None:
            continue
        anio = int(fila["year"])
        por_anio_sp[anio] = por_anio_sp.get(anio, 0) + 1
    anios = sorted(set(por_anio_sp) | set(quitados_esfuerzo))
    exclusiones = [
        ExclusionAnio(anio, por_anio_sp.get(anio, 0), quitados_esfuerzo.get(anio, 0)) for anio in anios
    ]
    datasets = [
        str(d).strip().lower() for d in (filtro.excluir_datasets or ()) if str(d).strip()
    ]
    # Títulos si están en la base.
    return exclusiones, list(dict.fromkeys(datasets))


def _restar_datasets_de_esfuerzo(
    esfuerzo: dict[tuple[str, int, int], int],
    clase: str,
    filtro: FiltroKpi,
    *,
    sesion_http=None,
) -> tuple[dict[tuple[str, int, int], int], dict[int, int], int]:
    """Resta del denominador las facetas month de los datasets excluidos."""
    excluidos = tuple(dict.fromkeys(str(d).strip().lower() for d in filtro.excluir_datasets if str(d).strip()))
    if not excluidos or not esfuerzo:
        return esfuerzo, {}, 0
    from gbif_cliente import GBIF_API, crear_sesion

    http = sesion_http or crear_sesion()
    clave = clave_clase_gbif(clase, sesion_http=http)
    if clave is None:
        return esfuerzo, {}, 0
    paises = sorted({pais for pais, _a, _m in esfuerzo})
    anios = sorted({anio for _p, anio, _m in esfuerzo})
    neto = dict(esfuerzo)
    quitados: dict[int, int] = {}
    llamadas = 0
    for pais in paises:
        for anio in anios:
            for dataset in excluidos:
                meses = _facet_counts(
                    http,
                    GBIF_API + "/occurrence/search",
                    {
                        "classKey": str(clave),
                        "country": pais,
                        "datasetKey": dataset,
                        "hasCoordinate": "true",
                        "occurrenceStatus": "PRESENT",
                        "year": str(anio),
                        "facet": "month",
                        "limit": 0,
                        "facetLimit": str(FACET_LIMIT),
                    },
                    "month",
                )
                llamadas += 1
                for mes, total in meses.items():
                    if not (1 <= mes <= 12):
                        continue
                    clave_fila = (pais, anio, mes)
                    if clave_fila not in neto:
                        continue
                    resta = min(neto[clave_fila], int(total))
                    neto[clave_fila] -= resta
                    quitados[anio] = quitados.get(anio, 0) + resta
    return neto, quitados, llamadas


def _anios_truncados(session: Session, filtro: FiltroKpi) -> set[int]:
    from repository import BiodiversidadRepository

    repo = BiodiversidadRepository(session)
    truncadas = {clave for clave, _nombre in repo.especies_truncadas(filtro)}
    if not truncadas:
        return set()
    # Si alguna especie del filtro está truncada en ese ámbito, marca todos los años del filtro.
    anios = set()
    if filtro.anio_min is not None and filtro.anio_max is not None:
        anios = set(range(filtro.anio_min, filtro.anio_max + 1))
    else:
        for fila in session.execute(
            aplicar(select(Ocurrencia.year).distinct(), session, filtro)
        ):
            if fila[0] is not None:
                anios.add(int(fila[0]))
    return anios


def _celdas(filas: list[dict]) -> int:
    from espacial import celda_10km, max_incertidumbre_10km_m, proyectar

    tope = max_incertidumbre_10km_m()
    codigos: set[str] = set()
    for fila in filas:
        if fila["latitud"] is None or fila["longitud"] is None:
            continue
        if fila["incertidumbre"] is not None and fila["incertidumbre"] > tope:
            continue
        codigos.add(celda_10km(*proyectar(fila["latitud"], fila["longitud"])))
    return len(codigos)


def _fenologia(filas: list[dict], esfuerzo: dict[tuple[str, int, int], int]) -> tuple[MesFenologia, ...]:
    por_mes: dict[int, int] = {mes: 0 for mes in range(1, 13)}
    for fila in filas:
        if fila["month"] is None or not (1 <= fila["month"] <= 12):
            continue
        por_mes[fila["month"]] += 1
    salida = []
    for mes in range(1, 13):
        den = _suma_esfuerzo(esfuerzo, mes=mes) if esfuerzo else 0
        bruto = por_mes[mes]
        prop = None if not esfuerzo or den <= 0 else bruto / den
        salida.append(MesFenologia(mes, bruto, den, prop))
    return tuple(salida)


def _fases(filas: list[dict]) -> tuple[FaseVitalMes, ...]:
    cuentas: dict[tuple[str, int], int] = {}
    for fila in filas:
        if not fila["fase"] or fila["month"] is None or not (1 <= fila["month"] <= 12):
            continue
        clave = (fila["fase"], fila["month"])
        cuentas[clave] = cuentas.get(clave, 0) + 1
    return tuple(
        FaseVitalMes(fase, mes, total)
        for (fase, mes), total in sorted(cuentas.items(), key=lambda par: (par[0][0], par[0][1]))
    )


def _muertos(filas: list[dict]) -> tuple[MesFenologia, ...]:
    por_mes: dict[int, int] = {mes: 0 for mes in range(1, 13)}
    for fila in filas:
        if fila["vitalidad"] != "DEAD" or fila["month"] is None or not (1 <= fila["month"] <= 12):
            continue
        por_mes[fila["month"]] += 1
    return tuple(MesFenologia(mes, por_mes[mes], 0, None) for mes in range(1, 13) if por_mes[mes])

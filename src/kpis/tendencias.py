"""Tendencias normalizadas por esfuerzo de muestreo y fenología.

Los registros brutos de una especie crecen con los usuarios de iNaturalist.
El denominador es el total del grupo de referencia (la misma clase): primero
la tabla esfuerzo_referencia (facetas de GBIF) y, si falta, lo descargado
en la base, con aviso.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import erfc, sqrt

import numpy as np
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from kpis.filtros import FiltroKpi, aplicar
from kpis.taxonomia import clave_de_especie
from models import EsfuerzoReferencia, Ocurrencia, Taxon

NOTA_BASE = (
    "El esfuerzo de referencia sale de lo descargado en la base, "
    "no del total de GBIF para esa clase."
)
NOTA_ANIO_CURSO = "El año en curso queda fuera del cálculo de la tendencia."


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
    tendencia: ResultadoTendencia | None
    fenologia: tuple[MesFenologia, ...]
    mes_pico: int | None
    fases: tuple[FaseVitalMes, ...]
    muertos: tuple[MesFenologia, ...]
    registros: int
    avisos: tuple[str, ...]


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
    """Prueba de Mann-Kendall (S, Z y p bilateral) y la pendiente de Theil-Sen sobre el índice."""
    ys = np.asarray(valores, dtype=float)
    n = int(ys.size)
    if n < 2:
        return ResultadoTendencia(0.0, float(ys[0]) if n else 0.0, 0, 0.0, 1.0, "sin datos")
    s = 0
    for i in range(n - 1):
        diferencias = ys[i + 1 :] - ys[i]
        s += int(np.sum(np.sign(diferencias)))
    # Empates: ajuste de la varianza.
    _, cuentas = np.unique(ys, return_counts=True)
    termino_empates = 0
    for cuenta in cuentas:
        if cuenta > 1:
            termino_empates += cuenta * (cuenta - 1) * (2 * cuenta + 5)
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


def por_tendencia(session: Session, filtro: FiltroKpi | None = None) -> ResultadoTendencias:
    """Serie anual normalizada, tendencia y fenología del filtro."""
    filtro = filtro or FiltroKpi()
    registros = int(
        session.scalar(aplicar(select(func.count()).select_from(Ocurrencia), session, filtro)) or 0
    )
    clase = _clase_referencia(session, filtro)
    avisos: list[str] = [NOTA_ANIO_CURSO]
    if clase is None:
        return ResultadoTendencias(
            None, "ninguna", (), None, (), None, (), (), registros, tuple(avisos + ["Sin clase de referencia."])
        )
    esfuerzo, fuente = _esfuerzo(session, clase, filtro)
    if fuente == "base":
        avisos.append(NOTA_BASE)
    filas = _leer_especie(session, filtro)
    anio_curso = datetime.now().year
    por_anio: dict[int, list[dict]] = {}
    for fila in filas:
        if fila["year"] is None:
            continue
        por_anio.setdefault(int(fila["year"]), []).append(fila)
    serie: list[AnioSerie] = []
    for anio in sorted(por_anio):
        grupo = por_anio[anio]
        bruto = len(grupo)
        den = _suma_esfuerzo(esfuerzo, anio=anio)
        proporcion = None if den <= 0 else bruto / den
        celdas = _celdas(grupo)
        serie.append(AnioSerie(anio, bruto, den, proporcion, celdas, anio == anio_curso))
    cerrados = [punto for punto in serie if not punto.en_curso and punto.proporcion is not None]
    tendencia = None
    if len(cerrados) >= 3:
        tendencia = mann_kendall([punto.proporcion for punto in cerrados if punto.proporcion is not None])
        # Reescala la pendiente al eje de años reales (Theil-Sen sobre el índice 0..n-1).
        if len(cerrados) >= 2:
            anios = [float(punto.anio) for punto in cerrados]
            props = [float(punto.proporcion) for punto in cerrados if punto.proporcion is not None]
            pendiente, intercepto = theil_sen(anios, props)
            tendencia = ResultadoTendencia(
                pendiente, intercepto, tendencia.s, tendencia.z, tendencia.p_valor, tendencia.tendencia
            )
    fenologia = _fenologia(filas, esfuerzo)
    mes_pico = None
    if fenologia:
        mes_pico = max(fenologia, key=lambda fila: (fila.proporcion is not None, fila.proporcion or -1, -fila.mes)).mes
    fases = _fases(filas)
    muertos = _muertos(filas)
    return ResultadoTendencias(
        clase,
        fuente,
        tuple(serie),
        tendencia,
        fenologia,
        mes_pico,
        fases,
        muertos,
        registros,
        tuple(avisos),
    )


def esfuerzo_desde_base(session: Session, clase: str, filtro: FiltroKpi | None = None) -> dict[tuple[str, int, int], int]:
    """Opción B: totales de la clase en lo ya descargado, por país, año y mes."""
    filtro = filtro or FiltroKpi()
    consulta = (
        select(
            Ocurrencia.country_code,
            Ocurrencia.year,
            Ocurrencia.month,
            func.count(Ocurrencia.occurrence_key),
        )
        .select_from(Ocurrencia)
        .join(Taxon, Taxon.taxon_key == clave_de_especie())
        .where(
            and_(
                func.upper(func.coalesce(Taxon.class_name, "")) == clase.upper(),
                Ocurrencia.year.is_not(None),
                Ocurrencia.month.is_not(None),
            )
        )
        .group_by(Ocurrencia.country_code, Ocurrencia.year, Ocurrencia.month)
    )
    # El esfuerzo del grupo no aplica el recorte por especie del filtro.
    from dataclasses import replace

    base = replace(filtro, taxon_key=None, taxon_keys=None, familia=None, clase=None, solo_amenazadas=False)
    salida: dict[tuple[str, int, int], int] = {}
    for pais, anio, mes, total in session.execute(aplicar(consulta, session, base)):
        if not pais or anio is None or mes is None:
            continue
        salida[(str(pais).upper(), int(anio), int(mes))] = int(total)
    return salida


def leer_esfuerzo_tabla(
    session: Session, clase: str, paises: tuple[str, ...] | None = None
) -> dict[tuple[str, int, int], int]:
    """Lee esfuerzo_referencia. Vacío si la tabla no tiene filas de esa clase."""
    consulta = select(
        EsfuerzoReferencia.pais,
        EsfuerzoReferencia.anio,
        EsfuerzoReferencia.mes,
        EsfuerzoReferencia.total,
    ).where(func.upper(EsfuerzoReferencia.clase) == clase.upper())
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
    consultado_en: datetime | None = None,
) -> int:
    """Escribe o actualiza filas de esfuerzo_referencia. Devuelve cuántas toca."""
    cuando = consultado_en or datetime.now(timezone.utc).replace(tzinfo=None)
    tocadas = 0
    for (pais, anio, mes), total in filas.items():
        fila = session.get(EsfuerzoReferencia, (clase, pais.upper(), int(anio), int(mes)))
        if fila is None:
            session.add(
                EsfuerzoReferencia(
                    clase=clase,
                    pais=pais.upper(),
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
) -> dict[tuple[str, int, int], int]:
    """Opción A: facetas year y month de GBIF por país y classKey.

    Primero pide los años (`facet=year`) y, por cada año, los meses
    (`year=…&facet=month`), porque las facetas sueltas no dan el cruce.
    """
    from gbif_cliente import GBIF_API, crear_sesion

    http = sesion_http or crear_sesion()
    pais = pais.upper()
    base = {
        "classKey": str(int(class_key)),
        "country": pais,
        "hasCoordinate": "true",
        "limit": 0,
        "facetLimit": 400,
    }
    anios = _facet_counts(http, GBIF_API + "/occurrence/search", {**base, "facet": "year"}, "year")
    if anio_min is not None:
        anios = {anio: total for anio, total in anios.items() if anio >= anio_min}
    if anio_max is not None:
        anios = {anio: total for anio, total in anios.items() if anio <= anio_max}
    salida: dict[tuple[str, int, int], int] = {}
    for anio in sorted(anios):
        meses = _facet_counts(
            http,
            GBIF_API + "/occurrence/search",
            {**base, "year": str(anio), "facet": "month"},
            "month",
        )
        for mes, total in meses.items():
            if 1 <= mes <= 12:
                salida[(pais, anio, mes)] = total
    return salida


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
) -> int:
    """Rellena esfuerzo_referencia con las facetas de GBIF. Devuelve filas tocadas."""
    clave = clave_clase_gbif(clase, sesion_http=sesion_http)
    if clave is None:
        raise ValueError(f"GBIF no reconoce la clase «{clase}».")
    acumulado: dict[tuple[str, int, int], int] = {}
    for pais in paises:
        acumulado.update(
            consultar_esfuerzo_gbif(
                clave, pais, sesion_http=sesion_http, anio_min=anio_min, anio_max=anio_max
            )
        )
    return guardar_esfuerzo(session, clase, acumulado)


def _facet_counts(http, url: str, params: dict, nombre: str) -> dict[int, int]:
    respuesta = http.get(url, params=params, timeout=120)
    respuesta.raise_for_status()
    payload = respuesta.json()
    facetas = payload.get("facets") or []
    for faceta in facetas:
        if str(faceta.get("field") or "").lower() != nombre.lower():
            # GBIF a veces devuelve YEAR / MONTH en mayúsculas.
            if str(faceta.get("field") or "").upper() != nombre.upper():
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
    fila = session.execute(aplicar(consulta, session, filtro)).first()
    return None if fila is None else str(fila[0])


def _esfuerzo(
    session: Session, clase: str, filtro: FiltroKpi
) -> tuple[dict[tuple[str, int, int], int], str]:
    paises = tuple(pais.upper() for pais in (filtro.paises or ())) or None
    tabla = leer_esfuerzo_tabla(session, clase, paises)
    if tabla:
        return tabla, "gbif"
    return esfuerzo_desde_base(session, clase, filtro), "base"


def _suma_esfuerzo(
    esfuerzo: dict[tuple[str, int, int], int],
    *,
    anio: int | None = None,
    mes: int | None = None,
) -> int:
    total = 0
    for (pais, anio_fila, mes_fila), valor in esfuerzo.items():
        del pais
        if anio is not None and anio_fila != anio:
            continue
        if mes is not None and mes_fila != mes:
            continue
        total += valor
    return total


def _leer_especie(session: Session, filtro: FiltroKpi) -> list[dict]:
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
        )
        .select_from(Ocurrencia)
        .order_by(Ocurrencia.occurrence_key)
    )
    salida = []
    for fila in session.execute(aplicar(consulta, session, filtro)):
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
            }
        )
    return salida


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
        den = _suma_esfuerzo(esfuerzo, mes=mes)
        bruto = por_mes[mes]
        salida.append(MesFenologia(mes, bruto, den, None if den <= 0 else bruto / den))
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

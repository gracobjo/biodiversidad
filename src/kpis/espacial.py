"""EOO, AOO y celdas de 10 km por especie.

Por defecto se apartan las domésticas, los problemas graves, los duplicados,
las coordenadas atípicas y la incertidumbre por encima del umbral. Cada
casilla dice cuántos registros quita, en ese orden, sin contar dos veces
el mismo.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from espacial import (
    NOTA_MAR,
    NOTA_UICN,
    aoo_km2,
    categoria_criterio_b,
    celdas,
    eoo_km2,
    geojson_celdas,
    max_incertidumbre_10km_m,
    max_incertidumbre_m,
    mezcla_peninsula_e_islas,
    resumir_celdas,
    variacion_pct,
)
from kpis.atipicos import Punto, marcar
from kpis.catalogo_domesticas import DOMESTICAS
from kpis.catalogo_issues import GRAVES, codigos_de
from kpis.duplicados import agrupar, dia_de, tiene_foto
from kpis.filtros import FiltroKpi, aplicar
from kpis.taxonomia import clave_de_especie
from models import Dataset, Ocurrencia, Taxon

_DOMESTICAS = tuple(nombre.lower() for nombre, _motivo in DOMESTICAS)


@dataclass(frozen=True)
class Exclusiones:
    domesticas: int = 0
    graves: int = 0
    duplicados: int = 0
    atipicas: int = 0
    generalizadas: int = 0
    alta: int = 0
    generalizadas_aoo: int = 0
    alta_aoo: int = 0

    @property
    def incertidumbre(self) -> int:
        """Las dos causas, en el EOO y el añadido que solo pierde el AOO."""
        return self.generalizadas + self.alta + self.generalizadas_aoo + self.alta_aoo

    @property
    def total(self) -> int:
        return self.domesticas + self.graves + self.duplicados + self.atipicas + self.incertidumbre


@dataclass(frozen=True)
class MedidaEspacial:
    etiqueta: str
    eoo_km2: float | None
    aoo_km2: float | None
    celdas_10km: int
    usados: int
    exclusiones: Exclusiones
    referencia: str | None
    fiable: bool
    avisos: tuple[str, ...]
    usados_aoo: int = 0
    umbral_aoo_m: float | None = None
    umbral_10km_m: float | None = None


@dataclass(frozen=True)
class EspecieEspacial:
    taxon_key: int
    nombre: str
    medidas: tuple[MedidaEspacial, ...]
    variacion_eoo: float | None
    variacion_aoo: float | None
    variacion_celdas: float | None


@dataclass(frozen=True)
class ResultadoEspacial:
    especies: tuple[EspecieEspacial, ...]
    registros: int
    avisos: tuple[str, ...]


def por_especie(session: Session, filtro: FiltroKpi | None = None) -> ResultadoEspacial:
    """EOO, AOO y celdas de cada especie, en uno o dos periodos."""
    filtro = filtro or FiltroKpi()
    periodos = _periodos(filtro)
    registros = int(
        session.scalar(aplicar(select(func.count()).select_from(Ocurrencia), session, _recorte(filtro))) or 0
    )
    from repository import BiodiversidadRepository

    repo = BiodiversidadRepository(session)
    truncadas: set[int] = set()
    for etiqueta, desde, hasta in periodos:
        recorte = replace(_base(filtro), anio_min=desde, anio_max=hasta)
        truncadas.update(clave for clave, _nombre in repo.especies_truncadas(recorte))
        del etiqueta
    filas = _leer(session, filtro)
    grupos: dict[int, list[dict]] = {}
    for fila in filas:
        grupos.setdefault(int(fila["especie"]), []).append(fila)
    especies: list[EspecieEspacial] = []
    hay_mar = False
    for clave, grupo in sorted(grupos.items(), key=lambda par: (-len(par[1]), par[1][0]["nombre"])):
        medidas = tuple(
            _medir(grupo, etiqueta, desde, hasta, filtro, clave not in truncadas) for etiqueta, desde, hasta in periodos
        )
        for medida in medidas:
            if NOTA_MAR in medida.avisos:
                hay_mar = True
        primera, segunda = medidas[0], medidas[1] if len(medidas) > 1 else None
        especies.append(
            EspecieEspacial(
                clave,
                grupo[0]["nombre"],
                medidas,
                None if segunda is None else variacion_pct(primera.eoo_km2, segunda.eoo_km2),
                None if segunda is None else variacion_pct(primera.aoo_km2, segunda.aoo_km2),
                None if segunda is None else variacion_pct(float(primera.celdas_10km), float(segunda.celdas_10km)),
            )
        )
    avisos = [NOTA_UICN]
    if hay_mar:
        avisos.append(NOTA_MAR)
    return ResultadoEspacial(tuple(especies), registros, tuple(avisos))


def geojson_del_filtro(session: Session, filtro: FiltroKpi | None = None) -> dict:
    """Cuadrícula de 10 km de los registros que entran en el análisis, en EPSG:4326."""
    filtro = filtro or FiltroKpi()
    usados = _usados(_en_periodos(_leer(session, filtro), filtro), filtro)
    puntos = [
        (fila["latitud"], fila["longitud"], fila["nombre"])
        for fila in usados
        if fila["latitud"] is not None and fila["longitud"] is not None
    ]
    return geojson_celdas(resumir_celdas(puntos))


def _periodos(filtro: FiltroKpi) -> list[tuple[str, int | None, int | None]]:
    primero = _par(getattr(filtro, "periodo_a_desde", None), getattr(filtro, "periodo_a_hasta", None))
    segundo = _par(getattr(filtro, "periodo_b_desde", None), getattr(filtro, "periodo_b_hasta", None))
    if primero and segundo:
        return [primero, segundo]
    if primero:
        return [primero]
    return [(_etiqueta(filtro.anio_min, filtro.anio_max), filtro.anio_min, filtro.anio_max)]


def _par(desde: int | None, hasta: int | None) -> tuple[str, int | None, int | None] | None:
    if desde is None and hasta is None:
        return None
    return _etiqueta(desde, hasta), desde, hasta


def _etiqueta(desde: int | None, hasta: int | None) -> str:
    if desde and hasta and desde != hasta:
        return f"{desde}-{hasta}"
    if desde:
        return str(desde)
    if hasta:
        return str(hasta)
    return "Todo el periodo"


def _recorte(filtro: FiltroKpi) -> FiltroKpi:
    """El filtro del usuario, sin las exclusiones que se cuentan registro a registro."""
    return replace(filtro, excluir_graves=False, excluir_duplicados=False, excluir_domesticas=False)


def _base(filtro: FiltroKpi) -> FiltroKpi:
    """El recorte geográfico y taxonómico, sin años: cada periodo los aplica después."""
    return replace(_recorte(filtro), anio_min=None, anio_max=None, fecha_desde=None, fecha_hasta=None)


def _leer(session: Session, filtro: FiltroKpi) -> list[dict]:
    especie = clave_de_especie()
    rango = func.upper(func.coalesce(Taxon.taxon_rank, ""))
    estado = func.upper(func.coalesce(Taxon.taxonomic_status, ""))
    consulta = (
        select(
            Ocurrencia.occurrence_key,
            especie,
            Taxon.canonical_name,
            Taxon.scientific_name,
            Ocurrencia.scientific_name,
            Ocurrencia.accepted_scientific_name,
            Ocurrencia.specific_epithet,
            Ocurrencia.infraspecific_epithet,
            Ocurrencia.decimal_latitude,
            Ocurrencia.decimal_longitude,
            Ocurrencia.coordinate_uncertainty_m,
            Ocurrencia.issues,
            Ocurrencia.year,
            Ocurrencia.event_date,
            Ocurrencia.month,
            Ocurrencia.day,
            Ocurrencia.dataset_key,
            Dataset.title,
            Ocurrencia.comunidad_gadm,
            Ocurrencia.provincia_gadm,
            Ocurrencia.municipio_gadm,
            Ocurrencia.raw_json,
        )
        .select_from(Ocurrencia)
        .join(Taxon, Taxon.taxon_key == especie)
        .outerjoin(Dataset, Dataset.dataset_key == Ocurrencia.dataset_key)
        .where(and_(rango == "SPECIES", estado == "ACCEPTED"))
        .order_by(Ocurrencia.occurrence_key)
    )
    salida = []
    for fila in session.execute(aplicar(consulta, session, _base(filtro))):
        if fila[1] is None:
            continue
        salida.append(
            {
                "occurrence_key": int(fila[0]),
                "especie": int(fila[1]),
                "nombre": fila[2] or fila[3] or fila[4] or str(fila[1]),
                "cientifico": fila[3] or "",
                "nombre_registro": fila[4] or "",
                "aceptado": fila[5] or "",
                "epiteto": fila[6] or "",
                "infra": fila[7] or "",
                "latitud": None if fila[8] is None else float(fila[8]),
                "longitud": None if fila[9] is None else float(fila[9]),
                "incertidumbre": None if fila[10] is None else float(fila[10]),
                "issues": fila[11],
                "year": fila[12],
                "fecha": fila[13],
                "month": fila[14],
                "day": fila[15],
                "dataset_key": fila[16],
                "dataset": fila[17],
                "comunidad": fila[18],
                "provincia": fila[19],
                "municipio": fila[20],
                "raw": fila[21] if isinstance(fila[21], dict) else None,
            }
        )
    return salida


def _medir(
    grupo: list[dict],
    etiqueta: str,
    desde: int | None,
    hasta: int | None,
    filtro: FiltroKpi,
    fiable: bool,
) -> MedidaEspacial:
    en_periodo = [fila for fila in grupo if _en_anios(fila["year"], desde, hasta)]
    base, exclusiones_base = _cribar(en_periodo, filtro)
    activo = bool(getattr(filtro, "excluir_incertidumbre", False))
    tope_10 = max_incertidumbre_10km_m()
    tope_aoo = max_incertidumbre_m()
    para_10, generalizadas, alta = _partir_umbral(base, tope_10, activo)
    _sobran, generalizadas_aoo, alta_aoo = _partir_umbral(para_10, tope_aoo, activo)
    para_aoo = _partir_umbral(base, tope_aoo, activo)[0]
    puntos_10 = _coordenadas(para_10)
    puntos_aoo = _coordenadas(para_aoo)
    area = eoo_km2(puntos_10)
    ocupacion = aoo_km2(puntos_aoo) if puntos_aoo else 0.0
    avisos: list[str] = []
    if not fiable:
        avisos.append("Descarga cortada en este periodo: el área no es fiable.")
    if puntos_10 and mezcla_peninsula_e_islas(puntos_10):
        avisos.append(NOTA_MAR)
    exclusiones = Exclusiones(
        exclusiones_base.domesticas,
        exclusiones_base.graves,
        exclusiones_base.duplicados,
        exclusiones_base.atipicas,
        generalizadas,
        alta,
        generalizadas_aoo,
        alta_aoo,
    )
    return MedidaEspacial(
        etiqueta,
        area,
        ocupacion if puntos_aoo else None,
        len(celdas(puntos_10, 10)) if puntos_10 else 0,
        len(para_10),
        exclusiones,
        categoria_criterio_b(area, ocupacion if puntos_aoo else None),
        fiable,
        tuple(avisos),
        len(para_aoo),
        tope_aoo if activo else None,
        tope_10 if activo else None,
    )


def _en_anios(year: int | None, desde: int | None, hasta: int | None) -> bool:
    if year is None:
        return desde is None and hasta is None
    if desde is not None and int(year) < desde:
        return False
    if hasta is not None and int(year) > hasta:
        return False
    return True


def _en_periodos(filas: list[dict], filtro: FiltroKpi) -> list[dict]:
    periodos = _periodos(filtro)
    return [fila for fila in filas if any(_en_anios(fila["year"], desde, hasta) for _etiqueta, desde, hasta in periodos)]


def _usados(filas: list[dict], filtro: FiltroKpi) -> list[dict]:
    """Registros de las celdas de 10 km y del GeoJSON: umbral de 5.000 m."""
    base = _cribar(filas, filtro)[0]
    return _partir_umbral(base, max_incertidumbre_10km_m(), bool(getattr(filtro, "excluir_incertidumbre", False)))[0]


def _cribar(filas: list[dict], filtro: FiltroKpi) -> tuple[list[dict], Exclusiones]:
    quedan = list(filas)
    domesticas = graves = duplicados = atipicas = 0
    if filtro.excluir_domesticas:
        quedan, domesticas = _quitar(quedan, _es_domestica)
    if filtro.excluir_graves:
        quedan, graves = _quitar(quedan, lambda fila: bool(set(codigos_de(fila["issues"])) & GRAVES))
    if filtro.excluir_duplicados:
        sobran = _claves_duplicadas(quedan)
        antes = len(quedan)
        quedan = [fila for fila in quedan if fila["occurrence_key"] not in sobran]
        duplicados = antes - len(quedan)
    if getattr(filtro, "excluir_atipicas", False):
        sobran = _claves_atipicas(quedan)
        antes = len(quedan)
        quedan = [fila for fila in quedan if fila["occurrence_key"] not in sobran]
        atipicas = antes - len(quedan)
    sin_coordenada = [fila for fila in quedan if fila["latitud"] is None or fila["longitud"] is None]
    quedan = [fila for fila in quedan if fila not in sin_coordenada]
    return quedan, Exclusiones(domesticas, graves, duplicados, atipicas)


def _partir_umbral(filas: list[dict], tope: float, activo: bool) -> tuple[list[dict], int, int]:
    """Quita la incertidumbre por encima del tope y la parte en generalizada o alta."""
    if not activo:
        return list(filas), 0, 0
    quedan: list[dict] = []
    generalizadas = alta = 0
    for fila in filas:
        valor = fila["incertidumbre"]
        if valor is not None and valor > tope:
            if _es_generalizada(fila):
                generalizadas += 1
            else:
                alta += 1
        else:
            quedan.append(fila)
    return quedan, generalizadas, alta


def _es_generalizada(fila: dict) -> bool:
    """Coordenada movida a propósito para ocultar una especie sensible.

    En el lince el aviso está en informationWithheld («to protect threatened
    taxon» o «at the request of the observer»), con unos 28 km. No aparece el
    issue COORDINATE_UNCERTAINTY. Si ese issue llega con un valor de ofuscación
    de iNaturalist, también cuenta.
    """
    raw = fila.get("raw") or {}
    withheld = raw.get("informationWithheld") if isinstance(raw, dict) else None
    if isinstance(withheld, str) and withheld.strip():
        return True
    if withheld not in (None, "", [], {}):
        return True
    ofuscada = any(codigo.startswith("COORDINATE_UNCERTAINTY") for codigo in codigos_de(fila.get("issues")))
    valor = fila.get("incertidumbre")
    return bool(ofuscada and valor is not None and valor >= 20_000)


def _coordenadas(filas: list[dict]) -> list[tuple[float, float]]:
    return [
        (fila["latitud"], fila["longitud"])
        for fila in filas
        if fila["latitud"] is not None and fila["longitud"] is not None
    ]


def _quitar(filas: list[dict], predicado) -> tuple[list[dict], int]:
    fuera = [fila for fila in filas if predicado(fila)]
    return [fila for fila in filas if fila not in fuera], len(fuera)


def _es_domestica(fila: dict) -> bool:
    epiteto = fila["epiteto"].strip().lower()
    infra = fila["infra"].strip().lower()
    if epiteto == "familiaris" or infra == "familiaris":
        return True
    for texto in (fila["nombre"], fila["cientifico"], fila["nombre_registro"], fila["aceptado"]):
        base = (texto or "").strip().lower()
        if any(base == nombre or base.startswith(nombre + " ") for nombre in _DOMESTICAS):
            return True
    return False


def _claves_duplicadas(filas: list[dict]) -> set[int]:
    miembros = []
    for fila in filas:
        miembros.append(
            (
                fila["occurrence_key"],
                fila["especie"],
                dia_de(fila["fecha"], fila["year"], fila["month"], fila["day"]),
                fila["latitud"],
                fila["longitud"],
                fila["dataset_key"],
                fila["dataset"],
                fila["incertidumbre"],
                tiene_foto(fila["raw"]),
            )
        )
    sobran: set[int] = set()
    for grupo in agrupar(miembros):
        queda = grupo.conservado().occurrence_key
        sobran.update(miembro.occurrence_key for miembro in grupo.miembros if miembro.occurrence_key != queda)
    return sobran


def _claves_atipicas(filas: list[dict]) -> set[int]:
    puntos = []
    for fila in filas:
        if fila["latitud"] is None or fila["longitud"] is None:
            continue
        puntos.append(
            Punto(
                fila["occurrence_key"],
                fila["especie"],
                fila["nombre"],
                fila["latitud"],
                fila["longitud"],
                not (fila["comunidad"] or fila["provincia"] or fila["municipio"]),
                fila["issues"],
            )
        )
    return {punto.occurrence_key for punto in marcar(puntos)}

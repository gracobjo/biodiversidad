"""Servicio único de ingesta GBIF: partición, incremental, Download API e historial.

La GUI y la CLI solo llaman aquí. La paginación de bajo nivel sigue en descarga.py.
"""

from __future__ import annotations

import calendar
import io
import os
import time
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import pandas as pd
import requests

from descarga import (
    TOPE_DURO,
    _catalogos,
    _especies_distintas,
    _filtros,
    _unicos,
    aviso_de_cuota,
    contar_en_gbif,
    descarga_max,
    listar_gadm_nivel1,
    paginar_ocurrencias,
    resolver_gadm,
)
from gbif_cliente import GBIF_API, ClienteGbif

LogFn = Callable[[str], None]
ProgFn = Callable[[int, int, str], None]
CancelFn = Callable[[], bool]


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@dataclass
class Trozo:
    pais: str
    year: str | None = None
    month: int | None = None
    total: int = 0
    estado: str = "pendiente"  # pendiente | ok | cancelado | error

    def filtros_anios(self) -> dict[str, str]:
        if self.year and self.month:
            ultimo = calendar.monthrange(int(self.year), int(self.month))[1]
            inicio = f"{self.year}-{int(self.month):02d}-01"
            fin = f"{self.year}-{int(self.month):02d}-{ultimo:02d}"
            return {"eventDate": f"{inicio},{fin}"}
        if self.year:
            return {"year": str(self.year)}
        return {}

    def a_dict(self) -> dict[str, Any]:
        return {
            "pais": self.pais,
            "year": self.year,
            "month": self.month,
            "total": self.total,
            "estado": self.estado,
            "filtro": self.filtros_anios(),
        }


@dataclass
class Estimacion:
    total_gbif: int
    trozos: list[Trozo]
    peticiones: int
    bytes_estimados: int
    media_raw_json: float
    supera_maximo: bool
    maximo: int
    necesita_particion: bool

    @property
    def mb_estimados(self) -> float:
        return self.bytes_estimados / (1024 * 1024)


@dataclass
class ResumenIngesta:
    ingesta_id: int | None
    taxon_key: int
    nombre: str
    rango: str
    total_gbif: int
    descargados: int
    guardados: int
    nuevos: int
    actualizados: int
    fichas_nuevas: int
    especies: int
    segundos: float
    estado: str
    metodo: str
    doi: str | None = None
    aviso: str | None = None
    trozos: list[dict[str, Any]] = field(default_factory=list)
    mb_estimados: float | None = None


def media_raw_json_bytes(sesion_bd) -> float:
    """Tamaño medio de raw_json en lo ya guardado (aprox. para la estimación)."""
    from sqlalchemy import text

    with sesion_bd() as session:
        try:
            if session.bind.dialect.name == "mysql":
                valor = session.scalar(text("SELECT AVG(LENGTH(CAST(raw_json AS CHAR))) FROM ocurrencias"))
            else:
                valor = session.scalar(text("SELECT AVG(LENGTH(CAST(raw_json AS TEXT))) FROM ocurrencias"))
        except Exception:
            valor = None
    if valor is None or float(valor) <= 0:
        return 6500.0
    return float(valor)


def _normalizar_forzar(valor: str | None) -> str | None:
    if not valor:
        return None
    texto = valor.strip().lower().replace("á", "a")
    if texto in ("ano", "year", "anio"):
        return "año"
    if texto in ("mes", "month"):
        return "mes"
    raise ValueError("forzar_particion debe ser «año» o «mes».")


def planificar_trozos(
    sesion_http: requests.Session,
    taxon_key: int,
    paises: list[str],
    anios: dict[str, str],
    gadm_gid: str | None,
    *,
    last_interpreted: str | None = None,
    forzar_particion: str | None = None,
) -> list[Trozo]:
    """Si el total pasa de 100.000 (o con --forzar-particion), parte por años y, si hace falta, por meses."""
    forzar = _normalizar_forzar(forzar_particion)
    extra = {}
    if last_interpreted:
        extra["lastInterpreted"] = last_interpreted

    def _count(pais: str, filtros: dict[str, str]) -> int:
        params = {
            "taxonKey": taxon_key,
            "country": pais,
            "hasCoordinate": "true",
            "limit": 0,
            **filtros,
            **extra,
        }
        if gadm_gid:
            params["gadmGid"] = gadm_gid
        respuesta = sesion_http.get(f"{GBIF_API}/occurrence/search", params=params, timeout=60)
        respuesta.raise_for_status()
        return int(respuesta.json().get("count") or 0)

    trozos: list[Trozo] = []
    year_txt = anios.get("year") or ""
    if "eventDate" in anios and not year_txt:
        partes = str(anios["eventDate"]).split(",")
        try:
            y0 = int(partes[0][:4])
            y1 = int(partes[-1][:4])
            anios_evt = list(range(y0, y1 + 1))
        except (ValueError, IndexError):
            anios_evt = []
        for pais in paises:
            total = _count(pais, anios)
            if forzar is None and total <= TOPE_DURO:
                trozos.append(Trozo(pais=pais, total=total, estado="pendiente"))
                continue
            if not anios_evt:
                trozos.append(Trozo(pais=pais, total=total, estado="pendiente"))
                continue
            for anio in anios_evt:
                trozos.extend(
                    _partir_anio(
                        sesion_http, taxon_key, pais, str(anio), gadm_gid, extra, forzar=forzar
                    )
                )
        return trozos

    if year_txt and "," in year_txt:
        a, b = [int(p.strip()) for p in year_txt.split(",", 1)]
        anios_lista = list(range(min(a, b), max(a, b) + 1))
    elif year_txt and year_txt.isdigit():
        anios_lista = [int(year_txt)]
    else:
        anios_lista = []

    if not anios_lista:
        for pais in paises:
            total = _count(pais, anios)
            trozos.append(Trozo(pais=pais, total=total, estado="pendiente"))
        return trozos

    for pais in paises:
        if forzar is None:
            filtros_pais = {"year": year_txt} if year_txt else {}
            total = _count(pais, filtros_pais)
            if total <= TOPE_DURO:
                trozos.append(
                    Trozo(
                        pais=pais,
                        year=year_txt if len(anios_lista) == 1 else f"{anios_lista[0]},{anios_lista[-1]}",
                        total=total,
                        estado="pendiente",
                    )
                )
                continue
            if len(anios_lista) == 1:
                trozos.extend(
                    _partir_anio(
                        sesion_http,
                        taxon_key,
                        pais,
                        str(anios_lista[0]),
                        gadm_gid,
                        extra,
                        forzar="mes",
                        total_conocido=total,
                    )
                )
                continue
        for anio in anios_lista:
            trozos.extend(
                _partir_anio(
                    sesion_http, taxon_key, pais, str(anio), gadm_gid, extra, forzar=forzar
                )
            )
    return trozos


def _partir_anio(
    sesion_http: requests.Session,
    taxon_key: int,
    pais: str,
    anio: str,
    gadm_gid: str | None,
    extra: dict[str, str],
    *,
    forzar: str | None = None,
    total_conocido: int | None = None,
) -> list[Trozo]:
    params = {
        "taxonKey": taxon_key,
        "country": pais,
        "year": anio,
        "hasCoordinate": "true",
        "limit": 0,
        **extra,
    }
    if gadm_gid:
        params["gadmGid"] = gadm_gid
    if total_conocido is None:
        respuesta = sesion_http.get(f"{GBIF_API}/occurrence/search", params=params, timeout=60)
        respuesta.raise_for_status()
        total = int(respuesta.json().get("count") or 0)
    else:
        total = total_conocido
    partir_meses = forzar == "mes" or total > TOPE_DURO
    if not partir_meses:
        return [Trozo(pais=pais, year=anio, total=total, estado="pendiente")]
    salida: list[Trozo] = []
    for mes in range(1, 13):
        params_m = {**params, "month": str(mes)}
        r = sesion_http.get(f"{GBIF_API}/occurrence/search", params=params_m, timeout=60)
        r.raise_for_status()
        n = int(r.json().get("count") or 0)
        if n > 0:
            salida.append(Trozo(pais=pais, year=anio, month=mes, total=n, estado="pendiente"))
    if not salida and total > 0:
        return [Trozo(pais=pais, year=anio, total=total, estado="pendiente")]
    # year=N puede ser mayor que la suma de month=1..12: GBIF deja month vacío
    # si eventDate es solo el año o un rango que cruza meses. occurrence/search
    # no filtra «sin mes»; esos registros sí salen con year=N (y no son ABSENT).
    return salida


def estimar_ingesta(
    sesion_bd,
    sesion_http: requests.Session,
    taxon_key: int,
    paises: list[str],
    anios: dict[str, str],
    gadm_gid: str | None,
    maximo: int,
    *,
    last_interpreted: str | None = None,
    forzar_particion: str | None = None,
) -> Estimacion:
    trozos = planificar_trozos(
        sesion_http,
        taxon_key,
        paises,
        anios,
        gadm_gid,
        last_interpreted=last_interpreted,
        forzar_particion=forzar_particion,
    )
    total = sum(t.total for t in trozos)
    media = media_raw_json_bytes(sesion_bd)
    a_traer = min(total, maximo)
    # Páginas de 300 + 1 count por trozo (ya hechos) + catálogos approx.
    peticiones = sum(max(1, (min(t.total, maximo) + 299) // 300) for t in trozos) + len(trozos)
    return Estimacion(
        total_gbif=total,
        trozos=trozos,
        peticiones=peticiones,
        bytes_estimados=int(a_traer * media),
        media_raw_json=media,
        supera_maximo=total > maximo,
        maximo=maximo,
        necesita_particion=any(t.month is not None or (t.year and t.total > 0) for t in trozos)
        and (total > TOPE_DURO or len(trozos) > len(paises)),
    )


def claves_existentes(sesion_bd, claves: list[int]) -> set[int]:
    from sqlalchemy import select

    from models import Ocurrencia

    if not claves:
        return set()
    halladas: set[int] = set()
    with sesion_bd() as session:
        for i in range(0, len(claves), 500):
            lote = claves[i : i + 500]
            halladas.update(session.scalars(select(Ocurrencia.occurrence_key).where(Ocurrencia.occurrence_key.in_(lote))))
    return halladas


def construir_predicado_download(
    taxon_key: int,
    paises: list[str],
    anios: dict[str, str],
    gadm_gid: str | None,
    *,
    has_coordinate: bool = True,
) -> dict[str, Any]:
    """Predicado JSON de la Download API equivalente a los filtros de la ventana."""
    predicados: list[dict[str, Any]] = [
        {"type": "equals", "key": "TAXON_KEY", "value": str(taxon_key)},
    ]
    if len(paises) == 1:
        predicados.append({"type": "equals", "key": "COUNTRY", "value": paises[0]})
    else:
        predicados.append(
            {
                "type": "in",
                "key": "COUNTRY",
                "values": [p.upper() for p in paises],
            }
        )
    if has_coordinate:
        predicados.append({"type": "equals", "key": "HAS_COORDINATE", "value": "true"})
    if gadm_gid:
        predicados.append({"type": "equals", "key": "GADM_GID", "value": gadm_gid})
    year = anios.get("year")
    if year and "," in year:
        a, b = [p.strip() for p in year.split(",", 1)]
        predicados.append({"type": "greaterThanOrEquals", "key": "YEAR", "value": a})
        predicados.append({"type": "lessThanOrEquals", "key": "YEAR", "value": b})
    elif year and year.isdigit():
        predicados.append({"type": "equals", "key": "YEAR", "value": year})
    event = anios.get("eventDate")
    if event and "," in event:
        a, b = [p.strip() for p in event.split(",", 1)]
        predicados.append({"type": "greaterThanOrEquals", "key": "EVENT_DATE", "value": a})
        predicados.append({"type": "lessThanOrEquals", "key": "EVENT_DATE", "value": b})
    if len(predicados) == 1:
        return predicados[0]
    return {"type": "and", "predicates": predicados}


def filas_simple_csv_a_registros(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Convierte un SIMPLE_CSV (tab) al dict que espera upsert_ocurrencias."""
    salida: list[dict[str, Any]] = []
    for _, fila in df.iterrows():
        clave = fila.get("gbifID") or fila.get("key")
        if pd.isna(clave):
            continue
        registro: dict[str, Any] = {
            "key": int(clave),
            "taxonKey": _entero(fila.get("taxonKey")),
            "speciesKey": _entero(fila.get("speciesKey")),
            "scientificName": _texto(fila.get("scientificName")),
            "acceptedScientificName": _texto(fila.get("acceptedScientificName")),
            "taxonRank": _texto(fila.get("taxonRank")),
            "countryCode": _texto(fila.get("countryCode")),
            "decimalLatitude": _float(fila.get("decimalLatitude")),
            "decimalLongitude": _float(fila.get("decimalLongitude")),
            "year": _entero(fila.get("year")),
            "month": _entero(fila.get("month")),
            "day": _entero(fila.get("day")),
            "eventDate": _texto(fila.get("eventDate")),
            "basisOfRecord": _texto(fila.get("basisOfRecord")),
            "datasetKey": _texto(fila.get("datasetKey")),
            "publishingOrgKey": _texto(fila.get("publishingOrgKey")),
            "issues": _issues(fila.get("issue") or fila.get("issues")),
        }
        salida.append(registro)
    return salida


def filas_dwca_a_registros(
    ocurrencias: pd.DataFrame,
    *,
    multimedia: pd.DataFrame | None = None,
    verbatim: pd.DataFrame | None = None,
) -> list[dict[str, Any]]:
    """DWCA: occurrence.txt (+ multimedia opcional). Rellena species_key, issues y GADM."""
    salida: list[dict[str, Any]] = []
    media_por_id: dict[str, list[dict[str, Any]]] = {}
    if multimedia is not None and not multimedia.empty:
        id_col = next(
            (c for c in ("gbifID", "id", "coreid", "CoreId") if c in multimedia.columns),
            None,
        )
        if id_col is not None:
            for _, fila in multimedia.iterrows():
                bruto = fila.get(id_col)
                if pd.isna(bruto) or bruto is None or str(bruto).strip() == "":
                    continue
                texto = str(bruto).strip()
                oid = str(int(float(texto))) if texto.replace(".", "", 1).isdigit() else texto
                media_por_id.setdefault(oid, []).append(
                    {
                        "type": _texto(fila.get("type")) or "StillImage",
                        "format": _texto(fila.get("format")),
                        "identifier": _texto(fila.get("identifier")),
                        "references": _texto(fila.get("references")),
                    }
                )
    for _, fila in ocurrencias.iterrows():
        clave = fila.get("gbifID") or fila.get("id")
        if clave is None or (isinstance(clave, float) and pd.isna(clave)) or str(clave).strip() in ("", "nan"):
            continue
        oid = str(int(float(clave))) if str(clave).replace(".", "", 1).isdigit() else str(clave)
        gadm = {}
        for nivel, col in (
            ("level0", "level0Gid"),
            ("level1", "level1Gid"),
            ("level2", "level2Gid"),
            ("level3", "level3Gid"),
        ):
            gid = _texto(fila.get(col) or fila.get(f"gadm{nivel[-1]}Gid"))
            name = _texto(
                fila.get(col.replace("Gid", "Name") if col.endswith("Gid") else None)
                or fila.get(f"{nivel}Name")
            )
            # Columnas frecuentes en DWCA de GBIF
            if nivel == "level1":
                gid = gid or _texto(fila.get("gadmLevel1Gid") or fila.get("stateProvince"))
                name = name or _texto(fila.get("gadmLevel1Name") or fila.get("stateProvince"))
            if nivel == "level0":
                gid = gid or _texto(fila.get("gadmLevel0Gid"))
                name = name or _texto(fila.get("gadmLevel0Name"))
            if gid or name:
                gadm[nivel] = {"gid": gid, "name": name}
        # Nombres GADM explícitos si vienen
        for nivel, gcol, ncol in (
            ("level0", "gadmLevel0Gid", "gadmLevel0Name"),
            ("level1", "gadmLevel1Gid", "gadmLevel1Name"),
            ("level2", "gadmLevel2Gid", "gadmLevel2Name"),
            ("level3", "gadmLevel3Gid", "gadmLevel3Name"),
        ):
            gid = _texto(fila.get(gcol))
            name = _texto(fila.get(ncol))
            if gid or name:
                gadm[nivel] = {"gid": gid, "name": name}
        registro: dict[str, Any] = {
            "key": int(float(clave)),
            "taxonKey": _entero(fila.get("taxonKey")),
            "speciesKey": _entero(fila.get("speciesKey")),
            "scientificName": _texto(fila.get("scientificName")),
            "acceptedScientificName": _texto(fila.get("acceptedScientificName")),
            "taxonRank": _texto(fila.get("taxonRank")),
            "countryCode": _texto(fila.get("countryCode")),
            "decimalLatitude": _float(fila.get("decimalLatitude")),
            "decimalLongitude": _float(fila.get("decimalLongitude")),
            "coordinateUncertaintyInMeters": _float(fila.get("coordinateUncertaintyInMeters")),
            "year": _entero(fila.get("year")),
            "month": _entero(fila.get("month")),
            "day": _entero(fila.get("day")),
            "eventDate": _texto(fila.get("eventDate")),
            "basisOfRecord": _texto(fila.get("basisOfRecord")),
            "datasetKey": _texto(fila.get("datasetKey")),
            "publishingOrgKey": _texto(fila.get("publishingOrgKey")),
            "issues": _issues(fila.get("issue") or fila.get("issues")),
            "lifeStage": _texto(fila.get("lifeStage")),
            "vitality": _texto(fila.get("vitality")),
            "media": media_por_id.get(oid) or media_por_id.get(str(clave)) or [],
        }
        if gadm:
            registro["gadm"] = gadm
        salida.append(registro)
    return salida


def leer_download_zip(ruta_o_bytes: Path | bytes, formato: str = "DWCA") -> list[dict[str, Any]]:
    """Lee un zip de la Download API (DWCA o SIMPLE_CSV)."""
    if isinstance(ruta_o_bytes, bytes):
        buffer = io.BytesIO(ruta_o_bytes)
    else:
        buffer = open(ruta_o_bytes, "rb")
    try:
        with zipfile.ZipFile(buffer) as zf:
            nombres = zf.namelist()
            if formato.upper() == "SIMPLE_CSV" or any(n.endswith(".csv") and "occurrence" not in n.lower() for n in nombres):
                csv_name = next((n for n in nombres if n.endswith(".csv")), None)
                if not csv_name:
                    raise ValueError("El zip SIMPLE_CSV no trae CSV.")
                with zf.open(csv_name) as fh:
                    df = pd.read_csv(fh, sep="\t", dtype=str, low_memory=False)
                return filas_simple_csv_a_registros(df)
            occ_name = next((n for n in nombres if n.endswith("occurrence.txt") or n == "occurrence.txt"), None)
            if not occ_name:
                raise ValueError("El DWCA no trae occurrence.txt.")
            with zf.open(occ_name) as fh:
                occ = pd.read_csv(fh, sep="\t", dtype=str, low_memory=False)
            multi = None
            multi_name = next((n for n in nombres if "multimedia" in n.lower() and n.endswith(".txt")), None)
            if multi_name:
                with zf.open(multi_name) as fh:
                    multi = pd.read_csv(fh, sep="\t", dtype=str, low_memory=False)
            return filas_dwca_a_registros(occ, multimedia=multi)
    finally:
        if not isinstance(ruta_o_bytes, bytes):
            buffer.close()


def ejecutar_ingesta(
    nombre: str,
    paises: list[str],
    anios: dict[str, str],
    maximo: int,
    gadm: str | None,
    *,
    sesion_bd,
    on_log: LogFn,
    on_progreso: ProgFn,
    cancelado: CancelFn,
    confirmar: Callable[[Estimacion], bool] | None = None,
    incremental: bool = False,
    download_api: bool = False,
    formato: str = "DWCA",
    reanudar_id: int | None = None,
    forzar_particion: str | None = None,
    interpretado_desde: str | None = None,
) -> ResumenIngesta:
    """Punto de entrada único: partición automática, incremental o Download API."""
    from sqlalchemy import func, select

    from models import Ingesta, Taxon
    from repository import BiodiversidadRepository

    inicio_reloj = time.perf_counter()
    inicio = _ahora()
    cliente = ClienteGbif()
    on_log(f"Resolviendo «{nombre}» en GBIF...")
    taxon = cliente.match_especie(nombre)
    usage_key = taxon.get("usageKey")
    if not usage_key:
        raise ValueError(f"GBIF no reconoce el nombre «{nombre}».")
    rango = str(taxon.get("rank") or "")
    cientifico = str(taxon.get("canonicalName") or taxon.get("scientificName") or nombre)
    on_log(f"Taxón: {cientifico} (clave {usage_key}, rango {rango or 'sin rango'}).")

    conocidos: list[tuple[str, str]] = []
    with sesion_bd() as session:
        conocidos = listar_gadm_nivel1(session)
    gadm_gid, gadm_nombre = resolver_gadm(gadm, conocidos, cliente.sesion)
    if gadm_gid:
        on_log(f"Comunidad: {gadm_nombre or gadm_gid} ({gadm_gid}).")

    last_interpreted = None
    if interpretado_desde:
        fecha = interpretado_desde.strip().rstrip(",*")
        last_interpreted = f"{fecha},*"
        on_log(f"Incremental forzado: lastInterpreted={last_interpreted}")
    elif incremental:
        with sesion_bd() as session:
            ultima = session.scalar(
                select(Ingesta)
                .where(
                    Ingesta.taxon_key == int(usage_key),
                    Ingesta.estado.in_(("completa", "truncada", "ok")),
                )
                .order_by(Ingesta.id.desc())
            )
            if ultima and ultima.fin:
                last_interpreted = f"{ultima.fin.date().isoformat()},*"
                on_log(f"Incremental: lastInterpreted={last_interpreted}")
            else:
                on_log("No hay ingesta previa correcta; se descarga el periodo completo.")

    if download_api:
        return _ingesta_download_api(
            cliente,
            int(usage_key),
            taxon,
            cientifico,
            rango,
            paises,
            anios,
            gadm_gid,
            gadm_nombre,
            formato,
            sesion_bd,
            on_log,
            on_progreso,
            cancelado,
            inicio,
            inicio_reloj,
        )

    # Reanudar
    trozos_previos: list[Trozo] | None = None
    ingesta_id = reanudar_id
    if reanudar_id is not None:
        with sesion_bd() as session:
            fila = session.get(Ingesta, reanudar_id)
            if fila is None:
                raise ValueError(f"No existe la ingesta {reanudar_id}.")
            trozos_previos = [
                Trozo(
                    pais=t["pais"],
                    year=t.get("year"),
                    month=t.get("month"),
                    total=int(t.get("total") or 0),
                    estado=str(t.get("estado") or "pendiente"),
                )
                for t in (fila.trozos or [])
            ]
            primer_pendiente = next(
                (i for i, t in enumerate(trozos_previos) if t.estado != "ok"),
                None,
            )
            if primer_pendiente is None:
                on_log(f"La ingesta {reanudar_id} no tiene trozos pendientes.")
            else:
                on_log(
                    f"Reanudando ingesta {reanudar_id} desde el trozo {primer_pendiente + 1} "
                    f"(primer pendiente)."
                )

    estimacion = estimar_ingesta(
        sesion_bd,
        cliente.sesion,
        int(usage_key),
        paises,
        anios,
        gadm_gid,
        maximo,
        last_interpreted=last_interpreted,
        forzar_particion=forzar_particion,
    )
    if trozos_previos is not None:
        estimacion.trozos = trozos_previos
        estimacion.total_gbif = sum(t.total for t in trozos_previos)

    on_log(
        f"Estimación: {estimacion.total_gbif:,} registros, "
        f"{len(estimacion.trozos)} trozos, ~{estimacion.peticiones} peticiones, "
        f"~{estimacion.mb_estimados:.1f} MB en la base "
        f"(media raw_json {estimacion.media_raw_json:.0f} B)."
    )
    if forzar_particion:
        on_log(f"Partición forzada por {forzar_particion}.")
    if estimacion.supera_maximo:
        on_log(
            f"El total ({estimacion.total_gbif:,}) supera DESCARGA_MAX/máximo ({maximo:,}). "
            "Se pedirá confirmación."
        )
        if confirmar is not None and not confirmar(estimacion):
            return ResumenIngesta(
                None,
                int(usage_key),
                cientifico,
                rango,
                estimacion.total_gbif,
                0,
                0,
                0,
                0,
                0,
                0,
                round(time.perf_counter() - inicio_reloj, 1),
                "cancelada",
                "particion" if estimacion.necesita_particion else "busqueda",
                aviso="Cancelado en la confirmación por superar el máximo.",
                mb_estimados=estimacion.mb_estimados,
            )

    metodo = (
        "particion"
        if forzar_particion
        or len(estimacion.trozos) > 1
        or any(t.month for t in estimacion.trozos)
        else "busqueda"
    )
    if last_interpreted and not forzar_particion:
        metodo = "busqueda"

    # Crear o reutilizar fila de ingesta
    if ingesta_id is None:
        with sesion_bd() as session:
            repo = BiodiversidadRepository(session)
            ingesta_id = repo.anotar_ingesta(
                taxon_key=int(usage_key),
                filtros={
                    **_filtros(paises, anios, gadm_gid, gadm_nombre, rango, cientifico),
                    "incremental": bool(last_interpreted),
                    "lastInterpreted": last_interpreted,
                    "forzar_particion": forzar_particion,
                },
                total_gbif=estimacion.total_gbif,
                descargados=0,
                inicio=inicio,
                fin=_ahora(),
                estado="en_curso",
                metodo=metodo,
                trozos=[t.a_dict() for t in estimacion.trozos],
            )

    restantes = maximo
    todos: list[dict[str, Any]] = []
    claves_antes: set[int] = set()
    cancelada = False
    for indice, trozo in enumerate(estimacion.trozos):
        if trozo.estado == "ok":
            continue
        if cancelado() or restantes <= 0:
            cancelada = bool(cancelado())
            if cancelada:
                _actualizar_trozos(sesion_bd, ingesta_id, estimacion.trozos, "cancelada")
                on_log("Cancelado entre trozos. Los trozos ya guardados se conservan.")
            break
        if trozo.total > TOPE_DURO:
            trozo.estado = "error"
            on_log(f"Trozo {trozo.pais} {trozo.year}/{trozo.month} sigue sobre {TOPE_DURO:,}; se omite.")
            _actualizar_trozos(sesion_bd, ingesta_id, estimacion.trozos, "en_curso")
            continue
        a_traer = min(trozo.total, restantes)
        on_log(
            f"Trozo {indice + 1}/{len(estimacion.trozos)}: {trozo.pais} "
            f"{trozo.year or ''}{('/' + str(trozo.month)) if trozo.month else ''} → {a_traer:,}"
        )
        on_progreso(indice, len(estimacion.trozos), f"Trozo {indice + 1}/{len(estimacion.trozos)}")
        filtros_t = trozo.filtros_anios()
        registros = paginar_ocurrencias(
            cliente.sesion,
            int(usage_key),
            [trozo.pais],
            {**filtros_t, **({"lastInterpreted": last_interpreted} if last_interpreted else {})},
            a_traer,
            gadm_gid,
            on_pagina=lambda pais, llevados, objetivo: on_log(f"{pais}: {llevados:,}/{objetivo:,}"),
            cancelado=cancelado,
        )
        if cancelado():
            # No se ha guardado este trozo: queda pendiente para reanudar.
            trozo.estado = "pendiente"
            cancelada = True
            _actualizar_trozos(sesion_bd, ingesta_id, estimacion.trozos, "cancelada")
            on_log("Cancelado entre trozos. Los trozos ya guardados se conservan.")
            break
        unicos = _unicos(registros)
        if not unicos:
            trozo.estado = "ok"
            _actualizar_trozos(sesion_bd, ingesta_id, estimacion.trozos, "en_curso")
            continue
        orgs, datasets = _catalogos(cliente.sesion, unicos, cancelado)
        if cancelado():
            trozo.estado = "pendiente"
            cancelada = True
            _actualizar_trozos(sesion_bd, ingesta_id, estimacion.trozos, "cancelada")
            on_log("Cancelado entre trozos. Los trozos ya guardados se conservan.")
            break
        claves = [int(r["key"]) for r in unicos if r.get("key")]
        ya = claves_existentes(sesion_bd, claves)
        claves_antes.update(ya)
        with sesion_bd() as session:
            repo = BiodiversidadRepository(session)
            repo.upsert_taxon(taxon)
            repo.upsert_organizaciones(orgs)
            repo.upsert_datasets(datasets)
            repo.upsert_ocurrencias(unicos)
        trozo.estado = "ok"
        todos.extend(unicos)
        restantes -= len(unicos)
        _actualizar_trozos(
            sesion_bd,
            ingesta_id,
            estimacion.trozos,
            "en_curso",
            descargados=len(_unicos(todos)),
            nuevos=sum(1 for r in todos if int(r["key"]) not in claves_antes),
        )

    unicos = _unicos(todos)
    claves = [int(r["key"]) for r in unicos if r.get("key")]
    estado = "cancelada" if cancelada else ("completa" if len(unicos) >= estimacion.total_gbif else "truncada")
    if estimacion.total_gbif == 0:
        estado = "vacia"
    if cancelada and any(t.estado == "ok" for t in estimacion.trozos):
        estado = "cancelada"

    nuevos = sum(1 for k in claves if k not in claves_antes)
    actualizados = sum(1 for k in claves if k in claves_antes)
    descargados_total = sum(t.total for t in estimacion.trozos if t.estado == "ok")
    if not cancelada and descargados_total >= estimacion.total_gbif and estimacion.total_gbif > 0:
        estado = "completa"
    elif not cancelada and estimacion.total_gbif == 0:
        estado = "vacia"
    elif not cancelada and descargados_total < estimacion.total_gbif:
        estado = "truncada"
    with sesion_bd() as session:
        fila = session.get(Ingesta, ingesta_id)
        if fila:
            fila.descargados = descargados_total if descargados_total else len(unicos)
            fila.estado = estado
            fila.fin = _ahora()
            fila.nuevos = nuevos
            fila.actualizados = actualizados
            fila.metodo = metodo
            fila.trozos = [t.a_dict() for t in estimacion.trozos]

    on_log(
        f"Listo: {len(unicos):,} en esta pasada, {descargados_total:,} en trozos ok. "
        f"Nuevos={nuevos}, actualizados={actualizados}. Estado {estado}."
    )
    return ResumenIngesta(
        ingesta_id,
        int(usage_key),
        cientifico,
        rango,
        estimacion.total_gbif,
        descargados_total or len(unicos),
        len(unicos),
        nuevos,
        actualizados,
        0,
        _especies_distintas(unicos),
        round(time.perf_counter() - inicio_reloj, 1),
        estado,
        metodo,
        trozos=[t.a_dict() for t in estimacion.trozos],
        mb_estimados=estimacion.mb_estimados,
    )


def _ingesta_download_api(
    cliente: ClienteGbif,
    usage_key: int,
    taxon: dict,
    cientifico: str,
    rango: str,
    paises: list[str],
    anios: dict[str, str],
    gadm_gid: str | None,
    gadm_nombre: str | None,
    formato: str,
    sesion_bd,
    on_log: LogFn,
    on_progreso: ProgFn,
    cancelado: CancelFn,
    inicio: datetime,
    inicio_reloj: float,
) -> ResumenIngesta:
    from sqlalchemy import select

    from models import Ingesta, Ocurrencia
    from repository import BiodiversidadRepository

    usuario = os.getenv("GBIF_USER", "").strip()
    clave = os.getenv("GBIF_PASSWORD", "").strip()
    email = os.getenv("GBIF_EMAIL", "").strip()
    if not usuario or not clave or not email:
        raise ValueError("Faltan GBIF_USER, GBIF_PASSWORD o GBIF_EMAIL en .env.")

    formato = formato.upper().replace("-", "_")
    if formato in ("SIMPLE_CSV", "SIMPLECSV", "CSV"):
        fmt = "SIMPLE_CSV"
        on_log(
            "SIMPLE_CSV: va separado por tabuladores y trae menos columnas "
            "(sin multimedia ni GADM completo). Mejor DWCA para galería y cuadrícula."
        )
    else:
        fmt = "DWCA"

    predicado = construir_predicado_download(usage_key, paises, anios, gadm_gid)
    cuerpo = {
        "creator": usuario,
        "notificationAddresses": [email],
        "sendNotification": True,
        "format": fmt,
        "predicate": predicado,
    }
    on_log("Enviando petición a la Download API...")
    respuesta = cliente.sesion.post(
        f"{GBIF_API}/occurrence/download/request",
        json=cuerpo,
        auth=(usuario, clave),
        timeout=120,
    )
    if respuesta.status_code not in (201, 200):
        raise RuntimeError(f"Download API: {respuesta.status_code} {respuesta.text[:400]}")
    download_key = respuesta.text.strip().strip('"')
    on_log(f"Petición aceptada: {download_key}. Sondeo cada 30 s...")

    with sesion_bd() as session:
        repo = BiodiversidadRepository(session)
        ingesta_id = repo.anotar_ingesta(
            taxon_key=usage_key,
            filtros={
                **_filtros(paises, anios, gadm_gid, gadm_nombre, rango, cientifico),
                "download_key": download_key,
                "formato": fmt,
            },
            total_gbif=0,
            descargados=0,
            inicio=inicio,
            fin=_ahora(),
            estado="en_curso",
            metodo="download_api",
        )

    estado_api = "RUNNING"
    doi = None
    while estado_api in ("RUNNING", "PREPARING", "SUBMITTED"):
        if cancelado():
            try:
                cliente.sesion.delete(
                    f"{GBIF_API}/occurrence/download/request/{download_key}",
                    auth=(usuario, clave),
                    timeout=60,
                )
            except requests.RequestException:
                pass
            _cerrar_ingesta(sesion_bd, ingesta_id, "cancelada")
            return ResumenIngesta(
                ingesta_id, usage_key, cientifico, rango, 0, 0, 0, 0, 0, 0, 0,
                round(time.perf_counter() - inicio_reloj, 1), "cancelada", "download_api",
            )
        time.sleep(30)
        st = cliente.sesion.get(f"{GBIF_API}/occurrence/download/{download_key}", timeout=60)
        st.raise_for_status()
        payload = st.json()
        estado_api = str(payload.get("status") or "")
        doi = payload.get("doi")
        on_log(f"Estado Download API: {estado_api}")
        on_progreso(0, 1, f"Download API: {estado_api}")

    if estado_api != "SUCCEEDED":
        _cerrar_ingesta(sesion_bd, ingesta_id, "error", mensaje=estado_api)
        raise RuntimeError(f"La descarga terminó en {estado_api}.")

    on_log("Descargando el zip...")
    zip_resp = cliente.sesion.get(
        f"{GBIF_API}/occurrence/download/request/{download_key}",
        auth=(usuario, clave),
        timeout=600,
        stream=True,
    )
    zip_resp.raise_for_status()
    contenido = zip_resp.content
    registros = leer_download_zip(contenido, formato=fmt)
    unicos = _unicos(registros)
    claves = [int(r["key"]) for r in unicos if r.get("key")]
    ya = claves_existentes(sesion_bd, claves)
    orgs, datasets = _catalogos(cliente.sesion, unicos, cancelado)
    with sesion_bd() as session:
        repo = BiodiversidadRepository(session)
        repo.upsert_taxon(taxon)
        repo.upsert_organizaciones(orgs)
        repo.upsert_datasets(datasets)
        guardados = repo.upsert_ocurrencias(unicos)
        fila = session.get(Ingesta, ingesta_id)
        if fila:
            fila.descargados = len(unicos)
            fila.total_gbif = len(unicos)
            fila.estado = "completa"
            fila.fin = _ahora()
            fila.doi = str(doi) if doi else None
            fila.nuevos = sum(1 for c in claves if c not in ya)
            fila.actualizados = sum(1 for c in claves if c in ya)
            fila.metodo = "download_api"
    on_log(f"DOI: {doi}. Guardados {len(unicos):,}.")
    return ResumenIngesta(
        ingesta_id,
        usage_key,
        cientifico,
        rango,
        len(unicos),
        len(unicos),
        len(unicos),
        sum(1 for c in claves if c not in ya),
        sum(1 for c in claves if c in ya),
        0,
        _especies_distintas(unicos),
        round(time.perf_counter() - inicio_reloj, 1),
        "completa",
        "download_api",
        doi=str(doi) if doi else None,
    )


def listar_ingestas(sesion_bd, limite: int = 50) -> list[dict[str, Any]]:
    from sqlalchemy import select

    from models import Ingesta

    with sesion_bd() as session:
        filas = session.scalars(select(Ingesta).order_by(Ingesta.id.desc()).limit(limite)).all()
        return [
            {
                "id": f.id,
                "taxon_key": f.taxon_key,
                "nombre": (f.filtros or {}).get("nombre"),
                "estado": f.estado,
                "metodo": f.metodo,
                "descargados": f.descargados,
                "total_gbif": f.total_gbif,
                "inicio": f.inicio,
                "fin": f.fin,
                "doi": f.doi,
                "nuevos": f.nuevos,
                "actualizados": f.actualizados,
                "trozos": f.trozos,
                "filtros": f.filtros,
            }
            for f in filas
        ]


def marcar_retirados(
    sesion_bd,
    ingesta_id: int,
    *,
    sesion_http: requests.Session | None = None,
    simular: bool = False,
    on_log: LogFn | None = None,
) -> dict[str, int]:
    """Compara claves locales del ámbito de la ingesta con GBIF y marca retirado_en."""
    from sqlalchemy import select, update

    from models import Ingesta, Ocurrencia

    log = on_log or (lambda _m: None)
    http = sesion_http or ClienteGbif().sesion
    with sesion_bd() as session:
        fila = session.get(Ingesta, ingesta_id)
        if fila is None:
            raise ValueError(f"No existe la ingesta {ingesta_id}.")
        filtros = fila.filtros or {}
        paises = [str(p).upper() for p in (filtros.get("paises") or [])]
        taxon_key = int(fila.taxon_key)
        year = filtros.get("year")
        gadm_gid = filtros.get("gadm_gid")
        anios = {}
        if year:
            anios["year"] = year
        if filtros.get("eventDate"):
            anios["eventDate"] = filtros["eventDate"]

        consulta = select(Ocurrencia.occurrence_key).where(
            Ocurrencia.species_key == taxon_key,
            Ocurrencia.retirado_en.is_(None),
        )
        if paises:
            consulta = consulta.where(Ocurrencia.country_code.in_(paises))
        if year and "," in str(year):
            a, b = [int(x) for x in str(year).split(",", 1)]
            consulta = consulta.where(Ocurrencia.year >= min(a, b), Ocurrencia.year <= max(a, b))
        elif year and str(year).isdigit():
            consulta = consulta.where(Ocurrencia.year == int(year))
        locales = set(session.scalars(consulta).all())

    log(f"Claves locales activas en el ámbito: {len(locales):,}.")
    # Pedir claves actuales a GBIF por páginas (solo key)
    actuales: set[int] = set()
    for pais in paises or [None]:
        offset = 0
        while True:
            params: dict[str, Any] = {
                "taxonKey": taxon_key,
                "hasCoordinate": "true",
                "limit": 300,
                "offset": offset,
            }
            if pais:
                params["country"] = pais
            if gadm_gid:
                params["gadmGid"] = gadm_gid
            params.update(anios)
            r = http.get(f"{GBIF_API}/occurrence/search", params=params, timeout=60)
            r.raise_for_status()
            payload = r.json()
            for reg in payload.get("results") or []:
                if reg.get("key"):
                    actuales.add(int(reg["key"]))
            if payload.get("endOfRecords") or offset + 300 >= TOPE_DURO:
                break
            offset += 300
            if not payload.get("results"):
                break

    desaparecidas = locales - actuales
    log(f"En GBIF ahora: {len(actuales):,}. Retiradas candidatas: {len(desaparecidas):,}.")
    if not simular and desaparecidas:
        with sesion_bd() as session:
            ahora = _ahora()
            for i in range(0, len(desaparecidas), 500):
                lote = list(desaparecidas)[i : i + 500]
                session.execute(
                    update(Ocurrencia)
                    .where(Ocurrencia.occurrence_key.in_(lote))
                    .values(retirado_en=ahora)
                )
    return {"locales": len(locales), "actuales": len(actuales), "retirados": len(desaparecidas)}


def _actualizar_trozos(sesion_bd, ingesta_id, trozos: list[Trozo], estado: str, **extra) -> None:
    from models import Ingesta

    with sesion_bd() as session:
        fila = session.get(Ingesta, ingesta_id)
        if not fila:
            return
        fila.trozos = [t.a_dict() for t in trozos]
        fila.estado = estado
        fila.fin = _ahora()
        for clave, valor in extra.items():
            if hasattr(fila, clave):
                setattr(fila, clave, valor)


def _cerrar_ingesta(sesion_bd, ingesta_id, estado: str, mensaje: str | None = None) -> None:
    from models import Ingesta

    with sesion_bd() as session:
        fila = session.get(Ingesta, ingesta_id)
        if fila:
            fila.estado = estado
            fila.fin = _ahora()
            if mensaje:
                fila.mensaje_error = mensaje


def _entero(valor) -> int | None:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    texto = str(valor).strip()
    if not texto or texto.lower() == "nan":
        return None
    try:
        return int(float(texto))
    except ValueError:
        return None


def _float(valor) -> float | None:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _texto(valor) -> str | None:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    texto = str(valor).strip()
    return texto or None


def _issues(valor) -> list[str]:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return []
    if isinstance(valor, list):
        return [str(v) for v in valor]
    texto = str(valor).strip()
    if not texto:
        return []
    if ";" in texto:
        return [p.strip() for p in texto.split(";") if p.strip()]
    if "," in texto:
        return [p.strip() for p in texto.split(",") if p.strip()]
    return [texto]

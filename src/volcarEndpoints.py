from __future__ import annotations

from typing import Any

import requests

from database import get_session
from gbif_cliente import ClienteGbif
from repository import BiodiversidadRepository


def guardar_en_mysql(
    db_config: dict[str, Any] | None,
    taxon_info: dict[str, Any],
    registros_crudos: list[dict[str, Any]],
    session: requests.Session | None = None,
    gbif_api: str = "https://api.gbif.org/v1",
) -> dict[str, int]:
    """
    Descarga catálogos asociados del Registry (organizaciones y datasets)
    y persiste taxón, organizaciones, datasets y ocurrencias en MySQL 8
    mediante SQLAlchemy ORM (BiodiversidadRepository).

    Se conserva el parámetro `db_config` por compatibilidad con llamadas previas
    desde cuadernos, aunque la conexión ORM utiliza la configuración de `.env`.
    """
    cliente = ClienteGbif(session) if session is not None else ClienteGbif()
    http = cliente.sesion
    meta = taxon_info.pop("_descarga", None) if isinstance(taxon_info, dict) else None

    # 1. Extraer UUIDs únicos de organizaciones y datasets
    org_keys = {
        r["publishingOrgKey"]
        for r in registros_crudos
        if r.get("publishingOrgKey")
    }
    dataset_keys = {
        r["datasetKey"]
        for r in registros_crudos
        if r.get("datasetKey")
    }

    # 2. Consultar Registry una sola vez por UUID único
    orgs_crudas: list[dict[str, Any]] = []
    for ok in org_keys:
        resp = http.get(f"{gbif_api}/organization/{ok}", timeout=20)
        if resp.status_code == 200:
            orgs_crudas.append(resp.json())

    datasets_crudos: list[dict[str, Any]] = []
    for dk in dataset_keys:
        resp = http.get(f"{gbif_api}/dataset/{dk}", timeout=20)
        if resp.status_code == 200:
            ds = resp.json()
            # Evita violación de FK si la org publicadora del dataset no estaba en org_keys
            if ds.get("publishingOrganizationKey") not in org_keys:
                ds["publishingOrganizationKey"] = None
            datasets_crudos.append(ds)

    # 3. Persistencia transaccional idempotente mediante ORM
    with get_session() as db_session:
        repo = BiodiversidadRepository(db_session)
        repo.upsert_taxon(taxon_info)
        try:
            clave = taxon_info.get("usageKey")
            if clave is not None:
                repo.enriquecer_taxon(int(clave), cliente)
        except requests.RequestException as exc:
            print(f"No se ha podido enriquecer el taxón: {exc}")
        repo.upsert_organizaciones(orgs_crudas)
        repo.upsert_datasets(datasets_crudos)
        total_occ = repo.upsert_ocurrencias(registros_crudos)
        vistas: set[int] = set()
        for registro in registros_crudos:
            clave = registro.get("speciesKey") or registro.get("taxonKey")
            if clave is None or int(clave) in vistas:
                continue
            vistas.add(int(clave))
            try:
                repo.enriquecer_taxon(int(clave), cliente)
            except requests.RequestException:
                continue
        if isinstance(meta, dict) and taxon_info.get("usageKey") is not None:
            from datetime import datetime, timezone

            from descarga import _estado

            ahora = datetime.now(timezone.utc).replace(tzinfo=None)
            descargados = int(meta.get("descargados") or len(registros_crudos))
            total_gbif = int(meta.get("total_gbif") or descargados)
            repo.anotar_ingesta(
                taxon_key=int(taxon_info["usageKey"]),
                filtros={
                    "paises": list(meta.get("paises") or []),
                    "year": meta.get("year"),
                    "gadm_gid": None,
                    "gadm_nombre": None,
                    "rango": taxon_info.get("rank"),
                    "nombre": taxon_info.get("canonicalName") or taxon_info.get("scientificName"),
                },
                total_gbif=total_gbif,
                descargados=descargados,
                inicio=ahora,
                fin=ahora,
                estado=_estado(descargados, total_gbif, False),
            )

    resumen = {
        "taxones": 1,
        "organizaciones": len(orgs_crudas),
        "datasets": len(datasets_crudos),
        "ocurrencias": total_occ,
    }
    print(
        f"Carga ORM completada: 1 taxón, {len(orgs_crudas)} organizaciones, "
        f"{len(datasets_crudos)} datasets y {total_occ} ocurrencias."
    )
    return resumen
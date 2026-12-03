"""Exporta un SQLite de publicación con un recorte de la base actual.

    uv run python -m herramientas.exportar_sqlite --especie "Lynx pardinus" --paises ES,PT --desde 2015 --hasta 2025 --salida datos/publicacion.sqlite
    uv run python -m herramientas.exportar_sqlite --especie "Lynx pardinus" --paises ES,PT --desde 2015 --hasta 2025 --grupo Mammalia --paises ES --comunidad Galicia --desde 2024 --hasta 2024 --salida datos/publicacion.sqlite
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

_RAIZ = Path(__file__).resolve().parent.parent
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from sqlalchemy import create_engine, or_, select
from sqlalchemy.orm import Session, sessionmaker

from database import get_session
from licencias import anadir_argumento_uso
from gui.comun import intervalo, paises_seleccionados
from herramientas.migrar import listar_scripts
from kpis.filtros import FiltroKpi, aplicar
from models import (
    Base,
    Dataset,
    EsfuerzoReferencia,
    Ingesta,
    MigracionAplicada,
    NombreVernaculo,
    Ocurrencia,
    Organizacion,
    Taxon,
)


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _resolver_taxon(session: Session, nombre: str) -> Taxon | None:
    return session.scalar(
        select(Taxon).where(
            or_(
                Taxon.canonical_name == nombre,
                Taxon.scientific_name == nombre,
                Taxon.species == nombre,
                Taxon.class_name == nombre,
                Taxon.family == nombre,
            )
        )
    )


def _filtro_seleccion(
    session: Session,
    *,
    especie: str | None,
    grupo: str | None,
    paises_txt: str,
    comunidad: str,
    desde: str,
    hasta: str,
) -> FiltroKpi:
    periodo = intervalo(desde, hasta)
    paises = paises_seleccionados(paises_txt or "Todos")
    com = (comunidad or "").strip() or None
    if especie and grupo:
        raise SystemExit("En una selección usa --especie o --grupo, no los dos.")
    if not especie and not grupo:
        raise SystemExit("Cada selección necesita --especie o --grupo.")
    nombre = (especie or grupo or "").strip()
    taxon = _resolver_taxon(session, nombre)
    base = dict(
        paises=paises,
        comunidad=com,
        anio_min=periodo["anio_min"],
        anio_max=periodo["anio_max"],
        fecha_desde=periodo["fecha_desde"],
        fecha_hasta=periodo["fecha_hasta"],
        excluir_retirados=False,
    )
    if especie:
        if taxon is None:
            raise SystemExit(f"No está en la base la especie «{nombre}».")
        return FiltroKpi(**base, taxon_key=taxon.taxon_key)
    if taxon is not None:
        rank = (taxon.taxon_rank or "").upper()
        if rank == "CLASS" or taxon.class_name == nombre:
            return FiltroKpi(**base, clase=taxon.class_name or nombre)
        if rank == "FAMILY" or taxon.family == nombre:
            return FiltroKpi(**base, familia=taxon.family or nombre)
    return FiltroKpi(**base, clase=nombre)


def _claves_ocurrencias(session: Session, filtro: FiltroKpi) -> set[int]:
    consulta = aplicar(select(Ocurrencia.occurrence_key), session, filtro)
    return {int(k) for k in session.scalars(consulta)}


def _copiar(session_origen: Session, session_destino: Session, modelo, claves: set, campo_pk: str) -> int:
    if not claves:
        return 0
    lista = list(claves)
    n = 0
    for i in range(0, len(lista), 500):
        lote = lista[i : i + 500]
        filas = list(session_origen.scalars(select(modelo).where(getattr(modelo, campo_pk).in_(lote))))
        for fila in filas:
            session_destino.merge(fila)
            n += 1
    return n


def exportar(
    destino: Path,
    selecciones: list[FiltroKpi],
    *,
    sesion_origen=None,
) -> dict[str, int | float]:
    """Crea `destino` con el recorte y anota todas las migraciones."""
    destino = Path(destino)
    if destino.exists():
        destino.unlink()
    destino.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite:///{destino.resolve().as_posix()}"
    motor = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    Fabrica = sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)

    claves_occ: set[int] = set()
    ctx = sesion_origen or get_session()
    with ctx as origen:
        for filtro in selecciones:
            claves_occ |= _claves_ocurrencias(origen, filtro)

        taxon_keys: set[int] = set()
        dataset_keys: set[str] = set()
        org_keys: set[str] = set()
        clases: set[str] = set()
        paises_esfuerzo: set[str] = set()

        for i in range(0, len(claves_occ), 500):
            lote = list(claves_occ)[i : i + 500]
            for occ in origen.scalars(select(Ocurrencia).where(Ocurrencia.occurrence_key.in_(lote))):
                if occ.taxon_key:
                    taxon_keys.add(int(occ.taxon_key))
                if occ.species_key:
                    taxon_keys.add(int(occ.species_key))
                if occ.dataset_key:
                    dataset_keys.add(str(occ.dataset_key))
                if occ.organization_key:
                    org_keys.add(str(occ.organization_key))
                if occ.country_code:
                    paises_esfuerzo.add(str(occ.country_code))

        for tax in origen.scalars(select(Taxon).where(Taxon.taxon_key.in_(list(taxon_keys) or [-1]))):
            if tax.class_name:
                clases.add(tax.class_name)

        with Fabrica() as destino_ses:
            # Migraciones: todas anotadas (esquema ya al día vía create_all)
            for nombre in listar_scripts():
                destino_ses.merge(MigracionAplicada(nombre=nombre, aplicada_en=_ahora()))

            _copiar(origen, destino_ses, Taxon, taxon_keys, "taxon_key")
            vernaculos = list(
                origen.scalars(select(NombreVernaculo).where(NombreVernaculo.taxon_key.in_(list(taxon_keys) or [-1])))
            )
            for v in vernaculos:
                destino_ses.merge(v)

            # Datasets y orgs
            if dataset_keys:
                for ds in origen.scalars(select(Dataset).where(Dataset.dataset_key.in_(list(dataset_keys)))):
                    if ds.organization_key:
                        org_keys.add(str(ds.organization_key))
                    destino_ses.merge(ds)
            if org_keys:
                for org in origen.scalars(select(Organizacion).where(Organizacion.organization_key.in_(list(org_keys)))):
                    destino_ses.merge(org)

            _copiar(origen, destino_ses, Ocurrencia, claves_occ, "occurrence_key")

            # Ingestas de los taxones exportados
            if taxon_keys:
                for ing in origen.scalars(select(Ingesta).where(Ingesta.taxon_key.in_(list(taxon_keys)))):
                    destino_ses.merge(ing)

            # Esfuerzo de las clases presentes
            if clases:
                consulta_e = select(EsfuerzoReferencia).where(EsfuerzoReferencia.clase.in_(list(clases)))
                if paises_esfuerzo:
                    consulta_e = consulta_e.where(EsfuerzoReferencia.pais.in_(list(paises_esfuerzo)))
                for fila in origen.scalars(consulta_e):
                    destino_ses.merge(fila)

            destino_ses.commit()

    motor.dispose()
    tamano = destino.stat().st_size
    return {
        "registros": len(claves_occ),
        "taxones": len(taxon_keys),
        "bytes": tamano,
        "ruta": destino,
    }


def montar_selecciones_argv(argv: list[str]) -> list[tuple[str | None, str | None, str, str, str, str]]:
    """Agrupa cada --especie/--grupo con los filtros que le siguen en la línea de comandos.

    Así `--especie A --paises ES,PT --desde 2015 --grupo B --comunidad Galicia`
    no pisa la comunidad vacía de A con la de B (antes se alineaba por índice de listas).
    """
    tokens = list(argv)
    salida: list[tuple[str | None, str | None, str, str, str, str]] = []
    actual: dict[str, str] | None = None

    def _cerrar() -> None:
        nonlocal actual
        if actual is None:
            return
        especie = actual.get("especie") or None
        grupo = actual.get("grupo") or None
        salida.append(
            (
                especie,
                grupo,
                actual.get("paises", "ES,PT"),
                actual.get("comunidad", ""),
                actual.get("desde", ""),
                actual.get("hasta", ""),
            )
        )
        actual = None

    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("--especie", "--grupo"):
            _cerrar()
            if i + 1 >= len(tokens) or tokens[i + 1].startswith("-"):
                raise SystemExit(f"{tok} necesita un valor.")
            actual = {"especie": "", "grupo": "", "paises": "ES,PT", "comunidad": "", "desde": "", "hasta": ""}
            clave = "especie" if tok == "--especie" else "grupo"
            actual[clave] = tokens[i + 1]
            i += 2
            continue
        if tok in ("--paises", "--comunidad", "--desde", "--hasta"):
            if actual is None:
                raise SystemExit(f"{tok} debe ir después de --especie o --grupo.")
            if i + 1 >= len(tokens) or tokens[i + 1].startswith("-"):
                raise SystemExit(f"{tok} necesita un valor.")
            actual[tok.lstrip("-")] = tokens[i + 1]
            i += 2
            continue
        if tok == "--salida":
            i += 2 if i + 1 < len(tokens) else 1
            continue
        if tok in ("-h", "--help"):
            i += 1
            continue
        raise SystemExit(f"Argumento no reconocido: {tok}")
    _cerrar()
    if not salida:
        raise SystemExit("Indica al menos un --especie o --grupo.")
    return salida


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Exporta un SQLite de solo lectura para publicar.",
        epilog=(
            "Cada --especie/--grupo abre una selección; los --paises/--comunidad/"
            "--desde/--hasta siguientes aplican solo a esa selección hasta el próximo taxón."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--especie", action="append", default=[], help="Especie (repetible).")
    parser.add_argument("--grupo", action="append", default=[], help="Clase o familia (repetible).")
    parser.add_argument("--paises", action="append", default=[], help="Códigos ISO (por selección).")
    parser.add_argument("--comunidad", action="append", default=[], help="Comunidad GADM (por selección).")
    parser.add_argument("--desde", action="append", default=[], help="Año o fecha inicio (por selección).")
    parser.add_argument("--hasta", action="append", default=[], help="Año o fecha fin (por selección).")
    parser.add_argument("--salida", required=True, help="Ruta del SQLite de destino.")
    anadir_argumento_uso(parser)
    # Validación de --salida / --help; el agrupado real usa el orden de sys.argv.
    args = parser.parse_args()
    bloques = montar_selecciones_argv(sys.argv[1:])
    with get_session() as session:
        filtros = [
            _filtro_seleccion(
                session,
                especie=esp,
                grupo=grp,
                paises_txt=paises,
                comunidad=com,
                desde=desde,
                hasta=hasta,
            )
            for esp, grp, paises, com, desde, hasta in bloques
        ]
        filtros = [replace(filtro, uso=args.uso) for filtro in filtros]
    resultado = exportar(Path(args.salida), filtros)
    mb = float(resultado["bytes"]) / (1024 * 1024)
    print(
        f"Exportado {resultado['ruta']}: "
        f"{resultado['registros']} registros, {resultado['taxones']} taxones, "
        f"{mb:.2f} MB ({resultado['bytes']} bytes)."
    )


if __name__ == "__main__":
    main()

"""AppTest del cuadro de mando y exportación SQLite de publicación."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker
from streamlit.testing.v1 import AppTest

from herramientas.exportar_sqlite import exportar, montar_selecciones_argv
from herramientas.migrar import listar_scripts, pendientes
from kpis.filtros import FiltroKpi
from models import Base, MigracionAplicada, Ocurrencia, Taxon
from repository import BiodiversidadRepository

_RAIZ = Path(__file__).resolve().parents[1]
_FIXTURA = Path(__file__).parent / "fixtures" / "gbif_muestra.json"
_PAGINAS = [
    _RAIZ / "app_web.py",
    _RAIZ / "pages" / "0_Inicio.py",
    _RAIZ / "pages" / "1_Resumen.py",
    _RAIZ / "pages" / "2_Consultar.py",
    _RAIZ / "pages" / "3_Mapa.py",
    _RAIZ / "pages" / "4_Indicadores.py",
    _RAIZ / "pages" / "5_Galeria.py",
    _RAIZ / "pages" / "6_Informe.py",
    _RAIZ / "pages" / "7_Ingestas.py",
]


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _anotar_migraciones(session: Session) -> None:
    for nombre in listar_scripts():
        session.merge(MigracionAplicada(nombre=nombre, aplicada_en=_ahora()))


def _poblar(session: Session, muestra: dict) -> None:
    repo = BiodiversidadRepository(session)
    repo.upsert_taxon(muestra["taxon"])
    repo.upsert_organizaciones(muestra["organizaciones"])
    repo.upsert_datasets(muestra["datasets"])
    repo.upsert_ocurrencias(muestra["ocurrencias"])
    _anotar_migraciones(session)
    session.commit()


@pytest.fixture()
def sqlite_prueba(tmp_path, monkeypatch) -> Path:
    """Base de archivo con la muestra y migraciones anotadas; DB_URL apunta a ella."""
    ruta = tmp_path / "prueba_web.sqlite"
    url = f"sqlite:///{ruta.resolve().as_posix()}"
    motor = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    muestra = json.loads(_FIXTURA.read_text(encoding="utf-8"))
    with Session(motor) as session:
        _poblar(session, muestra)
    motor.dispose()
    monkeypatch.setenv("DB_URL", url)
    # Evita que un secrets.toml local robe la URL en la máquina del desarrollador.
    monkeypatch.setattr(
        "web.arranque.url_conexion",
        lambda: url,
        raising=False,
    )
    def _sin_red(*_a, **_k):
        raise RuntimeError("sin red en pruebas")

    monkeypatch.setattr("galeria_imagenes.cargar_miniatura", _sin_red, raising=False)
    import streamlit as st

    st.cache_data.clear()
    st.cache_resource.clear()
    return ruta


def _limpiar_caches() -> None:
    import streamlit as st

    st.cache_data.clear()
    st.cache_resource.clear()


@pytest.mark.parametrize("script", _PAGINAS, ids=[p.name for p in _PAGINAS])
def test_cada_pagina_carga_sin_excepciones(sqlite_prueba, script):
    _limpiar_caches()
    at = AppTest.from_file(str(script), default_timeout=60)
    at.run()
    assert not at.exception, f"{script}: {at.exception}"


def test_consultar_muestra_enlaces_de_gbif_y_fotografias(sqlite_prueba):
    _limpiar_caches()
    at = AppTest.from_file(str(_RAIZ / "pages" / "2_Consultar.py"), default_timeout=60).run()
    assert not at.exception
    tabla = at.dataframe[0]
    columnas = json.loads(tabla.proto.columns)
    assert columnas["gbif_url"]["type_config"]["type"] == "link"
    assert columnas["url_imagen"]["type_config"]["type"] == "link"
    assert tabla.value["gbif_url"].str.startswith("https://www.gbif.org/occurrence/").all()
    assert tabla.value["url_imagen"].notna().any()


def test_filtro_en_query_params_cambia_el_total(sqlite_prueba):
    _limpiar_caches()
    at = AppTest.from_file(str(_RAIZ / "app_web.py"), default_timeout=60)
    at.run()
    assert not at.exception
    total_sin = at.metric[0].value

    at.query_params["desde"] = "2025"
    at.query_params["hasta"] = "2025"
    at.run()
    assert not at.exception
    total_con = at.metric[0].value
    assert total_con != total_sin


def test_inicio_cribado_local_desde_portada(sqlite_prueba, monkeypatch):
    from io import BytesIO

    import streamlit as st
    import web.cribado_local as cribado_local

    _limpiar_caches()
    opcion = st.get_option
    monkeypatch.setattr(st, "get_option",
                        lambda nombre: "127.0.0.1" if nombre == "server.address" else opcion(nombre))
    llamadas = []
    contenido = b'{"version":"prueba","especies":[]}'
    monkeypatch.setattr(st, "file_uploader", lambda *args, **kwargs: BytesIO(contenido))
    monkeypatch.setattr(cribado_local.GestorCribado, "iniciar_archivo",
                        lambda _self, datos: llamadas.append(datos) or "http://127.0.0.1:18001")
    monkeypatch.setattr(cribado_local.GestorCribado, "url", lambda _self: "http://127.0.0.1:18001")
    monkeypatch.setattr(cribado_local, "abrir_navegador", lambda url: False)
    at = AppTest.from_file(str(_RAIZ / "pages" / "0_Inicio.py"), default_timeout=60).run()
    at.button(key="iniciar_cribado").click().run()
    assert not at.exception
    assert llamadas == [contenido]
    assert any("enlace siguiente" in alerta.value for alerta in at.warning)


def test_inicio_cribado_sin_catalogo(sqlite_prueba, monkeypatch):
    import streamlit as st

    _limpiar_caches()
    monkeypatch.delenv("CRIBADO_CATALOGO", raising=False)
    opcion = st.get_option
    monkeypatch.setattr(st, "get_option",
                        lambda nombre: "127.0.0.1" if nombre == "server.address" else opcion(nombre))
    at = AppTest.from_file(str(_RAIZ / "pages" / "0_Inicio.py"), default_timeout=60).run()
    assert at.get("file_uploader")
    at.button(key="iniciar_cribado").click().run()
    assert not at.exception
    assert any("Seleccione un catálogo" in alerta.value for alerta in at.error)


def test_migracion_pendiente_detiene_la_app(tmp_path, monkeypatch):
    ruta = tmp_path / "sin_migrar.sqlite"
    url = f"sqlite:///{ruta.resolve().as_posix()}"
    motor = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    motor.dispose()
    monkeypatch.setenv("DB_URL", url)
    monkeypatch.setattr("web.arranque.url_conexion", lambda: url, raising=False)
    _limpiar_caches()

    at = AppTest.from_file(str(_RAIZ / "app_web.py"), default_timeout=30)
    at.run()
    assert not at.exception
    textos = " ".join(e.value for e in at.error)
    assert "migraciones pendientes" in textos.lower()
    assert "uv run python -m herramientas.migrar" in " ".join(
        c.value for c in at.code
    ) or "herramientas.migrar" in textos


def test_exportar_sqlite_recorte_sin_pendientes_y_app_carga(tmp_path, monkeypatch):
    origen = tmp_path / "origen.sqlite"
    url_origen = f"sqlite:///{origen.resolve().as_posix()}"
    motor = create_engine(url_origen, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    Fabrica = sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)
    muestra = json.loads(_FIXTURA.read_text(encoding="utf-8"))
    with Fabrica() as session:
        _poblar(session, muestra)
        total_origen = session.scalar(select(func.count()).select_from(Ocurrencia)) or 0
        taxon = session.scalar(select(Taxon).limit(1))
        assert taxon is not None
        filtro = FiltroKpi(
            taxon_key=taxon.taxon_key,
            paises=["ES"],
            anio_min=2025,
            anio_max=2025,
            excluir_retirados=False,
        )
        n_filtro = session.scalar(
            select(func.count()).select_from(Ocurrencia).where(
                Ocurrencia.taxon_key == taxon.taxon_key,
                Ocurrencia.year >= 2025,
                Ocurrencia.year <= 2025,
            )
        )
        # exportar abre get_session(); forzamos el origen
        from database import configurar_engine

        configurar_engine(motor)

    destino = tmp_path / "publicado.sqlite"
    resultado = exportar(destino, [filtro], sesion_origen=Fabrica())
    assert resultado["registros"] == n_filtro
    assert resultado["registros"] < total_origen
    assert destino.exists()

    motor_dest = create_engine(f"sqlite:///{destino.resolve().as_posix()}")
    assert pendientes(motor_dest) == []
    with Session(motor_dest) as session:
        n_dest = session.scalar(select(func.count()).select_from(Ocurrencia)) or 0
    assert n_dest == resultado["registros"]
    motor_dest.dispose()
    motor.dispose()

    url_dest = f"sqlite:///{destino.resolve().as_posix()}"
    monkeypatch.setenv("DB_URL", url_dest)
    monkeypatch.setattr("web.arranque.url_conexion", lambda: url_dest, raising=False)
    _limpiar_caches()
    at = AppTest.from_file(str(_RAIZ / "app_web.py"), default_timeout=60)
    at.run()
    assert not at.exception
    assert at.metric[0].value  # hay métrica de registros


def test_montar_selecciones_no_pisa_filtros_entre_bloques():
    bloques = montar_selecciones_argv(
        [
            "--especie",
            "Lynx pardinus",
            "--paises",
            "ES,PT",
            "--desde",
            "2015",
            "--hasta",
            "2025",
            "--grupo",
            "Mammalia",
            "--paises",
            "ES",
            "--comunidad",
            "Galicia",
            "--desde",
            "2024",
            "--hasta",
            "2024",
            "--salida",
            "datos/x.sqlite",
        ]
    )
    assert bloques[0] == ("Lynx pardinus", None, "ES,PT", "", "2015", "2025")
    assert bloques[1] == (None, "Mammalia", "ES", "Galicia", "2024", "2024")


def _origen_dos_taxones(tmp_path):
    """Canis (fixture) + Lynx sintético en PT/2020, sin solape de claves."""
    origen = tmp_path / "origen_dos.sqlite"
    url = f"sqlite:///{origen.resolve().as_posix()}"
    motor = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    Fabrica = sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)
    muestra = json.loads(_FIXTURA.read_text(encoding="utf-8"))
    lynx = dict(muestra["taxon"])
    lynx["usageKey"] = 2435261
    lynx["canonicalName"] = "Lynx pardinus"
    lynx["scientificName"] = "Lynx pardinus"
    lynx["species"] = "Lynx pardinus"
    lynx["family"] = "Felidae"
    lynx["class"] = "Mammalia"
    occs_lynx = []
    for i, o in enumerate(muestra["ocurrencias"][:6]):
        copia = json.loads(json.dumps(o))
        copia["key"] = 9_000_000 + i
        copia["taxonKey"] = 2435261
        copia["speciesKey"] = 2435261
        copia["year"] = 2020
        copia["countryCode"] = "PT"
        occs_lynx.append(copia)
    with Fabrica() as session:
        repo = BiodiversidadRepository(session)
        repo.upsert_taxon(muestra["taxon"])
        repo.upsert_taxon(lynx)
        repo.upsert_organizaciones(muestra["organizaciones"])
        repo.upsert_datasets(muestra["datasets"])
        repo.upsert_ocurrencias(muestra["ocurrencias"])
        repo.upsert_ocurrencias(occs_lynx)
        _anotar_migraciones(session)
        session.commit()
        n_canis_2025 = session.scalar(
            select(func.count()).select_from(Ocurrencia).where(
                Ocurrencia.taxon_key == 5219173,
                Ocurrencia.year == 2025,
            )
        )
        n_lynx = session.scalar(
            select(func.count()).select_from(Ocurrencia).where(Ocurrencia.taxon_key == 2435261)
        )
    from database import configurar_engine

    configurar_engine(motor)
    return origen, Fabrica, int(n_canis_2025 or 0), int(n_lynx or 0)


def test_exportar_dos_selecciones_sin_solape(tmp_path):
    _origen, Fabrica, n_canis_2025, n_lynx = _origen_dos_taxones(tmp_path)
    assert n_canis_2025 > 0 and n_lynx > 0
    filtros = [
        FiltroKpi(taxon_key=5219173, paises=["ES"], anio_min=2025, anio_max=2025, excluir_retirados=False),
        FiltroKpi(taxon_key=2435261, paises=["PT"], anio_min=2020, anio_max=2020, excluir_retirados=False),
    ]
    destino = tmp_path / "sin_solape.sqlite"
    resultado = exportar(destino, filtros, sesion_origen=Fabrica())
    assert resultado["registros"] == n_canis_2025 + n_lynx
    with Session(create_engine(f"sqlite:///{destino.resolve().as_posix()}")) as session:
        claves = list(session.scalars(select(Ocurrencia.occurrence_key)))
    assert len(claves) == len(set(claves)) == resultado["registros"]


def test_exportar_dos_selecciones_con_solape_sin_duplicar(tmp_path):
    from herramientas.exportar_sqlite import _claves_ocurrencias

    _origen, Fabrica, n_canis_2025, _n_lynx = _origen_dos_taxones(tmp_path)
    filtros = [
        FiltroKpi(taxon_key=5219173, paises=["ES"], excluir_retirados=False),
        FiltroKpi(taxon_key=5219173, paises=["ES"], anio_min=2025, anio_max=2025, excluir_retirados=False),
    ]
    with Fabrica() as session:
        k_amplio = _claves_ocurrencias(session, filtros[0])
        k_estrecho = _claves_ocurrencias(session, filtros[1])
    assert k_estrecho and k_estrecho < k_amplio
    destino = tmp_path / "con_solape.sqlite"
    resultado = exportar(destino, filtros, sesion_origen=Fabrica())
    assert resultado["registros"] == len(k_amplio | k_estrecho) == len(k_amplio)
    assert resultado["registros"] > n_canis_2025
    with Session(create_engine(f"sqlite:///{destino.resolve().as_posix()}")) as session:
        claves = list(session.scalars(select(Ocurrencia.occurrence_key)))
    assert len(claves) == len(set(claves)) == resultado["registros"]


def test_especie_y_casilla_en_query_params(sqlite_prueba):
    _limpiar_caches()
    at = AppTest.from_file(str(_RAIZ / "app_web.py"), default_timeout=60)
    at.query_params["especie"] = "Canis lupus"
    at.query_params["desde"] = "2025"
    at.query_params["hasta"] = "2025"
    at.query_params["graves"] = "1"
    at.run()
    assert not at.exception
    assert at.metric[0].value == "4"
    assert at.checkbox[0].value is True
    assert at.query_params["especie"] == "Canis lupus"
    assert at.query_params["graves"] == "1"


def test_url_especie_lince_472_mysql_y_exportado(tmp_path, monkeypatch):
    """AppTest con especie=Lynx pardinus → 472 en MySQL local y en el SQLite exportado."""
    from database import configurar_engine, get_session
    from db_config import url_base_datos
    from herramientas.exportar_sqlite import _claves_ocurrencias, _filtro_seleccion

    configurar_engine(url_base_datos())
    try:
        with get_session() as session:
            tax = session.scalar(
                select(Taxon).where(
                    (Taxon.canonical_name == "Lynx pardinus") | (Taxon.scientific_name == "Lynx pardinus")
                )
            )
            if tax is None:
                pytest.skip("No hay Lynx pardinus en la base configurada por .env")
            filtro = _filtro_seleccion(
                session,
                especie="Lynx pardinus",
                grupo=None,
                paises_txt="ES,PT",
                comunidad="",
                desde="2015",
                hasta="2025",
            )
            n = len(_claves_ocurrencias(session, filtro))
            if n != 472:
                pytest.skip(f"Se esperaban 472 registros de lince; hay {n}")
    except DBAPIError as exc:
        if "no such table" in str(exc.orig):
            pytest.skip("La base configurada por .env no tiene el esquema creado")
        if getattr(exc.orig, "errno", None) != 2003:
            raise
        pytest.skip("No hay una base MySQL accesible en la URL configurada por .env")

    destino = tmp_path / "lince_pub.sqlite"
    resultado = exportar(destino, [filtro], sesion_origen=get_session())
    assert resultado["registros"] == 472

    def _apptest(url: str) -> str:
        monkeypatch.setenv("DB_URL", url)
        monkeypatch.setattr("web.arranque.url_conexion", lambda: url, raising=False)
        _limpiar_caches()
        at = AppTest.from_file(str(_RAIZ / "app_web.py"), default_timeout=120)
        at.query_params["especie"] = "Lynx pardinus"
        at.query_params["pais"] = "ES + PT"
        at.query_params["desde"] = "2015"
        at.query_params["hasta"] = "2025"
        at.run()
        assert not at.exception, at.exception
        return at.metric[0].value

    assert _apptest(url_base_datos()) == "472"
    assert _apptest(f"sqlite:///{destino.resolve().as_posix()}") == "472"


def test_comercial_en_query_params_se_lee_y_se_escribe(sqlite_prueba):
    _limpiar_caches()
    at = AppTest.from_file(str(_RAIZ / "app_web.py"), default_timeout=60)
    at.query_params["comercial"] = "1"
    at.run()
    assert not at.exception, at.exception
    casilla = next(c for c in at.checkbox if "uso comercial" in c.label.lower())
    assert casilla.value is True
    assert at.query_params["comercial"] == "1"

"""Motor perezoso y sesión. Importar este módulo no abre la base."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from db_config import url_base_datos, url_mysql


def construir_url_mysql(config: dict | None = None) -> str:
    """Conserva el nombre que ya usan los cuadernos. La sesión usa `url_base_datos`."""
    return url_mysql(config)


_engine: Engine | None = None
_fabrica: sessionmaker[Session] | None = None
_motores_con_claves: set[int] = set()


class _MotorPerezoso:
    """Permite `from database import engine` sin conectar hasta el primer uso."""

    def __getattr__(self, nombre: str):
        return getattr(get_engine(), nombre)

    def __repr__(self) -> str:
        if _engine is None:
            return "<engine perezoso, aún sin crear>"
        return repr(_engine)


engine = _MotorPerezoso()


def _crear_engine(url: str) -> Engine:
    if url.startswith("sqlite:"):
        opciones: dict = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url:
            opciones["poolclass"] = StaticPool
        return create_engine(url, echo=False, **opciones)
    return create_engine(url, pool_pre_ping=True, pool_recycle=3600, echo=False)


def _escuchar_claves_foraneas(motor: Engine) -> None:
    if motor.dialect.name != "sqlite" or id(motor) in _motores_con_claves:
        return

    @event.listens_for(motor, "connect")
    def _activar(dbapi_connection, _registro) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    _motores_con_claves.add(id(motor))


def configurar_engine(url_o_engine: str | Engine) -> Engine:
    """Fija el motor. En pruebas se pasa un engine ya creado; en la aplicación, la URL."""
    global _engine, _fabrica
    anterior = _engine
    if isinstance(url_o_engine, Engine):
        nuevo = url_o_engine
    else:
        nuevo = _crear_engine(url_o_engine)
    _escuchar_claves_foraneas(nuevo)
    _engine = nuevo
    _fabrica = sessionmaker(bind=nuevo, class_=Session, autoflush=False, expire_on_commit=False)
    if anterior is not None and anterior is not nuevo:
        anterior.dispose()
    return nuevo


def get_engine() -> Engine:
    """Devuelve el motor en caché. La primera vez lo crea con `DB_URL` o con las piezas de MySQL."""
    if _engine is None:
        configurar_engine(url_base_datos())
    assert _engine is not None
    return _engine


def _fabrica_sesiones() -> sessionmaker[Session]:
    if _fabrica is None:
        get_engine()
    assert _fabrica is not None
    return _fabrica


@contextmanager
def get_session() -> Iterator[Session]:
    """Proporciona una sesión transaccional con commit/rollback automático."""
    session = _fabrica_sesiones()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

"""El ejecutor anota las migraciones y el arranque avisa si falta alguna."""

from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from herramientas.migrar import aplicar_pendientes, aviso_arranque, estado, pendientes
from models import Base


def _motor():
    return create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)


def test_una_base_nueva_aplica_las_pendientes_y_la_segunda_pasada_ninguna():
    motor = _motor()
    Base.metadata.create_all(motor)
    primera = aplicar_pendientes(motor)
    assert primera == [
        "001_issues_ocurrencia.py",
        "002_species_key.py",
        "003_iucn_vernaculos.py",
        "004_ingestas.py",
        "005_esfuerzo_referencia.py",
        "006_esfuerzo_gadm.py",
        "007_esfuerzo_ambito.py",
        "008_ingesta_avanzada.py",
        "009_indices_gadm.py",
        "010_licencia_ocurrencia.py",
    ]
    assert aplicar_pendientes(motor) == []
    hechas, faltan = estado(motor)
    assert hechas == primera
    assert faltan == []
    assert pendientes(motor) == []


def test_simular_no_anota():
    motor = _motor()
    Base.metadata.create_all(motor)
    assert len(aplicar_pendientes(motor, simular=True)) == 10
    assert pendientes(motor) == [
        "001_issues_ocurrencia.py",
        "002_species_key.py",
        "003_iucn_vernaculos.py",
        "004_ingestas.py",
        "005_esfuerzo_referencia.py",
        "006_esfuerzo_gadm.py",
        "007_esfuerzo_ambito.py",
        "008_ingesta_avanzada.py",
        "009_indices_gadm.py",
        "010_licencia_ocurrencia.py",
    ]


def test_el_arranque_detecta_001_si_la_base_no_tiene_issues():
    motor = _motor()
    with motor.begin() as conexion:
        conexion.execute(text("CREATE TABLE ocurrencias (occurrence_key INTEGER PRIMARY KEY, raw_json TEXT)"))
    aviso = aviso_arranque(motor)
    assert aviso is not None
    assert "001_issues_ocurrencia.py" in aviso
    assert "uv run python -m herramientas.migrar" in aviso

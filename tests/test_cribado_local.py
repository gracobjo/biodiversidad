import json

import pytest

from web import cribado_local


class ProcesoSimulado:
    def __init__(self, argumentos, **opciones):
        self.argumentos = argumentos
        self.opciones = opciones
        self.returncode = None
        self.stdout = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 0

    def wait(self, timeout):
        return self.returncode


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    vite = tmp_path / "frontend" / "node_modules" / "vite" / "bin" / "vite.js"
    vite.parent.mkdir(parents=True)
    vite.write_text("", encoding="utf-8")
    catalogo = tmp_path / "catalogo.json"
    catalogo.write_text(json.dumps({"version": "prueba", "especies": []}), encoding="utf-8")
    procesos = []

    def popen(*args, **kwargs):
        proceso = ProcesoSimulado(*args, **kwargs)
        procesos.append(proceso)
        return proceso

    puertos = iter((18000, 18001))
    monkeypatch.setattr(cribado_local, "FRONTEND", tmp_path / "frontend")
    monkeypatch.setattr(cribado_local.shutil, "which", lambda _: "node")
    monkeypatch.setattr(cribado_local.subprocess, "Popen", popen)
    monkeypatch.setattr(cribado_local, "_puerto_libre", lambda: next(puertos))
    monkeypatch.setattr(cribado_local, "_esperar", lambda *args: None)
    return catalogo, procesos


def test_arranque_reutiliza_procesos_y_respeta_catalogo(entorno, tmp_path):
    catalogo, procesos = entorno
    gestor = cribado_local.GestorCribado()
    try:
        url = gestor.iniciar(str(catalogo))
        assert url == "http://127.0.0.1:18001"
        assert len(procesos) == 2
        assert procesos[1].opciones["env"]["API_PROXY_TARGET"] == "http://127.0.0.1:18000"
        assert gestor.iniciar(str(catalogo)) == url
        assert len(procesos) == 2
        otro = tmp_path / "otro.json"
        otro.write_text(catalogo.read_text(encoding="utf-8"), encoding="utf-8")
        with pytest.raises(cribado_local.ErrorArranque, match="Detenga"):
            gestor.iniciar(str(otro))
    finally:
        gestor.detener()
    assert all(proceso.poll() is not None for proceso in procesos)
    assert gestor.url() is None


def test_arranque_fallido_detiene_solo_sus_procesos(entorno, monkeypatch):
    catalogo, procesos = entorno
    def fallar(_url, _proceso, _validar):
        raise cribado_local.ErrorArranque("no disponible")
    monkeypatch.setattr(cribado_local, "_esperar", fallar)
    gestor = cribado_local.GestorCribado()
    with pytest.raises(cribado_local.ErrorArranque, match="no disponible"):
        gestor.iniciar(str(catalogo))
    assert len(procesos) == 1
    assert procesos[0].poll() is not None
    assert gestor.url() is None


def test_salida_de_un_proceso_detiene_el_otro(entorno):
    catalogo, procesos = entorno
    gestor = cribado_local.GestorCribado()
    gestor.iniciar(str(catalogo))
    procesos[1].returncode = 1
    assert gestor.url() is None
    assert procesos[0].poll() is not None


def test_archivo_seleccionado_se_conserva_y_limpia(entorno):
    catalogo, procesos = entorno
    contenido = catalogo.read_bytes()
    gestor = cribado_local.GestorCribado()
    try:
        url = gestor.iniciar_archivo(contenido)
        copia = cribado_local.Path(procesos[0].opciones["env"]["CRIBADO_CATALOGO"])
        assert copia.read_bytes() == contenido
        assert gestor.iniciar_archivo(contenido) == url
        assert len(procesos) == 2
        with pytest.raises(cribado_local.ErrorArranque, match="Detenga"):
            gestor.iniciar_archivo(b'{"version":"otro","especies":[]}')
        assert copia.read_bytes() == contenido
    finally:
        gestor.detener()
    assert not copia.exists()


@pytest.mark.parametrize("contenido", [
    b"no es JSON",
    b'{"version":"prueba","especies":[{"estatus":[{}]}]}',
])
def test_archivo_invalido_no_inicia_ni_deja_copia(entorno, tmp_path, monkeypatch, contenido):
    _catalogo, procesos = entorno
    monkeypatch.setattr(cribado_local.tempfile, "tempdir", str(tmp_path))
    gestor = cribado_local.GestorCribado()
    with pytest.raises(cribado_local.ErrorArranque, match="catálogo"):
        gestor.iniciar_archivo(contenido)
    assert not procesos
    assert not list(tmp_path.glob("cribado-catalogo-*"))


def test_catalogo_faltante_no_inicia_nada(tmp_path):
    gestor = cribado_local.GestorCribado()
    with pytest.raises(cribado_local.ErrorArranque, match="catálogo"):
        gestor.iniciar(str(tmp_path / "no-existe.json"))
    assert gestor.url() is None

"""Arranque local y controlado de los dos procesos del cribado."""

from __future__ import annotations

import atexit
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections import deque
from collections.abc import Callable
from pathlib import Path

from cribado.servicio import ErrorCribado, cargar_catalogo

RAIZ = Path(__file__).resolve().parents[2]
FRONTEND = RAIZ / "frontend"
_SIN_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class ErrorArranque(RuntimeError):
    """El cribado no se ha podido iniciar o abrir."""


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as servidor:
        servidor.bind(("127.0.0.1", 0))
        return int(servidor.getsockname()[1])


def _esperar(url: str, proceso: subprocess.Popen[str], validar: Callable[[bytes], bool], plazo: float = 25) -> None:
    limite = time.monotonic() + plazo
    ultimo_error = "sin respuesta"
    while time.monotonic() < limite:
        if proceso.poll() is not None:
            raise ErrorArranque(f"El proceso terminó con código {proceso.returncode}.")
        try:
            with _SIN_PROXY.open(url, timeout=1) as respuesta:
                contenido = respuesta.read()
                if validar(contenido):
                    return
                ultimo_error = "respuesta inesperada"
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            ultimo_error = str(error)
        time.sleep(0.2)
    raise ErrorArranque(f"El servicio no respondió en {plazo:g} s: {ultimo_error}")


def _es_api(datos: bytes) -> bool:
    try:
        return json.loads(datos).get("info", {}).get("title") == "Cribado ambiental preliminar"
    except (ValueError, AttributeError):
        return False


class GestorCribado:
    """Una instancia por proceso Streamlit; nunca controla procesos ajenos."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._procesos: list[subprocess.Popen[str]] = []
        self._salida: deque[str] = deque(maxlen=100)
        self._url: str | None = None
        self._catalogo: Path | None = None
        self._catalogo_temporal: tempfile.TemporaryDirectory[str] | None = None
        atexit.register(self.detener)

    def url(self) -> str | None:
        with self._lock:
            if self._procesos:
                if all(proceso.poll() is None for proceso in self._procesos):
                    return self._url
                self.detener()
            return None

    def iniciar(self, ruta: str) -> str:
        with self._lock:
            if not ruta.strip():
                raise ErrorArranque("Indique la ruta de un catálogo legal JSON.")
            try:
                catalogo = Path(ruta.strip()).expanduser().resolve()
                cargar_catalogo(catalogo)
            except (OSError, UnicodeError, ErrorCribado) as error:
                raise ErrorArranque(f"No se puede usar el catálogo: {error}") from error
            if self.url():
                if self._catalogo != catalogo:
                    raise ErrorArranque("Detenga el cribado antes de cambiar de catálogo.")
                assert self._url is not None
                return self._url

            self.detener()
            node = shutil.which("node")
            vite = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
            if not node:
                raise ErrorArranque("No se encuentra Node.js en PATH.")
            if not vite.is_file():
                raise ErrorArranque("Faltan dependencias del frontend. Ejecute npm ci en frontend.")

            try:
                puerto_api = _puerto_libre()
                puerto_web = _puerto_libre()
                while puerto_web == puerto_api:
                    puerto_web = _puerto_libre()
            except OSError as error:
                raise ErrorArranque(f"No se pudo reservar un puerto local: {error}") from error
            api_url = f"http://127.0.0.1:{puerto_api}"
            web_url = f"http://127.0.0.1:{puerto_web}"
            self._salida = deque(maxlen=100)
            entorno = os.environ.copy()
            entorno["CRIBADO_CATALOGO"] = str(catalogo)
            entorno["API_PROXY_TARGET"] = api_url
            creado = False
            try:
                api = subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", "cribado.api:app", "--app-dir", str(RAIZ / "src"),
                     "--host", "127.0.0.1", "--port", str(puerto_api)],
                    cwd=RAIZ, env=entorno, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                self._vigilar(api)
                _esperar(f"{api_url}/openapi.json", api, _es_api)
                frontend = subprocess.Popen(
                    [node, str(vite), "--host", "127.0.0.1", "--port", str(puerto_web), "--strictPort"],
                    cwd=FRONTEND, env=entorno, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                self._vigilar(frontend)
                _esperar(f"{web_url}/api/openapi.json", frontend, _es_api)
                _esperar(web_url, frontend, lambda contenido: b"Cribado ambiental" in contenido)
                self._url = web_url
                self._catalogo = catalogo
                creado = True
                return web_url
            except (OSError, ErrorArranque) as error:
                detalle = "".join(self._salida)[-3000:]
                raise ErrorArranque(f"No se pudo iniciar el cribado: {error}\n{detalle}") from error
            finally:
                if not creado:
                    self.detener()

    def iniciar_archivo(self, contenido: bytes) -> str:
        with self._lock:
            if self.url():
                try:
                    if self._catalogo_temporal and self._catalogo and self._catalogo.read_bytes() == contenido:
                        assert self._url is not None
                        return self._url
                except OSError as error:
                    raise ErrorArranque(f"No se puede leer el catálogo activo: {error}") from error
                raise ErrorArranque("Detenga el cribado antes de cambiar de catálogo.")

            temporal = None
            iniciado = False
            try:
                temporal = tempfile.TemporaryDirectory(prefix="cribado-catalogo-")
                catalogo = Path(temporal.name) / "catalogo.json"
                catalogo.write_bytes(contenido)
                url = self.iniciar(str(catalogo))
                self._catalogo_temporal = temporal
                iniciado = True
                return url
            except OSError as error:
                raise ErrorArranque(f"No se pudo guardar el catálogo seleccionado: {error}") from error
            finally:
                if temporal is not None and not iniciado:
                    temporal.cleanup()

    def _vigilar(self, proceso: subprocess.Popen[str]) -> None:
        self._procesos.append(proceso)
        if proceso.stdout is not None:
            salida = self._salida

            def leer() -> None:
                assert proceso.stdout is not None
                for linea in proceso.stdout:
                    salida.append(linea)
                proceso.stdout.close()

            threading.Thread(target=leer, daemon=True).start()

    def detener(self) -> None:
        with self._lock:
            for proceso in reversed(self._procesos):
                if proceso.poll() is None:
                    proceso.terminate()
                    try:
                        proceso.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proceso.kill()
                        proceso.wait(timeout=5)
            self._procesos.clear()
            self._url = None
            self._catalogo = None
            if self._catalogo_temporal is not None:
                self._catalogo_temporal.cleanup()
                self._catalogo_temporal = None


def abrir_navegador(url: str) -> bool:
    try:
        return webbrowser.open(url, new=2)
    except webbrowser.Error as error:
        raise OSError(str(error)) from error

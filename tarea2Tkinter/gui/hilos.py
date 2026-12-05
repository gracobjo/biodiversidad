"""Trabajo largo fuera del hilo de la ventana. El progreso vuelve por la cola.

Copia del módulo homónimo de la aplicación principal.
"""
from __future__ import annotations

import threading
from typing import Any, Callable


class TareaEnSegundoPlano:
    """Hilo demonio con un Event de cancelación.

    `publicar_progreso` no toca Tk: deja el cambio en la cola del contexto,
    y el hilo principal lo aplica al vaciarla.
    """

    def __init__(self, contexto: Any) -> None:
        self.contexto = contexto
        self.cancelacion = threading.Event()

    def iniciar(self, trabajo: Callable[..., None], *args: Any) -> None:
        """Arranca el hilo. El Event se limpia aquí, antes de que Cancelar se active."""
        self.cancelacion.clear()
        threading.Thread(target=trabajo, args=args, daemon=True).start()

    def publicar_progreso(
        self,
        valor: int,
        maximo: int,
        texto: str,
        aplicar: Callable[[int, int, str], None],
    ) -> None:
        self.contexto.en_principal(lambda: aplicar(valor, maximo, texto))

    def cancelada(self) -> bool:
        return self.cancelacion.is_set()

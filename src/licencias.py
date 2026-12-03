"""Licencia normalizada de cada ocurrencia. El texto original se queda en raw_json."""

from __future__ import annotations

from typing import Any

CODIGOS = ("CC0", "CC-BY", "CC-BY-NC", "OTRA", "DESCONOCIDA")
COMERCIALES = frozenset({"CC0", "CC-BY"})
USOS = ("todo", "comercial")

_DESCONOCIDAS = frozenset({"", "unspecified", "unsupported", "none", "null", "nan"})
_AYUDA_USO = (
    "Deja solo CC0 y CC BY. Excluye CC BY-NC, otras licencias y las desconocidas: "
    "lo que no se puede comprobar no se trata como uso comercial."
)


def anadir_argumento_uso(parser) -> None:
    parser.add_argument(
        "--uso",
        default="todo",
        choices=USOS,
        help="todo no recorta; comercial deja solo CC0 y CC BY.",
    )


def normalizar_licencia(valor: Any) -> str:
    """Una de CC0, CC-BY, CC-BY-NC, OTRA o DESCONOCIDA. No lanza excepción."""
    try:
        if valor is None:
            return "DESCONOCIDA"
        if isinstance(valor, (bytes, bytearray)):
            valor = valor.decode("utf-8", "replace")
        texto = str(valor).strip()
        if texto.lower() in _DESCONOCIDAS:
            return "DESCONOCIDA"
        bajo = texto.lower()
        plano = bajo.replace("_", "-").replace(" ", "")
        junto = plano.replace("-", "")
        if "publicdomain" in plano or "cc0" in junto or "/zero/" in bajo or "cc-zero" in plano:
            return "CC0"
        if any(
            marca in plano
            for marca in ("by-nc-nd", "by-nc-sa", "by-nd", "by-sa")
        ) or any(marca in junto for marca in ("byncnd", "byncsa", "bynd", "bysa")):
            return "OTRA"
        if "copyright" in plano or "allrightsreserved" in junto or "todoslosderechos" in junto:
            return "OTRA"
        if "by-nc" in plano or "bync" in junto or "/licenses/by-nc" in bajo:
            return "CC-BY-NC"
        if (
            "cc-by" in plano
            or "ccby" in junto
            or "/licenses/by/" in bajo
            or ( "creativecommons.org" in bajo and "/by/" in bajo )
        ):
            return "CC-BY"
        return "OTRA"
    except Exception:
        return "DESCONOCIDA"


def licencia_de_raw(raw: dict[str, Any] | None) -> str:
    """Lee license o licence del JSON de GBIF y lo normaliza."""
    if not isinstance(raw, dict):
        return "DESCONOCIDA"
    bruto = raw.get("license")
    if bruto in (None, ""):
        bruto = raw.get("licence")
    return normalizar_licencia(bruto)


def texto_excluidos(nc: int, desconocida: int, otra: int) -> str:
    total = nc + desconocida + otra
    return (
        f"Excluidos por licencia: {total} "
        f"(CC BY-NC: {nc}, desconocida: {desconocida}, otra: {otra})"
    )


def ayuda_uso() -> str:
    return _AYUDA_USO

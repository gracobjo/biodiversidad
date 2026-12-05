"""Validación compartida de reglas explícitas de taxones superiores."""

import re


_GENERO = r"[A-Z][A-Za-zÀ-ÖØ-öø-ÿ-]*"
_EPITETO = r"[a-zà-öø-ÿ][a-zà-öø-ÿ-]*"


def validar_reglas_superior(fila):
    for campo, patron in (("excepciones", rf"{_GENERO} {_EPITETO}"),
                          ("especies_incluidas", rf"{_GENERO} {_EPITETO}"),
                          ("generos_incluidos", _GENERO)):
        valores = fila.get(campo, [])
        if (not isinstance(valores, list)
                or not all(isinstance(v, str) and re.fullmatch(patron, v) for v in valores)):
            raise ValueError(f"{campo} debe contener nombres científicos válidos.")
        if len({v.casefold() for v in valores}) != len(valores):
            raise ValueError(f"{campo} contiene nombres duplicados.")
    for campo in ("requiere_lista_manual", "requiere_revision_manual"):
        if campo in fila and not isinstance(fila[campo], bool):
            raise ValueError(f"{campo} debe ser booleano.")
    if fila.get("motivo_revision") is not None and not isinstance(fila["motivo_revision"], str):
        raise ValueError("motivo_revision debe ser texto.")

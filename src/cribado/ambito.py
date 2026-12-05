"""Normalización territorial orientativa para el catálogo preliminar."""

import math
import re
import unicodedata


REGIONES = frozenset({"CANARIAS", "BALEARES", "PENINSULA", "CEUTA", "MELILLA"})

_AMBITOS = {
    "canarias": (["CANARIAS"], []),
    "baleares": (["BALEARES"], []),
    "canarias y baleares": (["CANARIAS", "BALEARES"], []),
    "canarias y todo el archipielago balear": (["CANARIAS", "BALEARES"], []),
    "excepto canarias": ([], ["CANARIAS"]),
    "excepto canarias y baleares": ([], ["CANARIAS", "BALEARES"]),
    "peninsula iberica y baleares": (["PENINSULA", "BALEARES"], []),
    "peninsula": (["PENINSULA"], []),
    "peninsula y baleares": (["PENINSULA", "BALEARES"], []),
    "peninsula, ceuta y melilla": (["PENINSULA", "CEUTA", "MELILLA"], []),
}

# Rectángulos orientativos en grados WGS84: oeste, sur, este, norte.
# Incluyen mar y territorios vecinos; no son límites administrativos.
_CAJAS = (
    ("CANARIAS", (-18.25, 27.5, -13.25, 29.5)),
    ("BALEARES", (1.0, 38.5, 4.4, 40.2)),
    ("CEUTA", (-5.37, 35.85, -5.27, 35.92)),
    ("MELILLA", (-3.00, 35.25, -2.91, 35.32)),
    ("PENINSULA", (-9.6, 36.0, 3.4, 44.1)),
)


def normalizar_ambito(texto: str) -> dict[str, list[str]] | None:
    """Reconoce únicamente descripciones territoriales completas y conocidas."""
    texto = unicodedata.normalize("NFKD", texto.casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"\s+", " ", texto).strip().rstrip(".")
    regiones = _AMBITOS.get(texto)
    if regiones is None:
        return None
    incluye, excluye = regiones
    return {"incluye": incluye.copy(), "excluye": excluye.copy()}


def region_de_punto(lon: float, lat: float) -> str | None:
    """Región aproximada por caja, o None cuando ninguna caja contiene el punto."""
    if not math.isfinite(lon) or not math.isfinite(lat):
        raise ValueError("Las coordenadas deben ser números finitos.")
    for region, (oeste, sur, este, norte) in _CAJAS:
        if oeste <= lon <= este and sur <= lat <= norte:
            return region
    return None

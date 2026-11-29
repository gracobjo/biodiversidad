"""EOO, AOO y cuadrícula de 10 km. No abre la base de datos.

Las áreas se miden en ETRS89-LAEA Europa (EPSG:3035), de áreas iguales,
también en Canarias. Si algún punto cae fuera de ese ámbito, todo el
conjunto se proyecta en una LAEA centrada en su centroide, para no mezclar
dos sistemas en la misma envolvente.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from pyproj import Transformer
from shapely.geometry import MultiPoint

# Oeste hasta El Hierro y sur hasta Canarias. Azores queda fuera: 3035 se deforma allí.
_OESTE = -19.5
_ESTE = 45.0
_SUR = 27.0
_NORTE = 72.0
_LADO_10 = 10_000
_LADO_2 = 2_000
_A_3035 = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)
_DESDE_3035 = Transformer.from_crs("EPSG:3035", "EPSG:4326", always_xy=True)

NOTA_UICN = "Aproximación con datos de presencia, no una evaluación oficial."
NOTA_MAR = "El EOO incluye mar: el filtro mezcla península e islas."
# Criterio B de la UICN: EOO y AOO por debajo de estos km².
UMBRALES_B = (("CR", 100.0, 10.0), ("EN", 5_000.0, 500.0), ("VU", 20_000.0, 2_000.0))


def max_incertidumbre_m() -> float:
    """Umbral del AOO, en metros. ESPACIAL_MAX_INCERTIDUMBRE_M, o 2.000."""
    return _umbral_metros("ESPACIAL_MAX_INCERTIDUMBRE_M", 2000.0)


def max_incertidumbre_10km_m() -> float:
    """Umbral del EOO y de las celdas de 10 km. ESPACIAL_MAX_INCERTIDUMBRE_10KM_M, o 5.000."""
    return _umbral_metros("ESPACIAL_MAX_INCERTIDUMBRE_10KM_M", 5000.0)


def _umbral_metros(nombre: str, defecto: float) -> float:
    texto = os.getenv(nombre, "").strip()
    if texto.replace(".", "", 1).isdigit():
        valor = float(texto)
        if valor > 0:
            return valor
    return defecto


def en_ambito_europa(lat: float, lon: float) -> bool:
    """Europa continental y Canarias, donde EPSG:3035 sigue siendo útil."""
    return _OESTE <= lon <= _ESTE and _SUR <= lat <= _NORTE


def proyectar(lat: float, lon: float) -> tuple[float, float]:
    """(x, y) en metros. En Europa, EPSG:3035; fuera, una LAEA en el propio punto."""
    if en_ambito_europa(lat, lon):
        x, y = _A_3035.transform(lon, lat)
        return float(x), float(y)
    x, y = _laea(lat, lon).transform(lon, lat)
    return float(x), float(y)


def celda_10km(x: float, y: float) -> str:
    """Código de la cuadrícula de 10 km de la Agencia Europea de Medio Ambiente."""
    return f"10kmE{int(x // _LADO_10)}N{int(y // _LADO_10)}"


def celda_2km(x: float, y: float) -> str:
    """La misma rejilla, con celdas de 2 km. El AOO cuenta cada una como 4 km²."""
    return f"2kmE{int(x // _LADO_2)}N{int(y // _LADO_2)}"


def eoo_km2(puntos: list[tuple[float, float]]) -> float | None:
    """Área de la envolvente convexa, en km². None si no hay tres puntos no colineales."""
    proyectados = _proyectar_conjunto(puntos)
    if len(proyectados) < 3:
        return None
    hull = MultiPoint(proyectados).convex_hull
    if hull.geom_type != "Polygon" or hull.area < 1.0:
        return None
    return float(hull.area) / 1_000_000.0


def aoo_km2(puntos: list[tuple[float, float]]) -> float:
    """Celdas de 2×2 km ocupadas, por 4 km². Una celda repetida cuenta una vez."""
    return float(len(celdas(puntos, 2)) * 4)


def celdas(puntos: list[tuple[float, float]], lado_km: int = 10) -> set[str]:
    """Códigos de celda ocupados. lado_km es 10 o 2."""
    funcion = celda_10km if lado_km == 10 else celda_2km
    return {funcion(x, y) for x, y in _proyectar_conjunto(puntos)}


def anillo_celda(codigo: str) -> list[tuple[float, float]] | None:
    """Contorno de una celda de 10 km en grados (lon, lat), listo para GeoJSON."""
    if not codigo.startswith("10kmE") or "N" not in codigo[5:]:
        return None
    cuerpo = codigo[5:]
    este, norte = cuerpo.split("N", 1)
    try:
        indice_x = int(este)
        indice_y = int(norte)
    except ValueError:
        return None
    x0 = indice_x * _LADO_10
    y0 = indice_y * _LADO_10
    esquinas = ((x0, y0), (x0 + _LADO_10, y0), (x0 + _LADO_10, y0 + _LADO_10), (x0, y0 + _LADO_10), (x0, y0))
    anillo = []
    for x, y in esquinas:
        lon, lat = _DESDE_3035.transform(x, y)
        anillo.append((float(lon), float(lat)))
    return anillo


def mezcla_peninsula_e_islas(puntos: list[tuple[float, float]]) -> bool:
    """True si la envolvente tendría que cruzar mar entre la península y alguna isla."""
    regiones = {_region(lat, lon) for lat, lon in puntos}
    regiones.discard("otro")
    return len(regiones) >= 2


def categoria_criterio_b(eoo: float | None, aoo: float | None) -> str | None:
    """La categoría más alta que cruzan el EOO o el AOO. None si no hay áreas."""
    if eoo is None and aoo is None:
        return None
    for codigo, tope_eoo, tope_aoo in UMBRALES_B:
        if (eoo is not None and eoo < tope_eoo) or (aoo is not None and aoo < tope_aoo):
            return codigo
    return "por encima de VU"


def variacion_pct(antes: float | None, despues: float | None) -> float | None:
    """Variación de antes a después, en %. None si el punto de partida es cero o falta."""
    if antes is None or despues is None or antes == 0:
        return None
    return (despues - antes) / antes * 100.0


@dataclass(frozen=True)
class CeldaResumen:
    codigo: str
    registros: int
    especies: tuple[str, ...]
    frecuentes: tuple[tuple[str, int], ...]


def resumir_celdas(puntos: list[tuple[float, float, str]]) -> list[CeldaResumen]:
    """Agrupa (lat, lon, especie) en celdas de 10 km, con las tres especies más frecuentes."""
    grupos: dict[str, list[str]] = {}
    for lat, lon, especie in puntos:
        x, y = proyectar(lat, lon)
        grupos.setdefault(celda_10km(x, y), []).append(especie)
    resumen = []
    for codigo, especies in grupos.items():
        cuentas: dict[str, int] = {}
        for nombre in especies:
            cuentas[nombre] = cuentas.get(nombre, 0) + 1
        frecuentes = tuple(sorted(cuentas.items(), key=lambda par: (-par[1], par[0]))[:3])
        resumen.append(CeldaResumen(codigo, len(especies), tuple(sorted(cuentas)), frecuentes))
    resumen.sort(key=lambda celda: (-celda.registros, celda.codigo))
    return resumen


def geojson_celdas(celdas_resumen: list[CeldaResumen]) -> dict:
    """FeatureCollection en EPSG:4326. Cada polígono es la celda de 10 km."""
    features = []
    for celda in celdas_resumen:
        anillo = anillo_celda(celda.codigo)
        if anillo is None:
            continue
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "codigo": celda.codigo,
                    "registros": celda.registros,
                    "especies": len(celda.especies),
                    "nombres": list(celda.especies),
                },
                "geometry": {"type": "Polygon", "coordinates": [anillo]},
            }
        )
    return {"type": "FeatureCollection", "features": features}


def _proyectar_conjunto(puntos: list[tuple[float, float]]) -> list[tuple[float, float]]:
    validos = [(float(lat), float(lon)) for lat, lon in puntos if lat is not None and lon is not None]
    if not validos:
        return []
    transformador = _transformador(validos)
    salida = []
    for lat, lon in validos:
        x, y = transformador.transform(lon, lat)
        salida.append((float(x), float(y)))
    return salida


def _transformador(puntos: list[tuple[float, float]]) -> Transformer:
    if all(en_ambito_europa(lat, lon) for lat, lon in puntos):
        return _A_3035
    latitud = sum(lat for lat, _lon in puntos) / len(puntos)
    longitud = sum(lon for _lat, lon in puntos) / len(puntos)
    return _laea(latitud, longitud)


def _laea(latitud: float, longitud: float) -> Transformer:
    destino = (
        f"+proj=laea +lat_0={latitud} +lon_0={longitud} +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
    )
    return Transformer.from_crs("EPSG:4326", destino, always_xy=True)


def _region(lat: float, lon: float) -> str:
    if lat < 30 and lon < -12:
        return "canarias"
    if 38.6 <= lat <= 40.2 and 1.1 <= lon <= 4.4:
        return "baleares"
    if lon < -24:
        return "azores"
    if 32.0 <= lat <= 33.5 and -17.5 <= lon <= -16.0:
        return "madeira"
    if 35.5 <= lat <= 44.0 and -10.0 <= lon <= 4.5:
        return "peninsula"
    return "otro"


# El polígono se usa al dibujar el EOO: las esquinas proyectadas vuelven a grados.
def anillo_eoo(puntos: list[tuple[float, float]]) -> list[tuple[float, float]] | None:
    """Contorno de la envolvente en (lon, lat). None si no hay polígono."""
    validos = [(float(lat), float(lon)) for lat, lon in puntos if lat is not None and lon is not None]
    proyectados = _proyectar_conjunto(validos)
    if len(proyectados) < 3:
        return None
    hull = MultiPoint(proyectados).convex_hull
    if hull.geom_type != "Polygon":
        return None
    transformador = _inverso(_transformador(validos))
    anillo = []
    for x, y in hull.exterior.coords:
        lon, lat = transformador.transform(x, y)
        anillo.append((float(lon), float(lat)))
    return anillo


def _inverso(transformador: Transformer) -> Transformer:
    if transformador is _A_3035:
        return _DESDE_3035
    return Transformer.from_crs(transformador.target_crs, "EPSG:4326", always_xy=True)

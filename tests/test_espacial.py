"""Proyección, cuadrícula, EOO y AOO, sin base de datos."""

from __future__ import annotations

from pyproj import Transformer

from espacial import aoo_km2, celda_10km, celda_2km, eoo_km2, proyectar


def test_un_cuadrado_de_10_km_mide_100():
    directo = Transformer.from_crs("EPSG:3035", "EPSG:4326", always_xy=True)
    x0, y0 = 3_200_000.0, 2_200_000.0
    lado = 10_000.0
    esquinas = []
    for x, y in ((x0, y0), (x0 + lado, y0), (x0 + lado, y0 + lado), (x0, y0 + lado)):
        lon, lat = directo.transform(x, y)
        esquinas.append((lat, lon))
    area = eoo_km2(esquinas)
    assert area is not None
    assert abs(area - 100.0) / 100.0 < 0.01


def test_los_codigos_de_celda_coinciden_con_pyproj():
    a_3035 = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)
    for lat, lon in ((40.4168, -3.7038), (42.8782, -8.5448), (28.1235, -15.4363)):
        x, y = a_3035.transform(lon, lat)
        obtenido = proyectar(lat, lon)
        assert abs(obtenido[0] - x) < 0.01
        assert abs(obtenido[1] - y) < 0.01
        assert celda_10km(*obtenido) == f"10kmE{int(x // 10000)}N{int(y // 10000)}"
        assert celda_2km(*obtenido) == f"2kmE{int(x // 2000)}N{int(y // 2000)}"


def test_varios_puntos_en_la_misma_celda_cuentan_una_vez():
    lat, lon = 40.4168, -3.7038
    puntos = [(lat, lon), (lat + 0.001, lon + 0.001), (lat - 0.001, lon)]
    assert len({celda_2km(*proyectar(a, b)) for a, b in puntos}) == 1
    assert aoo_km2(puntos) == 4.0


def test_sin_tres_puntos_no_colineales_no_hay_eoo():
    assert eoo_km2([(40.4, -3.7), (40.5, -3.6)]) is None
    directo = Transformer.from_crs("EPSG:3035", "EPSG:4326", always_xy=True)
    linea = []
    for paso in (0, 5_000, 12_000):
        lon, lat = directo.transform(3_200_000.0 + paso, 2_200_000.0)
        linea.append((lat, lon))
    assert eoo_km2(linea) is None


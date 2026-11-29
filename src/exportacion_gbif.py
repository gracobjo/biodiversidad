"""Exporta el resultado visible de la interfaz a CSV, JSON o un mapa HTML."""

import json
import math
from html import escape
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_SALIDAS = RAIZ / "salidas_gbif_multiespecie"
MAX_PUNTOS_MAPA = 2500


def con_especie(df: pd.DataFrame, especie: str) -> pd.DataFrame:
    """Deja la especie en la primera columna para que se vea al abrir el fichero."""
    nombre = especie.strip()
    salida = df.copy()
    if "especie" in salida.columns:
        salida = salida.drop(columns=["especie"])
    salida.insert(0, "especie", nombre)
    return salida


def exportar_csv(df: pd.DataFrame, ruta: Path, especie: str | None = None) -> Path:
    destino = Path(ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tabla = con_especie(df, especie) if especie else df
    tabla.to_csv(destino, index=False, encoding="utf-8-sig")
    return destino


def exportar_json(df: pd.DataFrame, ruta: Path, especie: str | None = None) -> Path:
    destino = Path(ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tabla = con_especie(df, especie) if especie else df
    registros = json.loads(tabla.to_json(orient="records", force_ascii=False))
    if especie:
        payload = {"especie": especie.strip(), "registros": registros}
    else:
        payload = registros
    destino.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return destino


def construir_mapa_folium(df: pd.DataFrame, especie: str | None = None):
    """Construye el mapa Folium de la Fase 6 (puntos, atípicos, calor, EOO, celdas)."""
    if "decimalLatitude" not in df.columns or "decimalLongitude" not in df.columns:
        raise ValueError("Esta tabla no tiene coordenadas. Consulta ocurrencias antes de generar el mapa.")

    import folium
    from folium.plugins import MarkerCluster

    trabajo = df.copy()
    trabajo["decimalLatitude"] = pd.to_numeric(trabajo["decimalLatitude"], errors="coerce")
    trabajo["decimalLongitude"] = pd.to_numeric(trabajo["decimalLongitude"], errors="coerce")
    trabajo = trabajo.dropna(subset=["decimalLatitude", "decimalLongitude"])
    if trabajo.empty:
        raise ValueError("Ninguna fila de la tabla tiene coordenadas válidas.")

    completos = trabajo
    recortado = False
    if len(trabajo) > MAX_PUNTOS_MAPA:
        trabajo = trabajo.head(MAX_PUNTOS_MAPA)
        recortado = True

    centro_lat = float(trabajo["decimalLatitude"].mean())
    centro_lon = float(trabajo["decimalLongitude"].mean())
    mapa = folium.Map(location=[centro_lat, centro_lon], zoom_start=6, tiles="OpenStreetMap")
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri World Imagery",
        name="Satélite (Esri)",
        overlay=False,
        control=True,
    ).add_to(mapa)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
        attr="Esri World Street Map",
        name="Callejero (Esri)",
        overlay=False,
        control=True,
    ).add_to(mapa)

    nombre_especie = (especie or "").strip()
    cluster = MarkerCluster(name=nombre_especie or "Ocurrencias").add_to(mapa)
    if nombre_especie:
        from branca.element import Element

        mapa.get_root().html.add_child(
            Element(
                "<div style='position:fixed;top:12px;left:54px;z-index:9999;"
                "background:#ffffff;padding:8px 14px;border-radius:8px;"
                "font-family:Segoe UI,Arial,sans-serif;"
                "box-shadow:0 1px 4px rgba(0,0,0,.28);'>"
                f"<div style='font-size:16px;font-weight:600'>{escape(nombre_especie)}</div>"
                "<div style='font-size:12px;color:#333'>Ocurrencias GBIF con coordenadas</div>"
                "</div>"
            )
        )
    capa_atipicos = folium.FeatureGroup(name="Coordenadas atípicas", show=True)
    hay_atipicos = False
    for _, fila in trabajo.iterrows():
        url_img = _texto(fila, "url_imagen", "")
        tiene_imagen = isinstance(url_img, str) and url_img.startswith("http")
        bloque_imagen = ""
        if tiene_imagen:
            href = escape(url_img, quote=True)
            bloque_imagen = (
                "<div style='margin:6px 0;'>"
                f"<a href='{href}' target='_blank' rel='noopener noreferrer'>"
                f"<img src='{href}' alt='Foto' "
                "style='width:220px; max-height:150px; object-fit:cover; border-radius:4px; display:block;'>"
                "Ver imagen original</a></div>"
            )
        ficha = _texto(fila, "gbif_url", "")
        enlace_gbif = ""
        if isinstance(ficha, str) and ficha.startswith("http"):
            enlace_gbif = (
                f"<a href='{escape(ficha, quote=True)}' target='_blank' rel='noopener noreferrer'>"
                "Ver ficha en GBIF</a>"
            )
        popup_html = (
            "<div style='font-family: Segoe UI, Arial, sans-serif; font-size: 12px;'>"
            f"<b>{escape(_titulo_punto(fila))}</b><br>"
            f"{_linea_uicn(fila)}"
            f"País: {escape(str(_texto(fila, 'countryCode')))} | Año: {escape(str(_texto(fila, 'year')))}<br>"
            f"Región: {escape(str(_texto(fila, 'comunidad_gadm')))}<br>"
            f"Evidencia: {escape(str(_texto(fila, 'basisOfRecord')))}<br>"
            f"{bloque_imagen}{enlace_gbif}</div>"
        )
        if _es_atipico(fila):
            marcador = folium.CircleMarker(
                location=[float(fila["decimalLatitude"]), float(fila["decimalLongitude"])],
                radius=8,
                color="#ee9b00",
                fill=True,
                fill_color="#ee9b00",
                fill_opacity=0.9,
                popup=folium.Popup(popup_html + "<div>Coordenada atípica</div>", max_width=280),
            )
            marcador.add_to(capa_atipicos)
            hay_atipicos = True
        else:
            folium.CircleMarker(
                location=[float(fila["decimalLatitude"]), float(fila["decimalLongitude"])],
                radius=6 if tiene_imagen else 5,
                color="#9b2226" if tiene_imagen else "#1b4332",
                fill=True,
                fill_color="#e63946" if tiene_imagen else "#2d6a4f",
                fill_opacity=0.85,
                popup=folium.Popup(popup_html, max_width=280),
            ).add_to(cluster)

    if hay_atipicos:
        capa_atipicos.add_to(mapa)
    _capas_analisis(mapa, completos)
    folium.LayerControl(collapsed=False).add_to(mapa)
    from mapa_enlaces import activar_enlaces_externos

    activar_enlaces_externos(mapa)
    return mapa, len(trabajo), recortado


def exportar_mapa_html(df: pd.DataFrame, ruta: Path, especie: str | None = None) -> tuple[Path, int, bool]:
    """Guarda un mapa Folium. Devuelve la ruta y cuántos puntos ha pintado."""
    mapa, pintados, recortado = construir_mapa_folium(df, especie=especie)
    destino = Path(ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    mapa.save(str(destino))
    return destino, pintados, recortado


def _entra_en_celda_10km(fila) -> bool:
    """El EOO y las celdas de 10 km dejan fuera la incertidumbre por encima de 5.000 m."""
    from espacial import max_incertidumbre_10km_m

    valor = _numero_fila(fila, "coordinateUncertaintyInMeters")
    if valor is None:
        valor = _numero_fila(fila, "coordinate_uncertainty_m")
    if valor is None:
        return True
    return valor <= max_incertidumbre_10km_m()


def _numero_fila(fila, columna: str) -> float | None:
    if isinstance(fila, pd.Series):
        if columna not in fila.index:
            return None
        valor = fila[columna]
    elif hasattr(fila, columna):
        valor = getattr(fila, columna)
    else:
        return None
    if valor is None:
        return None
    try:
        if pd.isna(valor):
            return None
    except TypeError:
        pass
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _titulo_punto(fila) -> str:
    if isinstance(fila, pd.Series):
        cientifico = str(_texto(fila, "scientificName"))
        comun = _texto(fila, "nombre_comun", "")
    else:
        cientifico = str(getattr(fila, "scientificName", "N/D") or "N/D")
        comun = getattr(fila, "nombre_comun", "") or ""
    if isinstance(comun, str) and comun.strip() and comun not in {"N/D", "None"}:
        return f"{cientifico} — {comun.strip()}"
    return cientifico


def _capas_analisis(mapa, tabla: pd.DataFrame) -> None:
    """Calor, envolvente y celdas de 10 km, con todas las coordenadas de la tabla."""
    import folium
    from folium.plugins import HeatMap

    from espacial import anillo_celda, anillo_eoo, resumir_celdas

    puntos = [
        (float(fila.decimalLatitude), float(fila.decimalLongitude), _titulo_punto(fila))
        for fila in tabla.itertuples(index=False)
    ]
    if not puntos:
        return
    calor = folium.FeatureGroup(name="Mapa de calor", show=False)
    HeatMap([[lat, lon] for lat, lon, _nombre in puntos], radius=16, blur=12).add_to(calor)
    calor.add_to(mapa)

    precisos = [
        (float(fila.decimalLatitude), float(fila.decimalLongitude), _titulo_punto(fila))
        for fila in tabla.itertuples(index=False)
        if _entra_en_celda_10km(fila)
    ]
    por_especie: dict[str, list[tuple[float, float]]] = {}
    for lat, lon, nombre in precisos:
        por_especie.setdefault(nombre, []).append((lat, lon))
    if len(por_especie) <= 12:
        capa_eoo = folium.FeatureGroup(name="EOO", show=True)
        hay_eoo = False
        for indice, (nombre, grupo) in enumerate(por_especie.items()):
            anillo = anillo_eoo(grupo)
            if anillo is None:
                continue
            folium.Polygon(
                locations=[(lat, lon) for lon, lat in anillo],
                color="#1d3557",
                weight=2,
                fill=True,
                fill_color="#457b9d",
                fill_opacity=0.18,
                popup=folium.Popup(f"EOO de {escape(nombre)}", max_width=280),
            ).add_to(capa_eoo)
            hay_eoo = True
            del indice
        if hay_eoo:
            capa_eoo.add_to(mapa)

    celdas = resumir_celdas(precisos)
    if not celdas:
        return
    maximo = max(celda.registros for celda in celdas)
    capa_celdas = folium.FeatureGroup(name="Celdas de 10 km", show=True)
    for celda in celdas:
        _poligono_celda(capa_celdas, celda, celda.registros, maximo, "registros")
    capa_celdas.add_to(mapa)
    if len({nombre for _lat, _lon, nombre in precisos}) > 1:
        maximo_especies = max(len(celda.especies) for celda in celdas)
        capa_riqueza = folium.FeatureGroup(name="Riqueza por celda", show=False)
        for celda in celdas:
            _poligono_celda(capa_riqueza, celda, len(celda.especies), maximo_especies, "especies")
        capa_riqueza.add_to(mapa)
    _leyenda(mapa, maximo)


def _poligono_celda(capa, celda, valor: int, maximo: int, magnitud: str) -> None:
    import folium

    from espacial import anillo_celda

    anillo = anillo_celda(celda.codigo)
    if anillo is None:
        return
    frecuentes = "<br>".join(f"{escape(nombre)} ({cuenta})" for nombre, cuenta in celda.frecuentes)
    popup = (
        "<div style='font-family:Segoe UI,Arial,sans-serif;font-size:12px'>"
        f"<b>{escape(celda.codigo)}</b><br>"
        f"Registros: {celda.registros}<br>"
        f"Especies: {len(celda.especies)}<br>"
        f"{frecuentes}</div>"
    )
    color = _color_celda(valor, maximo)
    folium.Polygon(
        locations=[(lat, lon) for lon, lat in anillo],
        color=color,
        weight=1,
        fill=True,
        fill_color=color,
        fill_opacity=0.55,
        popup=folium.Popup(popup, max_width=260),
    ).add_to(capa)
    del magnitud


_ESCALA = ("#fff7bc", "#fec44f", "#fe9929", "#d95f0e", "#993404")


def _color_celda(valor: int, maximo: int) -> str:
    if maximo <= 0:
        return _ESCALA[0]
    indice = min(len(_ESCALA) - 1, int((valor / maximo) * (len(_ESCALA) - 1)))
    return _ESCALA[indice]


def _leyenda(mapa, maximo: int) -> None:
    from branca.element import Element

    pasos = []
    for indice, color in enumerate(_ESCALA):
        bajo = 1 if indice == 0 else int(maximo * indice / (len(_ESCALA) - 1))
        alto = maximo if indice == len(_ESCALA) - 1 else int(maximo * (indice + 1) / (len(_ESCALA) - 1))
        pasos.append(
            "<div style='display:flex;align-items:center;gap:6px;margin-top:2px'>"
            f"<span style='width:14px;height:14px;background:{color};display:inline-block'></span>"
            f"<span>{bajo}–{alto}</span></div>"
        )
    mapa.get_root().html.add_child(
        Element(
            "<div style='position:fixed;bottom:24px;left:12px;z-index:9999;background:#fff;"
            "padding:8px 12px;border-radius:8px;font-family:Segoe UI,Arial,sans-serif;"
            "font-size:12px;box-shadow:0 1px 4px rgba(0,0,0,.28)'>"
            "<div style='font-weight:600;margin-bottom:4px'>Celdas de 10 km</div>"
            + "".join(pasos)
            + "</div>"
        )
    )


def _linea_uicn(fila: pd.Series) -> str:
    """La categoría global, si la tabla la trae. No es la del catálogo nacional."""
    if "categoria_iucn" not in fila.index:
        return ""
    categoria = _texto(fila, "categoria_iucn", "")
    if not isinstance(categoria, str) or not categoria.strip() or categoria == "N/D":
        return ""
    return (
        f"UICN global: {escape(categoria.strip())}<br>"
        "<span style='color:#555'>No es la categoría del Catálogo Español.</span><br>"
    )


def _es_atipico(fila: pd.Series) -> bool:
    if "atipico" not in fila.index:
        return False
    valor = fila["atipico"]
    if valor is None:
        return False
    if isinstance(valor, float) and math.isnan(valor):
        return False
    try:
        if pd.isna(valor):
            return False
    except TypeError:
        pass
    return bool(valor)


def _texto(fila: pd.Series, columna: str, defecto: str = "N/D"):
    if columna not in fila.index:
        return defecto
    valor = fila[columna]
    if valor is None:
        return defecto
    if isinstance(valor, float) and math.isnan(valor):
        return defecto
    try:
        if pd.isna(valor):
            return defecto
    except TypeError:
        pass
    texto = str(valor).strip()
    return texto or defecto

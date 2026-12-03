"""Gráficos de los indicadores. Un panel por figura, para que la ventana no los aplaste."""

from __future__ import annotations

from matplotlib.figure import Figure
from sqlalchemy.orm import Session

from kpis.calidad import bandas_incertidumbre, fotos_y_habitat
from kpis.cobertura import cobertura_campos
from kpis.evidencia import por_evidencia, por_fase_vital, por_sexo, por_vitalidad
from kpis.diversidad import por_unidad
from kpis.espacial import por_especie
from kpis.tendencias import por_tendencia
from kpis.filtros import FiltroKpi
from kpis.issues import por_codigo, por_dataset as problemas_por_dataset, por_gravedad
from kpis.publicadores import por_dataset, por_organizacion, top_registradores
from kpis.taxonomia import comparar_especies, lobo_y_perro, por_categoria_uicn, por_taxon
from kpis.territorio import por_comunidad, por_municipio, por_provincia
from kpis.volumen import por_anio, por_mes, por_pais, por_pais_y_anio

_COLOR = "#2f6f4e"
_COLORES = ("#2f6f4e", "#c4a35a", "#4c6a8a", "#8c4a3a")
_MESES = (
    "",
    "Ene",
    "Feb",
    "Mar",
    "Abr",
    "May",
    "Jun",
    "Jul",
    "Ago",
    "Sep",
    "Oct",
    "Nov",
    "Dic",
)


def figuras_indicador(
    tema: str, session: Session, filtro: FiltroKpi | None = None
) -> list[tuple[str, Figure]]:
    """Un gráfico por panel. El recuento es el mismo que el de la tabla."""
    filtro = filtro or FiltroKpi()
    constructores = {
        "volumen": _volumen,
        "territorio": _territorio,
        "cobertura": _cobertura,
        "evidencia": _evidencia,
        "taxonomia": _taxonomia,
        "calidad": _calidad,
        "issues": _issues,
        "publicadores": _publicadores,
        "diversidad": _diversidad,
        "espacial": _espacial,
        "tendencias": _tendencias,
    }
    if tema not in constructores:
        raise ValueError(f"No existe el indicador «{tema}».")
    paneles = constructores[tema](session, filtro)
    comparacion = _panel_comparacion(session, filtro)
    if comparacion is not None:
        return [comparacion, *paneles]
    return paneles


def _panel_comparacion(session: Session, filtro: FiltroKpi) -> tuple[str, Figure] | None:
    filas = comparar_especies(session, filtro)
    if len(filas) < 2:
        return None
    return (
        "Por especie",
        _barras(
            "Registros por especie",
            [fila.nombre for fila in filas],
            [float(fila.total) for fila in filas],
            "Registros",
            horizontal=True,
            mostrar_ceros=True,
        ),
    )


def _figura(alto: float = 4.8) -> Figure:
    return Figure(figsize=(8.4, alto), layout="constrained")


def _vacia(figura: Figure, titulo: str, mensaje: str = "Sin registros") -> Figure:
    eje = figura.add_subplot(1, 1, 1)
    eje.set_title(titulo)
    eje.text(0.5, 0.5, mensaje, ha="center", va="center", transform=eje.transAxes)
    eje.set_axis_off()
    return figura


def _barras(
    titulo: str,
    etiquetas: list[str],
    valores: list[float],
    eje_nombre: str,
    horizontal: bool = False,
    mostrar_ceros: bool = False,
) -> Figure:
    alto = 4.8
    if horizontal:
        alto = max(3.6, 0.28 * len(etiquetas) + 1.15)
    figura = _figura(alto)
    if not valores or (sum(valores) <= 0 and not mostrar_ceros):
        return _vacia(figura, titulo)
    eje = figura.add_subplot(1, 1, 1)
    eje.set_title(titulo)
    if horizontal:
        eje.barh(etiquetas[::-1], valores[::-1], color=_COLOR, height=0.72)
        eje.set_xlabel(eje_nombre)
        eje.tick_params(axis="y", labelsize=9)
        eje.grid(axis="x", linestyle=":", alpha=0.6)
    else:
        eje.bar(etiquetas, valores, color=_COLOR)
        eje.set_ylabel(eje_nombre)
        eje.tick_params(axis="x", labelrotation=0 if len(etiquetas) <= 6 else 35, labelsize=9)
        eje.grid(axis="y", linestyle=":", alpha=0.6)
    return figura


def _volumen(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    paises = por_pais(session, filtro)
    anios = por_anio(session, filtro)
    meses = {int(fila.clave): fila.total for fila in por_mes(session, filtro) if str(fila.clave).isdigit()}
    serie = por_pais_y_anio(session, filtro)

    figura_mes = _figura(4.4)
    eje_mes = figura_mes.add_subplot(1, 1, 1)
    eje_mes.set_title("Por mes")
    numeros = list(range(1, 13))
    eje_mes.plot(numeros, [meses.get(numero, 0) for numero in numeros], color=_COLOR, marker="o")
    eje_mes.set_xticks(numeros, _MESES[1:])
    eje_mes.set_ylabel("Registros")
    eje_mes.grid(axis="y", linestyle=":", alpha=0.6)

    figura_serie = _figura(4.6)
    paises_serie: list[str] = []
    for pais, _, _ in serie:
        if pais not in paises_serie:
            paises_serie.append(pais)
    anios_serie = sorted({anio for _, anio, _ in serie if anio is not None})
    if not anios_serie:
        _vacia(figura_serie, "País y año")
    else:
        eje_serie = figura_serie.add_subplot(1, 1, 1)
        eje_serie.set_title("País y año")
        ancho = 0.8 / max(len(paises_serie), 1)
        visibles = paises_serie[:4]
        for indice, pais in enumerate(visibles):
            totales = {anio: total for pais_fila, anio, total in serie if pais_fila == pais and anio is not None}
            posiciones = [pos + indice * ancho for pos in range(len(anios_serie))]
            eje_serie.bar(
                posiciones,
                [totales.get(anio, 0) for anio in anios_serie],
                width=ancho,
                label=pais,
                color=_COLORES[indice % len(_COLORES)],
            )
        centros = [pos + ancho * (len(visibles) - 1) / 2 for pos in range(len(anios_serie))]
        eje_serie.set_xticks(centros, [str(anio) for anio in anios_serie], rotation=0 if len(anios_serie) <= 8 else 35)
        eje_serie.set_ylabel("Registros")
        eje_serie.legend(fontsize=9)
        eje_serie.grid(axis="y", linestyle=":", alpha=0.6)

    return [
        ("Por país", _barras("Por país", [fila.clave for fila in paises], [fila.total for fila in paises], "Registros")),
        ("Por año", _barras("Por año", [fila.clave for fila in anios], [fila.total for fila in anios], "Registros")),
        ("Por mes", figura_mes),
        ("País y año", figura_serie),
    ]


def _territorio(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    bloques = (
        ("Comunidad", por_comunidad(session, filtro)[:12]),
        ("Provincia", por_provincia(session, filtro)[:12]),
        ("Municipio", por_municipio(session, filtro)[:12]),
    )
    return [
        (titulo, _barras(titulo, [fila.clave for fila in filas], [fila.total for fila in filas], "Registros", horizontal=True))
        for titulo, filas in bloques
    ]


def _cobertura(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    campos = cobertura_campos(session, filtro)
    return [
        (
            "Campos con valor",
            _barras(
                "Campos con valor",
                [campo.campo for campo in campos],
                [campo.porcentaje for campo in campos],
                "% de registros",
                horizontal=True,
            ),
        )
    ]


def _evidencia(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    bloques = (
        ("Tipo de evidencia", por_evidencia(session, filtro)),
        ("Vitalidad", por_vitalidad(session, filtro)),
        ("Sexo", por_sexo(session, filtro)),
        ("Fase vital", por_fase_vital(session, filtro)),
    )
    return [
        (titulo, _barras(titulo, [fila.clave for fila in filas], [fila.porcentaje for fila in filas], "%", horizontal=True))
        for titulo, filas in bloques
    ]


def _taxonomia(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    reparto = lobo_y_perro(session, filtro)
    fichas = por_taxon(session, filtro)
    categorias = por_categoria_uicn(session, filtro)
    return [
        (
            "Lobo, perro y resto",
            _barras(
                "Lobo, perro y resto",
                ["Lobo", "Perro", "Otros"],
                [reparto.lobo_silvestre, reparto.perro_domestico, reparto.otros],
                "Registros",
            ),
        ),
        (
            "Por ficha",
            _barras(
                "Registros por ficha",
                [ficha.nombre for ficha in fichas],
                [ficha.total for ficha in fichas],
                "Registros",
                horizontal=True,
            ),
        ),
        (
            "Por categoría UICN",
            _barras(
                "Registros por categoría global UICN",
                [fila.categoria for fila in categorias],
                [fila.registros for fila in categorias],
                "Registros",
            ),
        ),
    ]


def _calidad(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    presencia = fotos_y_habitat(session, filtro)
    incertidumbre = bandas_incertidumbre(session, filtro)
    return [
        (
            "Fotografía y hábitat",
            _barras(
                "Fotografía y hábitat",
                ["Fotografía", "Hábitat"],
                [presencia.porcentaje_fotografia, presencia.porcentaje_habitat],
                "% de registros",
            ),
        ),
        (
            "Incertidumbre",
            _barras(
                "Incertidumbre de la coordenada",
                [banda.banda for banda in incertidumbre.bandas],
                [banda.porcentaje for banda in incertidumbre.bandas],
                "% de registros",
                horizontal=True,
            ),
        ),
    ]


def _issues(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    codigos = por_codigo(session, filtro)
    gravedades = por_gravedad(session, filtro)
    datasets = problemas_por_dataset(session, filtro)
    return [
        (
            "Por código",
            _barras(
                "Registros por código",
                [fila.texto for fila in codigos],
                [float(fila.total) for fila in codigos],
                "Registros",
                horizontal=True,
            ),
        ),
        (
            "Por gravedad",
            _barras(
                "Registros por gravedad",
                [fila.gravedad for fila in gravedades],
                [float(fila.total) for fila in gravedades],
                "Registros",
            ),
        ),
        (
            "Por dataset",
            _barras(
                "Datasets con más problemas",
                [fila.titulo for fila in datasets[:8]],
                [float(fila.registros) for fila in datasets[:8]],
                "Registros",
                horizontal=True,
            ),
        ),
    ]


def _publicadores(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    bloques = (
        ("Datasets", [(fila.titulo, fila.registros) for fila in por_dataset(session, filtro)[:8]]),
        ("Organizaciones", [(fila.titulo, fila.registros) for fila in por_organizacion(session, filtro)[:8]]),
        ("Quién registra", [(fila.nombre, fila.registros) for fila in top_registradores(session, filtro, limite=8)]),
    )
    return [
        (titulo, _barras(titulo, [nombre for nombre, _ in filas], [total for _, total in filas], "Registros", horizontal=True))
        for titulo, filas in bloques
    ]


def _espacial(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    resultado = por_especie(session, filtro)
    especies = list(resultado.especies)[:8]
    if not especies:
        return [("EOO y AOO", _vacia(_figura(), "EOO y AOO"))]
    etiquetas = [especie.nombre for especie in especies]
    if len(especies[0].medidas) < 2:
        return [
            ("EOO", _barras("EOO", etiquetas, [_km(especie.medidas[0].eoo_km2) for especie in especies], "km²", horizontal=True, mostrar_ceros=True)),
            ("AOO", _barras("AOO", etiquetas, [_km(especie.medidas[0].aoo_km2) for especie in especies], "km²", horizontal=True, mostrar_ceros=True)),
        ]
    return [("EOO y AOO", _barras_periodos(especies))]


def _tendencias(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    resultado = por_tendencia(session, filtro)
    tiene_proporcion = any(punto.proporcion is not None for punto in resultado.serie)
    titulo = "Proporción normalizada" if tiene_proporcion else "Serie anual"
    return [
        (titulo, _linea_tendencia(resultado)),
        ("Fenología mensual", _barras_fenologia(resultado)),
    ]


def _linea_tendencia(resultado) -> Figure:
    figura = _figura(4.8)
    serie = list(resultado.serie)
    if not serie:
        return _vacia(
            figura,
            "Proporción especie / grupo de referencia",
            "Sin serie anual.\nFalta el esfuerzo de referencia\n(herramientas.esfuerzo).",
        )
    usa_proporcion = any(punto.proporcion is not None for punto in serie)
    eje = figura.add_subplot(1, 1, 1)
    if usa_proporcion:
        eje.set_title("Proporción especie / grupo de referencia")
        etiqueta = "Proporción"
        eje_y = "Proporción"

        def valor(punto) -> float:
            return float(punto.proporcion)
    else:
        eje.set_title("Registros por año\n(sin esfuerzo de referencia: no es la proporción)")
        etiqueta = "Registros"
        eje_y = "Registros"

        def valor(punto) -> float:
            return float(punto.registros)

    cerrados = [punto for punto in serie if not punto.en_curso and (punto.proporcion is not None or not usa_proporcion)]
    if cerrados:
        eje.plot(
            [punto.anio for punto in cerrados],
            [valor(punto) for punto in cerrados],
            color=_COLOR,
            marker="o",
            label=etiqueta,
        )
        no_fiables = [punto for punto in cerrados if not punto.fiable]
        if no_fiables:
            eje.scatter(
                [punto.anio for punto in no_fiables],
                [valor(punto) for punto in no_fiables],
                color=_COLORES[3],
                marker="x",
                s=60,
                zorder=4,
                label="No fiable",
            )
    en_curso = [punto for punto in serie if punto.en_curso and (punto.proporcion is not None or not usa_proporcion)]
    if en_curso:
        eje.scatter(
            [punto.anio for punto in en_curso],
            [valor(punto) for punto in en_curso],
            color=_COLORES[1],
            marker="D",
            s=50,
            zorder=3,
            label="Año en curso",
        )
    t = resultado.tendencia_normalizada if usa_proporcion else resultado.tendencia_bruta
    if t is not None and len(cerrados) >= 2:
        anios = [punto.anio for punto in cerrados]
        x0, x1 = min(anios), max(anios)
        y0 = t.intercepto + t.pendiente * x0
        y1 = t.intercepto + t.pendiente * x1
        eje.plot([x0, x1], [y0, y1], color=_COLORES[2], linestyle="--", label=f"Theil-Sen (p={t.p_valor:.3f})")
    anios_eje = sorted({punto.anio for punto in serie})
    eje.set_xlim(min(anios_eje) - 0.5, max(anios_eje) + 0.5)
    eje.set_xticks(anios_eje)
    eje.tick_params(axis="x", labelrotation=0 if len(anios_eje) <= 8 else 35, labelsize=8)
    dibujados = cerrados + en_curso
    if dibujados:
        techo = max(valor(punto) for punto in dibujados)
        eje.set_ylim(0, techo * 1.25 if techo > 0 else 1)
    eje.set_xlabel("Año")
    eje.set_ylabel(eje_y)
    eje.grid(axis="y", linestyle=":", alpha=0.6)
    _leyenda_si_hay(eje)
    return figura


def _leyenda_si_hay(eje, **kwargs) -> None:
    """Evita el UserWarning de matplotlib cuando no hay series con etiqueta."""
    asas, _etiquetas = eje.get_legend_handles_labels()
    if asas:
        eje.legend(frameon=False, fontsize=8, **kwargs)


def _barras_fenologia(resultado) -> Figure:
    figura = _figura(4.4)
    eje = figura.add_subplot(1, 1, 1)
    titulo = "Fenología normalizada por mes"
    if resultado.muertos_total:
        titulo += f" · DEAD {resultado.muertos_total}"
    eje.set_title(titulo)
    meses = list(range(1, 13))
    valores = []
    for mes in meses:
        fila = next((item for item in resultado.fenologia if item.mes == mes), None)
        if fila is None:
            valores.append(0.0)
        elif fila.proporcion is not None:
            valores.append(float(fila.proporcion))
        else:
            valores.append(float(fila.registros))
    if sum(valores) <= 0:
        return _vacia(figura, titulo)
    eje.bar(meses, valores, color=_COLOR)
    eje.set_xticks(meses, _MESES[1:])
    eje.set_ylabel("Proporción" if resultado.fuente_esfuerzo != "ninguna" else "Registros")
    eje.grid(axis="y", linestyle=":", alpha=0.6)
    return figura


def _km(valor: float | None) -> float:
    return 0.0 if valor is None else float(valor)


def _barras_periodos(especies) -> Figure:
    """EOO y AOO de los dos periodos. Cada magnitud va en su eje: el AOO no se aplasta."""
    figura = _figura(max(4.2, 0.42 * len(especies) + 1.6))
    antes = especies[0].medidas[0].etiqueta
    despues = especies[0].medidas[1].etiqueta
    nombres = [especie.nombre for especie in especies]
    posiciones = list(range(len(especies)))
    pares = (
        ("EOO", [especie.medidas[0].eoo_km2 for especie in especies], [especie.medidas[1].eoo_km2 for especie in especies]),
        ("AOO", [especie.medidas[0].aoo_km2 for especie in especies], [especie.medidas[1].aoo_km2 for especie in especies]),
    )
    for indice, (titulo, primero, segundo) in enumerate(pares):
        eje = figura.add_subplot(1, 2, indice + 1)
        eje.barh([pos + 0.18 for pos in posiciones], [_km(valor) for valor in primero], height=0.34, color=_COLORES[0], label=antes)
        eje.barh([pos - 0.18 for pos in posiciones], [_km(valor) for valor in segundo], height=0.34, color=_COLORES[1], label=despues)
        eje.set_yticks(list(posiciones))
        eje.set_yticklabels(nombres if indice == 0 else [])
        eje.invert_yaxis()
        eje.set_title(titulo)
        eje.set_xlabel("km²")
        eje.grid(axis="x", linestyle=":", alpha=0.6)
        _leyenda_si_hay(eje)
    return figura


def _diversidad(session: Session, filtro: FiltroKpi) -> list[tuple[str, Figure]]:
    resultado = por_unidad(session, filtro, "comunidad")
    unidades = [fila for fila in resultado.unidades if fila.riqueza > 0][:8]
    return [
        ("Riqueza y Chao1", _riqueza_chao(unidades)),
        ("Curvas de acumulación", _curvas(unidades)),
    ]


def _riqueza_chao(unidades) -> Figure:
    figura = _figura(max(3.6, 0.42 * len(unidades) + 1.2))
    if not unidades:
        return _vacia(figura, "Riqueza observada y Chao1")
    eje = figura.add_subplot(1, 1, 1)
    eje.set_title("Riqueza observada y Chao1")
    posiciones = list(range(len(unidades)))
    con_chao = [(pos, fila) for pos, fila in enumerate(unidades) if fila.chao1 is not None]
    izquierda = []
    derecha = []
    for _, fila in con_chao:
        if fila.chao1_inf is None or fila.chao1_sup is None:
            izquierda.append(0.0)
            derecha.append(0.0)
            continue
        izquierda.append(max(0.0, float(fila.chao1) - fila.chao1_inf))
        derecha.append(max(0.0, fila.chao1_sup - float(fila.chao1)))
    eje.barh([pos + 0.18 for pos in posiciones], [fila.riqueza for fila in unidades], height=0.36, color=_COLOR, label="S observada")
    if con_chao:
        eje.barh(
            [pos - 0.18 for pos, _ in con_chao],
            [float(fila.chao1) for _, fila in con_chao],
            height=0.36,
            xerr=[izquierda, derecha],
            color=_COLORES[1],
            label="Chao1",
            capsize=3,
            ecolor="#333333",
        )
    eje.set_yticks(list(posiciones))
    eje.set_yticklabels([
        fila.unidad if fila.chao1 is not None else f"{fila.unidad} (Chao1 no calculado)"
        for fila in unidades
    ])
    eje.invert_yaxis()
    eje.set_xlabel("Especies")
    _leyenda_si_hay(eje)
    eje.grid(axis="x", linestyle=":", alpha=0.6)
    return figura


def _curvas(unidades) -> Figure:
    figura = _figura(4.8)
    if not any(fila.curva is not None and len(fila.curva.media) >= 2 for fila in unidades):
        mensaje = "Datos insuficientes para calcular curvas de acumulación" if unidades else "Sin registros"
        return _vacia(figura, "Curva de acumulación", mensaje)
    eje = figura.add_subplot(1, 1, 1)
    eje.set_title("Curva de acumulación (media y 95 %)")
    for indice, fila in enumerate(unidades):
        if fila.curva is None or len(fila.curva.media) < 2:
            continue
        color = _COLORES[indice % len(_COLORES)]
        eje.plot(range(1, len(fila.curva.media) + 1), fila.curva.media, color=color, label=fila.unidad)
        eje.fill_between(
            range(1, len(fila.curva.media) + 1),
            fila.curva.bajo,
            fila.curva.alto,
            color=color,
            alpha=0.15,
        )
    eje.set_xlabel("Registros")
    eje.set_ylabel("Especies acumuladas")
    _leyenda_si_hay(eje)
    eje.grid(linestyle=":", alpha=0.6)
    return figura

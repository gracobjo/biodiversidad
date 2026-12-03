"""Filas listas para la pestaña Indicadores. No abre sesión ni pinta la ventana."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from kpis.calidad import bandas_incertidumbre, fotos_y_habitat
from kpis.cobertura import cobertura_campos
from kpis.evidencia import individuos_declarados, por_evidencia, por_fase_vital, por_sexo, por_vitalidad
from kpis.filtros import FiltroKpi, porcentaje
from kpis.issues import por_codigo, por_dataset as problemas_por_dataset, por_gravedad, total_registros
from kpis.publicadores import (
    catalogo_datasets,
    pais_publicador_y_pais_avistamiento,
    por_dataset,
    por_licencia,
    por_organizacion,
    texto_exclusion_licencia,
    top_registradores,
)
from kpis.taxonomia import (
    comparar_especies,
    lobo_y_perro,
    por_categoria_uicn,
    por_taxon,
    sin_taxon_en_catalogo,
    taxones_sin_ocurrencias,
)
from kpis.diversidad import NOTA_REGISTROS, por_unidad, texto_chao
from kpis.espacial import por_especie
from kpis.tendencias import por_tendencia
from kpis.territorio import por_comunidad, por_municipio, por_provincia
from kpis.volumen import Conteo, por_anio, por_mes, por_pais, por_pais_y_anio

TEMAS: tuple[tuple[str, str], ...] = (
    ("volumen", "Volumen"),
    ("territorio", "Territorio"),
    ("cobertura", "Cobertura de campos"),
    ("evidencia", "Evidencia y estado"),
    ("taxonomia", "Taxonomía"),
    ("calidad", "Calidad del registro"),
    ("issues", "Problemas de calidad"),
    ("publicadores", "Quién publica"),
    ("diversidad", "Diversidad"),
    ("espacial", "Espacial"),
    ("tendencias", "Tendencias y fenología"),
)

_MESES = (
    "",
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
)
_EVIDENCIA = {
    "HUMAN_OBSERVATION": "Observación humana",
    "OBSERVATION": "Observación",
    "MACHINE_OBSERVATION": "Observación automática",
    "PRESERVED_SPECIMEN": "Ejemplar conservado",
    "LIVING_SPECIMEN": "Ejemplar vivo",
    "FOSSIL_SPECIMEN": "Fósil",
    "MATERIAL_SAMPLE": "Muestra de material",
    "MATERIAL_CITATION": "Cita de material",
}
_VITALIDAD = {"ALIVE": "Vivo", "DEAD": "Muerto", "UNDETERMINED": "Sin determinar"}
_SEXO = {"MALE": "Macho", "FEMALE": "Hembra", "HERMAPHRODITE": "Hermafrodita"}
_FASE = {
    "ADULT": "Adulto",
    "JUVENILE": "Juvenil",
    "LARVA": "Larva",
    "PUPA": "Pupa",
    "EGG": "Huevo",
    "INFANT": "Cría",
}


@dataclass(frozen=True)
class NodoIndicador:
    titulo: str
    detalle: str = ""
    registros: str = ""
    porcentaje: str = ""
    hijos: tuple[NodoIndicador, ...] = ()


def filas_indicador(tema: str, session: Session, filtro: FiltroKpi | None = None) -> tuple[list[NodoIndicador], str]:
    """Devuelve las secciones del tema y una línea de estado."""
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
    nodos, estado = constructores[tema](session, filtro)
    aviso_licencia = texto_exclusion_licencia(session, filtro)
    if aviso_licencia:
        estado = f"{estado} {aviso_licencia}"
    comparacion = _nodo_comparacion(session, filtro)
    if comparacion is not None:
        nodos = [comparacion, *nodos]
    return nodos, estado


def _nodo_comparacion(session: Session, filtro: FiltroKpi) -> NodoIndicador | None:
    filas = comparar_especies(session, filtro)
    if len(filas) < 2:
        return None
    total = sum(fila.total for fila in filas)
    hijos = tuple(
        NodoIndicador(
            fila.nombre,
            detalle=fila.rango or "",
            registros=_n(fila.total),
            porcentaje=_p(porcentaje(fila.total, total)),
        )
        for fila in filas
    )
    return _seccion("Comparación por especie", hijos)


def _n(valor: int) -> str:
    return f"{valor:,}"


def _p(valor: float) -> str:
    return f"{valor:.1f} %"


def _traducir(mapa: dict[str, str], clave: str) -> str:
    return mapa.get(clave, clave)


def _mes(clave: str) -> str:
    if clave.isdigit() and 1 <= int(clave) <= 12:
        return _MESES[int(clave)]
    return clave


def _conteos(filas: list[Conteo], traducir=None) -> tuple[NodoIndicador, ...]:
    if not filas:
        return (NodoIndicador("Sin registros"),)
    return tuple(
        NodoIndicador(
            traducir(fila.clave) if traducir else fila.clave,
            registros=_n(fila.total),
            porcentaje=_p(fila.porcentaje),
        )
        for fila in filas
    )


def _seccion(titulo: str, hijos: tuple[NodoIndicador, ...]) -> NodoIndicador:
    return NodoIndicador(titulo, hijos=hijos or (NodoIndicador("Sin registros"),))


def _estado(total: int) -> str:
    if total <= 0:
        return "0 registros para este filtro. Un conteo mide publicación, no abundancia."
    return f"{_n(total)} registros en el filtro. Un conteo mide publicación, no abundancia."


def _volumen(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    paises = por_pais(session, filtro)
    serie = por_pais_y_anio(session, filtro)
    suma = sum(total for _, _, total in serie)
    hijos_serie = tuple(
        NodoIndicador(
            f"{pais} {anio if anio is not None else 'sin año'}",
            registros=_n(total),
            porcentaje=_p(porcentaje(total, suma)),
        )
        for pais, anio, total in serie
    )
    nodos = [
        _seccion("Por país", _conteos(paises)),
        _seccion("Por año", _conteos(por_anio(session, filtro))),
        _seccion("Por mes (solo registros con mes)", _conteos(por_mes(session, filtro), _mes)),
        _seccion("País y año", hijos_serie),
    ]
    return nodos, _estado(sum(fila.total for fila in paises))


def _territorio(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    comunidades = por_comunidad(session, filtro)
    nodos = [
        _seccion("Comunidad", _conteos(comunidades)),
        _seccion("Provincia", _conteos(por_provincia(session, filtro))),
        _seccion("Municipio (30 con más registros)", _conteos(por_municipio(session, filtro))),
    ]
    return nodos, _estado(sum(fila.total for fila in comunidades))


def _cobertura(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    campos = cobertura_campos(session, filtro)
    total = campos[0].total if campos else 0
    hijos = tuple(
        NodoIndicador(campo.campo, detalle=f"{_n(campo.con_valor)} de {_n(campo.total)}", porcentaje=_p(campo.porcentaje))
        for campo in campos
    )
    return [_seccion("Campos con valor", hijos)], _estado(total)


def _evidencia(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    evidencia = por_evidencia(session, filtro)
    individuos = individuos_declarados(session, filtro)
    media = "sin dato" if individuos.media_cuando_hay_dato is None else f"{individuos.media_cuando_hay_dato:.2f}"
    nodos = [
        _seccion("Tipo de evidencia", _conteos(evidencia, lambda clave: _traducir(_EVIDENCIA, clave))),
        _seccion("Vitalidad", _conteos(por_vitalidad(session, filtro), lambda clave: _traducir(_VITALIDAD, clave))),
        _seccion("Sexo", _conteos(por_sexo(session, filtro), lambda clave: _traducir(_SEXO, clave))),
        _seccion("Fase vital", _conteos(por_fase_vital(session, filtro), lambda clave: _traducir(_FASE, clave))),
        _seccion(
            "Individuos declarados",
            (
                NodoIndicador(
                    "Con dato",
                    detalle=f"{_n(individuos.registros_con_dato)} de {_n(individuos.registros_totales)}",
                    porcentaje=_p(individuos.porcentaje_con_dato),
                ),
                NodoIndicador("Suma de individuos declarados", registros=_n(individuos.suma_de_individuos)),
                NodoIndicador("Media cuando hay dato", registros=media),
            ),
        ),
    ]
    return nodos, _estado(sum(fila.total for fila in evidencia))


def _taxonomia(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    reparto = lobo_y_perro(session, filtro)
    fichas = por_taxon(session, filtro)
    suma = sum(ficha.total for ficha in fichas)
    categorias = por_categoria_uicn(session, filtro)
    vacias = taxones_sin_ocurrencias(session)
    hijos_fichas = tuple(
        NodoIndicador(
            ficha.nombre,
            detalle="" if ficha.taxon_key is None else str(ficha.taxon_key),
            registros=_n(ficha.total),
            porcentaje=_p(porcentaje(ficha.total, suma)),
        )
        for ficha in fichas
    )
    hijos_vacias = (
        tuple(NodoIndicador(nombre, detalle=str(clave)) for clave, nombre in vacias)
        if vacias
        else (NodoIndicador("Ninguna"),)
    )
    nodos = [
        _seccion(
            "Lobo, perro y resto",
            (
                NodoIndicador(
                    "Lobo silvestre",
                    registros=_n(reparto.lobo_silvestre),
                    porcentaje=_p(porcentaje(reparto.lobo_silvestre, reparto.total)),
                ),
                NodoIndicador(
                    "Perro doméstico",
                    registros=_n(reparto.perro_domestico),
                    porcentaje=_p(reparto.porcentaje_perro()),
                ),
                NodoIndicador(
                    "Otros",
                    registros=_n(reparto.otros),
                    porcentaje=_p(porcentaje(reparto.otros, reparto.total)),
                ),
            ),
        ),
        _seccion("Registros por ficha", hijos_fichas),
        _seccion(
            "Categoría global UICN",
            tuple(
                NodoIndicador(
                    fila.categoria,
                    detalle=f"{fila.especies} especies",
                    registros=_n(fila.registros),
                )
                for fila in categorias
            )
            or (NodoIndicador("Sin registros"),),
        ),
        _seccion(
            "Sin taxón en el catálogo",
            (NodoIndicador("Ocurrencias sin ficha", registros=_n(sin_taxon_en_catalogo(session, filtro))),),
        ),
        _seccion("Fichas sin ocurrencias (todo el catálogo)", hijos_vacias),
    ]
    return nodos, _estado(reparto.total)


def _calidad(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    presencia = fotos_y_habitat(session, filtro)
    incertidumbre = bandas_incertidumbre(session, filtro)
    mediana = "sin dato" if incertidumbre.mediana_metros is None else f"{incertidumbre.mediana_metros:g} m"
    bandas = tuple(
        NodoIndicador(banda.banda, registros=_n(banda.total), porcentaje=_p(banda.porcentaje))
        for banda in incertidumbre.bandas
    )
    nodos = [
        _seccion(
            "Fotografía y hábitat",
            (
                NodoIndicador(
                    "Con fotografía",
                    registros=_n(presencia.con_fotografia),
                    porcentaje=_p(presencia.porcentaje_fotografia),
                ),
                NodoIndicador(
                    "Con hábitat",
                    registros=_n(presencia.con_habitat),
                    porcentaje=_p(presencia.porcentaje_habitat),
                ),
            ),
        ),
        _seccion(
            "Incertidumbre de la coordenada",
            (
                NodoIndicador(
                    "Mediana",
                    detalle=mediana,
                    registros=_n(incertidumbre.con_dato),
                    porcentaje=_p(incertidumbre.porcentaje_con_dato),
                ),
                *bandas,
            ),
        ),
    ]
    return nodos, _estado(presencia.total)


def _issues(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    codigos = por_codigo(session, filtro)
    gravedades = por_gravedad(session, filtro)
    datasets = problemas_por_dataset(session, filtro)
    nodos = [
        _seccion(
            "Por código",
            tuple(
                NodoIndicador(
                    fila.texto,
                    detalle=fila.gravedad,
                    registros=_n(fila.total),
                    porcentaje=_p(fila.porcentaje),
                )
                for fila in codigos
            ),
        ),
        _seccion(
            "Por gravedad",
            tuple(
                NodoIndicador(fila.gravedad, registros=_n(fila.total), porcentaje=_p(fila.porcentaje))
                for fila in gravedades
            ),
        ),
        _seccion(
            "Por dataset",
            tuple(
                NodoIndicador(
                    fila.titulo,
                    detalle=f"{_n(fila.graves)} graves",
                    registros=_n(fila.registros),
                    porcentaje=_p(fila.porcentaje),
                )
                for fila in datasets
            ),
        ),
    ]
    return nodos, _estado(total_registros(session, filtro))


def _publicadores(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    total, con_licencia, con_doi, con_tipo = catalogo_datasets(session)
    datasets = por_dataset(session, filtro)
    organizaciones = por_organizacion(session, filtro)
    nodos = [
        _seccion(
            "Catálogo de datasets (toda la base)",
            (
                NodoIndicador("Datasets", registros=_n(total)),
                NodoIndicador("Con licencia", registros=_n(con_licencia)),
                NodoIndicador("Con DOI", registros=_n(con_doi)),
                NodoIndicador("Con tipo", registros=_n(con_tipo)),
            ),
        ),
        _seccion(
            "Licencia de los registros",
            tuple(
                NodoIndicador(
                    fila.licencia,
                    registros=_n(fila.registros),
                    porcentaje=_p(fila.porcentaje),
                )
                for fila in por_licencia(session, filtro)
            ),
        ),
        _seccion(
            "Registros por dataset",
            tuple(
                NodoIndicador(
                    fila.titulo,
                    detalle=fila.organizacion or "",
                    registros=_n(fila.registros),
                    porcentaje=_p(fila.porcentaje),
                )
                for fila in datasets
            ),
        ),
        _seccion(
            "Registros por organización",
            tuple(
                NodoIndicador(
                    fila.titulo,
                    detalle=fila.pais_institucion or "sin país",
                    registros=_n(fila.registros),
                    porcentaje=_p(fila.porcentaje),
                )
                for fila in organizaciones
            ),
        ),
        _seccion(
            "País de la institución y país del registro",
            tuple(
                NodoIndicador(
                    f"institución {fila.pais_institucion}, registro {fila.pais_avistamiento}",
                    registros=_n(fila.registros),
                )
                for fila in pais_publicador_y_pais_avistamiento(session, filtro)
            ),
        ),
        _seccion(
            "Quien más registra (20 primeros)",
            tuple(
                NodoIndicador(
                    fila.nombre.replace("\n", " "),
                    registros=_n(fila.registros),
                    porcentaje=_p(fila.porcentaje),
                )
                for fila in top_registradores(session, filtro)
            ),
        ),
    ]
    return nodos, _estado(sum(fila.registros for fila in organizaciones))


def _diversidad(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    resultado = por_unidad(session, filtro, "comunidad")
    nodos = [NodoIndicador(aviso) for aviso in resultado.avisos]
    for fila in resultado.unidades:
        detalle = [
            f"S {fila.riqueza}",
            f"Chao1 {texto_chao(fila.chao1, fila.chao1_inf, fila.chao1_sup)}",
            f"H' {_num(fila.shannon)}",
            f"J {_num(fila.pielou)}",
        ]
        detalle.append(f"Simpson {_num(fila.simpson)}",)
        detalle.append(fila.muestreo)
        if not fila.fiable:
            detalle.append("no fiables")
        hijos = tuple(NodoIndicador(texto) for texto in fila.avisos)
        nodos.append(
            NodoIndicador(
                fila.unidad,
                detalle=" · ".join(detalle),
                registros=_n(fila.registros),
                hijos=hijos or (NodoIndicador(NOTA_REGISTROS),),
            )
        )
    if not resultado.unidades and not resultado.linea_sin_unidad and not resultado.linea_fuera:
        nodos.append(NodoIndicador("Sin especies aceptadas en el filtro"))
    if resultado.linea_sin_unidad:
        nodos.append(NodoIndicador(resultado.linea_sin_unidad))
    if resultado.linea_fuera:
        nodos.append(NodoIndicador(resultado.linea_fuera))
    fichas = por_taxon(session, filtro)
    suma = sum(ficha.total for ficha in fichas)
    nodos.append(
        _seccion(
            "Especies con más registros",
            tuple(
                NodoIndicador(
                    ficha.nombre,
                    detalle="" if ficha.taxon_key is None else str(ficha.taxon_key),
                    registros=_n(ficha.total),
                    porcentaje=_p(porcentaje(ficha.total, suma)),
                )
                for ficha in fichas
            ),
        )
    )
    return nodos, _estado(resultado.registros)


def _espacial(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    resultado = por_especie(session, filtro)
    nodos = [NodoIndicador(aviso) for aviso in resultado.avisos]
    if not resultado.especies:
        nodos.append(NodoIndicador("Sin especies aceptadas en el filtro"))
    for especie in resultado.especies:
        primera = especie.medidas[0]
        detalle = " · ".join(
            parte
            for parte in (
                f"EOO {_km(primera.eoo_km2)}",
                f"AOO {_km(primera.aoo_km2)}",
                f"{primera.celdas_10km} celdas",
                f"B {primera.referencia}" if primera.referencia else "",
                "" if primera.fiable else "no fiable",
            )
            if parte
        )
        hijos = []
        for medida in especie.medidas:
            hijos.append(
                NodoIndicador(
                    medida.etiqueta,
                    detalle=" · ".join(
                        parte
                        for parte in (
                            f"EOO {_km(medida.eoo_km2)}{_umbral(medida.umbral_10km_m)}",
                            f"AOO {_km(medida.aoo_km2)}{_umbral(medida.umbral_aoo_m)}",
                            f"{medida.celdas_10km} celdas de 10 km{_umbral(medida.umbral_10km_m)}",
                            f"usados EOO {medida.usados}",
                            f"usados AOO {medida.usados_aoo}",
                            f"excluidos {medida.exclusiones.total}",
                        )
                    ),
                    registros=_n(medida.usados),
                    hijos=_motivos(medida),
                )
            )
        if especie.variacion_eoo is not None or especie.variacion_aoo is not None:
            hijos.append(
                NodoIndicador(
                    "Variación",
                    detalle=(
                        f"EOO {_pct(especie.variacion_eoo)} · "
                        f"AOO {_pct(especie.variacion_aoo)} · "
                        f"celdas {_pct(especie.variacion_celdas)}"
                    ),
                )
            )
        for aviso in dict.fromkeys(aviso for medida in especie.medidas for aviso in medida.avisos):
            hijos.append(NodoIndicador(aviso))
        nodos.append(
            NodoIndicador(especie.nombre, detalle=detalle, registros=_n(primera.usados), hijos=tuple(hijos))
        )
    return nodos, _estado(resultado.registros)


def _motivos(medida) -> tuple[NodoIndicador, ...]:
    exclusiones = medida.exclusiones
    return (
        NodoIndicador("Domésticas", registros=_n(exclusiones.domesticas)),
        NodoIndicador("Problemas graves", registros=_n(exclusiones.graves)),
        NodoIndicador("Duplicados", registros=_n(exclusiones.duplicados)),
        NodoIndicador("Coordenadas atípicas", registros=_n(exclusiones.atipicas)),
        NodoIndicador(
            f"{exclusiones.generalizadas + exclusiones.generalizadas_aoo} con coordenadas generalizadas por ser especie sensible",
            registros=_n(exclusiones.generalizadas + exclusiones.generalizadas_aoo),
        ),
        NodoIndicador("Incertidumbre alta", registros=_n(exclusiones.alta)),
        *(
            (
                NodoIndicador(
                    "Incertidumbre alta solo en el AOO",
                    registros=_n(exclusiones.alta_aoo),
                ),
            )
            if exclusiones.alta_aoo
            else ()
        ),
    )


def _umbral(metros: float | None) -> str:
    if metros is None:
        return ""
    return f" (umbral {metros:,.0f} m)"


def _km(valor: float | None) -> str:
    if valor is None:
        return "—"
    return f"{valor:,.1f} km²"


def _pct(valor: float | None) -> str:
    if valor is None:
        return "—"
    return f"{valor:+.1f} %"


def _tendencias(session: Session, filtro: FiltroKpi) -> tuple[list[NodoIndicador], str]:
    resultado = por_tendencia(session, filtro)
    nodos = [NodoIndicador(aviso) for aviso in resultado.avisos]
    if resultado.clase:
        nodos.append(
            NodoIndicador(
                f"Grupo de referencia: {resultado.clase}",
                detalle=f"esfuerzo desde {resultado.fuente_esfuerzo}",
            )
        )
    for titulo, t in (
        ("Tendencia (registros brutos)", resultado.tendencia_bruta),
        ("Tendencia (proporción normalizada)", resultado.tendencia_normalizada),
    ):
        if t is None:
            continue
        nodos.append(
            NodoIndicador(
                titulo,
                detalle=(
                    f"pendiente {t.pendiente:.4g} · p={t.p_valor:.3f} · "
                    f"{t.tendencia} · Theil-Sen y Mann-Kendall"
                ),
            )
        )
    hijos_serie = []
    for punto in resultado.serie:
        marcas = []
        if punto.en_curso:
            marcas.append("en curso")
        if not punto.fiable:
            marcas.append("no fiable")
        sufijo = f" ({', '.join(marcas)})" if marcas else ""
        detalle = (
            f"brutos {punto.registros} · esfuerzo {punto.esfuerzo} · "
            f"proporción {_prop(punto.proporcion)} · "
            f"{punto.celdas_10km} celdas de 10 km"
        )
        if punto.sin_mes:
            detalle += f" · {punto.sin_mes} sin mes (fuera de la normalizada)"
        hijos_serie.append(
            NodoIndicador(
                f"{punto.anio}{sufijo}",
                detalle=detalle,
                registros=_n(punto.registros),
            )
        )
    nodos.append(_seccion("Serie anual", tuple(hijos_serie)))
    if resultado.sin_mes:
        nodos.append(
            NodoIndicador(
                f"{resultado.sin_mes} registros sin mes",
                detalle="Entran en la serie bruta; fuera de la normalizada y de la fenología",
            )
        )
    if resultado.mes_pico is not None:
        nodos.append(NodoIndicador(f"Mes de máxima actividad: {_MESES[resultado.mes_pico]}"))
    if resultado.concentracion_r is not None:
        if resultado.direccion_media is not None:
            detalle = (
                f"dirección media {resultado.direccion_media:.2f} · "
                f"r={resultado.concentracion_r:.3f}"
            )
            if resultado.p_rayleigh is not None:
                detalle += f" · Rayleigh p={resultado.p_rayleigh:.3g}"
            nodos.append(NodoIndicador("Estadística circular", detalle=detalle))
        else:
            nodos.append(
                NodoIndicador(
                    f"Sin estacionalidad marcada (r = {resultado.concentracion_r:.3f})",
                    detalle=(
                        None
                        if resultado.p_rayleigh is None
                        else f"Rayleigh p={resultado.p_rayleigh:.3g}"
                    ),
                )
            )
    hijos_mes = tuple(
        NodoIndicador(
            _MESES[fila.mes],
            detalle=f"brutos {fila.registros} · esfuerzo {fila.esfuerzo} · proporción {_prop(fila.proporcion)}",
            registros=_n(fila.registros),
        )
        for fila in resultado.fenologia
        if fila.registros or fila.esfuerzo
    )
    nodos.append(_seccion("Fenología (por mes)", hijos_mes))
    if resultado.fases:
        nodos.append(
            _seccion(
                "Por fase vital",
                tuple(
                    NodoIndicador(
                        f"{_FASE.get(fila.fase, fila.fase)} · {_MESES[fila.mes]}",
                        registros=_n(fila.registros),
                    )
                    for fila in resultado.fases
                ),
            )
        )
    if resultado.muertos or resultado.muertos_total:
        nodos.append(
            _seccion(
                f"Registros con vitality DEAD (total {resultado.muertos_total})",
                tuple(
                    NodoIndicador(_MESES[fila.mes], registros=_n(fila.registros))
                    for fila in resultado.muertos
                ),
            )
        )
    if not resultado.serie and not resultado.fenologia:
        nodos.append(NodoIndicador("Sin registros con año o mes en el filtro"))
    return nodos, _estado(resultado.registros)


def _prop(valor: float | None) -> str:
    if valor is None:
        return "—"
    return f"{valor:.4g}"


def _num(valor: float | None) -> str:
    if valor is None:
        return "—"
    return f"{valor:.3f}"

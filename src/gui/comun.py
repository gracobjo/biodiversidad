"""Fechas, países y textos de la ventana. Ninguna función crea un control."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy.engine.url import make_url

from kpis import FiltroKpi
from gui.uicn import (
    COLORES_UICN,
    DESCRIPCIONES_UICN,
    NOTA_UICN,
    categoria_heredada,
    etiqueta_especie,
    leyenda_uicn,
    pintar_etiqueta_uicn,
)

TAXON_LOBO = 5219173

EVIDENCIA = {
    "HUMAN_OBSERVATION": "Observación humana",
    "OBSERVATION": "Observación",
    "MACHINE_OBSERVATION": "Observación automática",
    "PRESERVED_SPECIMEN": "Ejemplar conservado",
    "LIVING_SPECIMEN": "Ejemplar vivo",
    "FOSSIL_SPECIMEN": "Fósil",
    "MATERIAL_SAMPLE": "Muestra de material",
    "MATERIAL_CITATION": "Cita de material",
}

VITALIDAD = {
    "ALIVE": "Vivo",
    "DEAD": "Muerto",
}


def nombre_destino(url: str) -> str:
    """«MySQL · base» o «SQLite · archivo». No incluye usuario ni contraseña."""
    hecha = make_url(url)
    if hecha.get_backend_name() == "sqlite":
        archivo = hecha.database or ":memory:"
        if archivo == ":memory:":
            return "SQLite · :memory:"
        return f"SQLite · {Path(archivo).name}"
    base = hecha.database or ""
    return f"MySQL · {base}" if base else "MySQL"


def destino_en_uso() -> str:
    """Lee el motor ya configurado. No abre una conexión nueva."""
    from database import get_engine

    return nombre_destino(get_engine().url.render_as_string(hide_password=True))


def etiqueta_conectando(url: str) -> str:
    return f"Conectando con {nombre_destino(url)}..."


def etiqueta_sin_conexion(url: str) -> str:
    return f"Sin conexión con {nombre_destino(url)}. Comprueba el servidor y el archivo .env."


def etiqueta_conectada(url: str, ocurrencias: int, datasets: int) -> str:
    return f"{nombre_destino(url)} · {ocurrencias:,} ocurrencias · {datasets:,} datasets"


def leer_cota(texto: str, etiqueta: str) -> tuple[date, bool] | None:
    """Devuelve la fecha y si el usuario escribió solo un año."""
    texto = texto.strip()
    if not texto:
        return None
    if len(texto) == 4 and texto.isdigit():
        anio = int(texto)
        if not 1500 <= anio <= 2100:
            raise ValueError(f"{etiqueta} tiene que estar entre 1500 y 2100.")
        return date(anio, 1, 1), True
    if len(texto) == 10 and texto[4] == "-" and texto[7] == "-":
        try:
            return date.fromisoformat(texto), False
        except ValueError:
            pass
    raise ValueError(f"{etiqueta}: escribe un año (2018) o una fecha (2018-03-01).")


def intervalo(desde_texto: str, hasta_texto: str) -> dict[str, Any]:
    """Traduce Desde y Hasta a año o a fecha, nunca a las dos cosas a la vez."""
    desde = leer_cota(desde_texto, "Desde")
    hasta = leer_cota(hasta_texto, "Hasta")
    if desde and hasta:
        inicio = desde[0] if not desde[1] else date(desde[0].year, 1, 1)
        fin = hasta[0] if not hasta[1] else date(hasta[0].year, 12, 31)
        if inicio > fin:
            raise ValueError("Desde es posterior a Hasta.")
    solo_anios = (desde is None or desde[1]) and (hasta is None or hasta[1])
    if solo_anios:
        return {
            "anio_min": desde[0].year if desde else None,
            "anio_max": hasta[0].year if hasta else None,
            "fecha_desde": None,
            "fecha_hasta": None,
        }
    return {
        "anio_min": None,
        "anio_max": None,
        "fecha_desde": desde[0] if desde and not desde[1] else (date(desde[0].year, 1, 1) if desde else None),
        "fecha_hasta": hasta[0] if hasta and not hasta[1] else (date(hasta[0].year, 12, 31) if hasta else None),
    }


def filtro_gbif(desde_texto: str, hasta_texto: str) -> dict[str, str]:
    """Parámetros `year` o `eventDate` para la API de GBIF."""
    periodo = intervalo(desde_texto, hasta_texto)
    if periodo["fecha_desde"] or periodo["fecha_hasta"]:
        inicio = periodo["fecha_desde"] or date(1600, 1, 1)
        fin = periodo["fecha_hasta"] or date.today()
        return {"eventDate": f"{inicio.isoformat()},{fin.isoformat()}"}
    if periodo["anio_min"] is None and periodo["anio_max"] is None:
        return {}
    inicio = periodo["anio_min"] if periodo["anio_min"] is not None else 1600
    fin = periodo["anio_max"] if periodo["anio_max"] is not None else date.today().year
    if inicio == fin:
        return {"year": str(inicio)}
    return {"year": f"{inicio},{fin}"}


def paises_seleccionados(texto: str) -> tuple[str, ...] | None:
    """None deja el país sin filtrar. ES+PT es el par de la Península."""
    texto = texto.strip()
    if not texto or texto.casefold() == "todos":
        return None
    compacto = texto.upper().replace(" ", "")
    if compacto in {"ES+PT", "ES,PT", "PT,ES"}:
        return ("ES", "PT")
    codigos: list[str] = []
    for parte in texto.replace(";", ",").replace("+", ",").split(","):
        codigo = parte.strip().upper()
        if not codigo:
            continue
        if len(codigo) != 2 or not codigo.isalpha():
            raise ValueError(
                f"«{parte.strip()}» no es un código de país de dos letras. "
                "Ejemplos: FR, o ES, PT. Todos deja el país sin filtrar."
            )
        codigos.append(codigo)
    return tuple(dict.fromkeys(codigos)) or None


def paises_ingesta(texto: str) -> list[str]:
    paises = [parte.strip().upper() for parte in texto.split(",") if parte.strip()]
    if not paises:
        raise ValueError("Indica al menos un código de país, por ejemplo FR o ES, PT.")
    if any(len(pais) != 2 or not pais.isalpha() for pais in paises):
        raise ValueError("Cada país es un código de dos letras: FR, IT, MA, ES.")
    return paises


def anadir_codigo_pais(texto: str, codigo: str) -> str:
    actuales = [parte.strip().upper() for parte in texto.split(",") if parte.strip()]
    if codigo not in actuales:
        actuales.append(codigo)
    return ",".join(actuales)


def maximo_por_pais(texto: str) -> int:
    """Compatibilidad: el tope es de toda la descarga, no de cada país."""
    from descarga import leer_maximo_registros

    return leer_maximo_registros(texto)


def leer_limite(texto: str) -> int:
    texto = texto.strip()
    if not texto.isdigit() or int(texto) < 1:
        raise ValueError("El máximo de la tabla tiene que ser un número entero mayor que cero.")
    return int(texto)


def especie_permite_filtro_lobo(nombre: str, mapa_taxones: dict[str, int]) -> bool:
    if nombre == "Todas las especies":
        return True
    if mapa_taxones.get(nombre) == TAXON_LOBO:
        return True
    return nombre.lower().startswith("canis lupus")


def es_canis_lupus(nombre: str, mapa_taxones: dict[str, int]) -> bool:
    if mapa_taxones.get(nombre) == TAXON_LOBO:
        return True
    return nombre.lower().startswith("canis lupus")


@dataclass(frozen=True)
class ControlesConsulta:
    especie: str
    pais: str
    desde: str
    hasta: str
    comunidad: str
    limite: str
    solo_lobo: bool
    mapa_taxones: dict[str, int]
    provincia: str = "Todas las provincias"
    localidad: str = ""
    excluir_graves: bool = False
    excluir_duplicados: bool = False
    solo_amenazadas: bool = False
    excluir_domesticas: bool = False
    excluir_retirados: bool = True
    uso: str = "todo"


def parametros_consulta(controles: ControlesConsulta) -> dict[str, Any]:
    """Argumentos de buscar_ocurrencias y contar_ocurrencias."""
    taxon_key = controles.mapa_taxones.get(controles.especie)
    solo_lobo = controles.solo_lobo and especie_permite_filtro_lobo(controles.especie, controles.mapa_taxones)
    if solo_lobo and taxon_key not in (None, TAXON_LOBO):
        solo_lobo = False
    comunidad = controles.comunidad.strip()
    if not comunidad or comunidad == "Todas las comunidades":
        comunidad = None
    provincia = controles.provincia.strip()
    if not provincia or provincia == "Todas las provincias":
        provincia = None
    localidad = controles.localidad.strip() or None
    paises = paises_seleccionados(controles.pais)
    limite = leer_limite(controles.limite)
    return {
        "paises": paises,
        "solo_lobo_silvestre": solo_lobo,
        "comunidad": comunidad,
        "provincia": provincia,
        "localidad": localidad,
        "taxon_key": taxon_key,
        "limite": limite,
        "excluir_graves": controles.excluir_graves,
        "excluir_duplicados": controles.excluir_duplicados,
        "solo_amenazadas": controles.solo_amenazadas,
        "excluir_domesticas": controles.excluir_domesticas,
        "excluir_retirados": controles.excluir_retirados,
        "uso": controles.uso,
        **intervalo(controles.desde, controles.hasta),
    }


@dataclass(frozen=True)
class ControlesIndicador:
    pais: str
    desde: str
    hasta: str
    comunidad: str
    provincia: str
    familia: str
    especies: tuple[str, ...]
    solo_lobo: bool
    mapa_taxones: dict[str, int]
    excluir_graves: bool = False
    excluir_duplicados: bool = False
    solo_amenazadas: bool = False
    separar_lobo_perro: bool = False
    excluir_domesticas: bool = False
    excluir_atipicas: bool = False
    excluir_incertidumbre: bool = False
    solo_peninsula: bool = True
    excluir_retirados: bool = True
    uso: str = "todo"
    periodo_a_desde: str = ""
    periodo_a_hasta: str = ""
    periodo_b_desde: str = ""
    periodo_b_hasta: str = ""


def _vacio(texto: str, todos: str) -> str | None:
    texto = texto.strip()
    if texto in ("", todos):
        return None
    return texto


def filtro_kpi(controles: ControlesIndicador) -> FiltroKpi:
    """FiltroKpi a partir de lo que hay escrito en Indicadores."""
    nombres = list(controles.especies)
    claves = tuple(controles.mapa_taxones[nombre] for nombre in nombres if nombre in controles.mapa_taxones)
    familia = _vacio(controles.familia, "Todas las familias")
    periodo = intervalo(controles.desde, controles.hasta)
    solo_lobo = controles.solo_lobo and (
        not nombres or all(es_canis_lupus(nombre, controles.mapa_taxones) for nombre in nombres)
    )
    return FiltroKpi(
        paises=paises_seleccionados(controles.pais),
        anio_min=periodo["anio_min"],
        anio_max=periodo["anio_max"],
        fecha_desde=periodo["fecha_desde"],
        fecha_hasta=periodo["fecha_hasta"],
        comunidad=_vacio(controles.comunidad, "Todas las comunidades"),
        provincia=_vacio(controles.provincia, "Todas las provincias"),
        taxon_keys=claves or None,
        familia=None if claves else familia,
        solo_lobo_silvestre=solo_lobo,
        excluir_graves=controles.excluir_graves,
        excluir_duplicados=controles.excluir_duplicados,
        solo_amenazadas=controles.solo_amenazadas,
        separar_lobo_perro=controles.separar_lobo_perro,
        excluir_domesticas=controles.excluir_domesticas,
        excluir_atipicas=controles.excluir_atipicas,
        excluir_incertidumbre=controles.excluir_incertidumbre,
        solo_peninsula=controles.solo_peninsula,
        excluir_retirados=controles.excluir_retirados,
        uso=controles.uso,
        periodo_a_desde=_anio_periodo(controles.periodo_a_desde, "Periodo A, desde"),
        periodo_a_hasta=_anio_periodo(controles.periodo_a_hasta, "Periodo A, hasta"),
        periodo_b_desde=_anio_periodo(controles.periodo_b_desde, "Periodo B, desde"),
        periodo_b_hasta=_anio_periodo(controles.periodo_b_hasta, "Periodo B, hasta"),
    )


def _anio_periodo(texto: str, etiqueta: str) -> int | None:
    texto = (texto or "").strip()
    if not texto:
        return None
    if not texto.isdigit() or len(texto) != 4:
        raise ValueError(f"{etiqueta} tiene que ser un año, por ejemplo 2015.")
    return int(texto)


def filtro_de_consulta(controles: ControlesConsulta) -> FiltroKpi:
    """El mismo recorte que Consultar, sin el máximo de filas de la tabla."""
    parametros = parametros_consulta(controles)
    return FiltroKpi(
        paises=parametros["paises"],
        anio_min=parametros["anio_min"],
        anio_max=parametros["anio_max"],
        fecha_desde=parametros["fecha_desde"],
        fecha_hasta=parametros["fecha_hasta"],
        comunidad=parametros["comunidad"],
        provincia=parametros["provincia"],
        localidad=parametros["localidad"],
        taxon_key=parametros["taxon_key"],
        solo_lobo_silvestre=parametros["solo_lobo_silvestre"],
        excluir_graves=parametros["excluir_graves"],
        excluir_duplicados=parametros["excluir_duplicados"],
        solo_amenazadas=parametros["solo_amenazadas"],
        excluir_domesticas=parametros["excluir_domesticas"],
        excluir_retirados=parametros["excluir_retirados"],
    )


def opciones_familias(taxones: list[tuple[int, str, str | None]]) -> list[str]:
    familias = sorted({familia or "Sin familia" for _, _, familia in taxones})
    return ["Todas las familias", *familias]


def nombres_de_familia(taxones: list[tuple[int, str, str | None]], familia: str) -> list[str]:
    nombres: list[str] = []
    for _clave, nombre, familia_taxon in taxones:
        etiqueta = familia_taxon or "Sin familia"
        if familia not in ("", "Todas las familias") and etiqueta != familia:
            continue
        nombres.append(nombre)
    return nombres


def filtro_lobo_visible(nombres: list[str], familia: str, mapa_taxones: dict[str, int]) -> bool:
    if nombres:
        return all(es_canis_lupus(nombre, mapa_taxones) for nombre in nombres)
    return familia in ("", "Todas las familias", "Canidae")


def texto_marcas(cantidad: int) -> str:
    if cantidad == 0:
        return "Ninguna marcada"
    if cantidad == 1:
        return "1 marcada"
    return f"{cantidad} marcadas"


def fecha_registro(occ: Any) -> str:
    if occ.year and occ.month and occ.day:
        return f"{occ.year:04d}-{occ.month:02d}-{occ.day:02d}"
    if occ.year and occ.month:
        return f"{occ.year:04d}-{occ.month:02d}"
    if occ.year:
        return str(occ.year)
    return "fecha desconocida"


def texto_fila(occ: Any) -> str:
    dataset = occ.dataset.title if occ.dataset else ""
    organizacion = occ.organizacion.title if occ.organizacion else ""
    return " ".join(
        parte
        for parte in (
            occ.scientific_name,
            occ.comunidad_gadm,
            occ.provincia_gadm,
            dataset,
            organizacion,
            str(occ.occurrence_key),
        )
        if parte
    ).casefold()


def clave_orden(occ: Any, columna: str) -> Any:
    valores = {
        "key": occ.occurrence_key or 0,
        "pais": occ.country_code or "",
        "anio": (occ.year or 0) * 10000 + (occ.month or 0) * 100 + (occ.day or 0),
        "especie": occ.scientific_name or "",
        "comunidad": occ.comunidad_gadm or "",
        "provincia": occ.provincia_gadm or "",
        "evidencia": occ.basis_of_record or "",
        "foto": 1 if occ.url_primera_imagen else 0,
        "dataset": occ.dataset.title if occ.dataset else "",
        "organizacion": occ.organizacion.title if occ.organizacion else "",
    }
    return valores[columna]


def siguiente_orden(actual: str, descendente: bool, columna: str) -> tuple[str, bool]:
    if actual == columna:
        return columna, not descendente
    return columna, columna in {"key", "anio", "foto"}


def filas_visibles(ocurrencias: list[Any], texto: str, columna: str, descendente: bool) -> list[Any]:
    busqueda = texto.strip().casefold()
    filas = [occ for occ in ocurrencias if not busqueda or busqueda in texto_fila(occ)]
    filas.sort(key=lambda occ: clave_orden(occ, columna), reverse=descendente)
    return filas


def valores_fila(occ: Any) -> tuple[Any, ...]:
    return (
        occ.occurrence_key,
        occ.country_code or "",
        fecha_registro(occ),
        occ.scientific_name or "",
        occ.comunidad_gadm or "",
        occ.provincia_gadm or "",
        EVIDENCIA.get(occ.basis_of_record or "", occ.basis_of_record or ""),
        "Sí" if occ.url_primera_imagen else "No",
        occ.dataset.title if occ.dataset else "",
        occ.organizacion.title if occ.organizacion else "",
    )


def aviso_ficha(occ: Any) -> str:
    epiteto = (occ.specific_epithet or "").lower()
    infra = (occ.infraspecific_epithet or "").lower()
    if epiteto == "familiaris" or infra == "familiaris":
        return "Perro doméstico (Canis familiaris), no lobo silvestre."
    return ""


def texto_ficha(occ: Any) -> str:
    evidencia = EVIDENCIA.get(occ.basis_of_record or "", occ.basis_of_record or "Sin evidencia")
    vitalidad = VITALIDAD.get(occ.vitality or "", occ.vitality or "")
    lineas = [
        f"{occ.country_code or '—'} · {fecha_registro(occ)}",
        " · ".join(parte for parte in (occ.comunidad_gadm, occ.provincia_gadm) if parte) or "Sin comunidad",
        evidencia + (f" · {vitalidad}" if vitalidad else ""),
        occ.locality or "",
        f"Dataset: {occ.dataset.title}" if occ.dataset else "Dataset no cargado",
        f"Organización: {occ.organizacion.title}" if occ.organizacion else "",
        "Con fotografía" if occ.url_primera_imagen else "Sin fotografía",
    ]
    if occ.habitat_json:
        lineas.append(f"Hábitat: {occ.habitat_json}")
    from kpis.catalogo_issues import describir

    problemas = describir(getattr(occ, "issues", None))
    if problemas:
        lineas.append("Problemas: " + "; ".join(problemas))
    return "\n".join(linea for linea in lineas if linea)

def fila_exportacion(occ: Any) -> dict[str, Any]:
    return {
        "occurrence_key": occ.occurrence_key,
        "scientificName": occ.scientific_name,
        "countryCode": occ.country_code,
        "year": occ.year,
        "comunidad_gadm": occ.comunidad_gadm,
        "provincia_gadm": occ.provincia_gadm,
        "basisOfRecord": occ.basis_of_record,
        "vitality": occ.vitality,
        "decimalLatitude": occ.decimal_latitude,
        "decimalLongitude": occ.decimal_longitude,
        "coordinateUncertaintyInMeters": getattr(occ, "coordinate_uncertainty_m", None),
        "url_imagen": occ.url_primera_imagen,
        "gbif_url": occ.gbif_url or f"https://www.gbif.org/occurrence/{occ.occurrence_key}",
        "dataset": occ.dataset.title if occ.dataset else None,
        "organizacion": occ.organizacion.title if occ.organizacion else None,
    }


def tabla_exportacion(ocurrencias: list[Any], texto: str, columna: str, descendente: bool) -> pd.DataFrame:
    filas = [fila_exportacion(occ) for occ in filas_visibles(ocurrencias, texto, columna, descendente)]
    return pd.DataFrame(filas)


def especie_exportacion(nombre: str) -> str | None:
    return None if nombre == "Todas las especies" else nombre


def texto_resultados(
    *,
    visibles: int,
    cargados: int,
    total: int,
    hay_texto: bool,
    paises: tuple[str, ...] | None,
    paises_en_bd: set[str],
    destino: str,
) -> str:
    if cargados == 0:
        aviso = ""
        ausentes = [pais for pais in (paises or ()) if pais not in paises_en_bd]
        if ausentes:
            aviso = f" {', '.join(ausentes)} no está en {destino}: descárgalo en Traer datos de GBIF."
        return f"0 de {total:,} con estos filtros.{aviso}"
    if hay_texto and visibles != cargados:
        return f"{visibles:,} en pantalla · {cargados:,} cargados de {total:,} con estos filtros."
    if cargados < total:
        return f"{cargados:,} de {total:,} con estos filtros. Sube el máximo de la tabla para ver más."
    return f"{total:,} registros con estos filtros."

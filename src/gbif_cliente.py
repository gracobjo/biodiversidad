"""Llamadas a la API de GBIF, con una sesión que reintenta los fallos transitorios.

La categoría IUCN que devuelve GBIF es la global. No es la del Catálogo Español
de Especies Amenazadas.
"""

from __future__ import annotations

import unicodedata
from concurrent.futures import ThreadPoolExecutor

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

GBIF_API = "https://api.gbif.org/v1"
ESPECIES_POR_CLASE = 5
# Las aves copan el ranking global. Estas clases se piden aparte.
CLASES_A_MOSTRAR = (
    "Mammalia",
    "Squamata",
    "Amphibia",
    "Insecta",
    "Magnoliopsida",
    "Liliopsida",
    "Aves",
)
IDIOMAS_VERNACULOS = frozenset({"spa", "cat", "glg", "eus", "por"})
CATEGORIAS_UICN = frozenset({"EX", "EW", "CR", "EN", "VU", "NT", "LC", "DD", "NE"})
_CODIGO_DE_CATEGORIA = {
    "EXTINCT": "EX",
    "EXTINCT_IN_THE_WILD": "EW",
    "CRITICALLY_ENDANGERED": "CR",
    "ENDANGERED": "EN",
    "VULNERABLE": "VU",
    "NEAR_THREATENED": "NT",
    "LEAST_CONCERN": "LC",
    "DATA_DEFICIENT": "DD",
    "NOT_EVALUATED": "NE",
}


def crear_sesion(reintentos: int = 5, espera: float = 0.8) -> requests.Session:
    """Sesión GET con reintentos ante 429 y errores 5xx."""
    sesion = requests.Session()
    sesion.headers.update({"User-Agent": "BiodiversidadGBIF/1.0", "Accept": "application/json"})
    reintento = Retry(
        total=reintentos,
        backoff_factor=espera,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    sesion.mount("https://", HTTPAdapter(max_retries=reintento))
    return sesion


def codigo_iucn(payload: dict | list | None) -> str:
    """Lee `code` o, si falta, `category`. Vacío o desconocido es NE.

    La respuesta de GET /v1/species/{key}/iucnRedListCategory es un objeto
    con `code` (LC, CR...) y `category` (LEAST_CONCERN, CRITICALLY_ENDANGERED...).
    """
    if not isinstance(payload, dict) or not payload:
        return "NE"
    codigo = str(payload.get("code") or "").strip().upper()
    if codigo in CATEGORIAS_UICN:
        return codigo
    categoria = str(payload.get("category") or "").strip().upper()
    return _CODIGO_DE_CATEGORIA.get(categoria, "NE")


def _clave_nombre(nombre: str) -> str:
    """Iguala «Ibérica» y «iberica»: sin tildes y sin distinguir mayúsculas."""
    descompuesto = unicodedata.normalize("NFD", nombre)
    sin_tildes = "".join(letra for letra in descompuesto if unicodedata.category(letra) != "Mn")
    return sin_tildes.casefold()


def _tiene_tilde(nombre: str) -> bool:
    descompuesto = unicodedata.normalize("NFD", nombre)
    return any(unicodedata.category(letra) == "Mn" for letra in descompuesto)


def _solo_inicial_mayuscula(nombre: str) -> bool:
    if not nombre or not nombre[0].isupper():
        return False
    return nombre[1:] == nombre[1:].lower()


def _normalizar_nombre(nombre: str) -> str:
    return nombre[0].upper() + nombre[1:].lower()


def _forma_del_grupo(formas: list[str]) -> str:
    """La grafía con tildes y, a igualdad, la de una sola mayúscula inicial."""
    con_tilde = [forma for forma in formas if _tiene_tilde(forma)] or formas
    con_inicial = [forma for forma in con_tilde if _solo_inicial_mayuscula(forma)]
    if con_inicial:
        return con_inicial[0]
    return _normalizar_nombre(con_tilde[0])


def elegir_nombre_comun_es(nombres: list[dict]) -> str | None:
    """Elige el nombre en español. En la tabla se guardan todas las grafías tal como vienen.

    Antes de contar, agrupa las que coinciden sin tildes ni mayúsculas y suma sus fuentes.
    Gana el grupo con `preferred` o, si no hay ninguno, el de más fuentes. Dentro del grupo
    se queda la forma con tildes y, a igualdad, la que solo lleva mayúscula en la primera
    letra. Si ninguna la cumple, la primera letra pasa a mayúscula y el resto a minúscula.
    """
    grupos: dict[str, dict[str, object]] = {}
    orden: list[str] = []
    for fila in nombres:
        if str(fila.get("language") or "").lower() != "spa":
            continue
        visible = str(fila.get("vernacularName") or "").strip()
        if not visible:
            continue
        clave = _clave_nombre(visible)
        if clave not in grupos:
            grupos[clave] = {"formas": [], "fuentes": set(), "preferred": False}
            orden.append(clave)
        grupo = grupos[clave]
        formas = grupo["formas"]
        assert isinstance(formas, list)
        if visible not in formas:
            formas.append(visible)
        fuentes = grupo["fuentes"]
        assert isinstance(fuentes, set)
        fuentes.add(str(fila.get("source") or "").strip() or "Sin fuente")
        if fila.get("preferred") is True:
            grupo["preferred"] = True
    if not orden:
        return None
    preferidos = [clave for clave in orden if grupos[clave]["preferred"]]
    candidatos = preferidos or orden

    def _puntuacion(clave: str) -> tuple[int, int]:
        fuentes = grupos[clave]["fuentes"]
        assert isinstance(fuentes, set)
        return (len(fuentes), -orden.index(clave))

    ganador = max(candidatos, key=_puntuacion)
    formas = grupos[ganador]["formas"]
    assert isinstance(formas, list)
    return _forma_del_grupo(formas)


class ClienteGbif:
    """Cliente de las tres lecturas de especie que usa la ingesta y el enriquecimiento."""

    def __init__(self, sesion: requests.Session | None = None, timeout: float = 30) -> None:
        self.sesion = sesion or crear_sesion()
        self.timeout = timeout
        self.llamadas = 0
        self.sesion.hooks["response"].append(self._contar_respuesta)

    def _contar_respuesta(self, _respuesta: requests.Response, *_args: object, **_kwargs: object) -> None:
        self.llamadas += 1

    def match_especie(self, nombre: str) -> dict:
        """GET /v1/species/match?name=."""
        respuesta = self.sesion.get(
            f"{GBIF_API}/species/match",
            params={"name": nombre},
            timeout=self.timeout,
        )
        respuesta.raise_for_status()
        datos = respuesta.json()
        return datos if isinstance(datos, dict) else {}

    def iucn(self, taxon_key: int) -> str:
        """Categoría global. 404 o cuerpo vacío devuelven NE."""
        respuesta = self.sesion.get(
            f"{GBIF_API}/species/{int(taxon_key)}/iucnRedListCategory",
            timeout=self.timeout,
        )
        if respuesta.status_code == 404:
            return "NE"
        respuesta.raise_for_status()
        if not respuesta.content or not respuesta.text.strip():
            return "NE"
        return codigo_iucn(respuesta.json())

    def vernaculos(self, taxon_key: int) -> list[dict]:
        """Nombres en español, catalán, gallego, euskera y portugués, página a página."""
        offset = 0
        limite = 300
        guardados: list[dict] = []
        while offset < 20000:
            respuesta = self.sesion.get(
                f"{GBIF_API}/species/{int(taxon_key)}/vernacularNames",
                params={"limit": limite, "offset": offset},
                timeout=self.timeout,
            )
            respuesta.raise_for_status()
            pagina = respuesta.json()
            if not isinstance(pagina, dict):
                break
            resultados = pagina.get("results") or []
            for fila in resultados:
                if not isinstance(fila, dict):
                    continue
                idioma = str(fila.get("language") or "").lower()
                if idioma in IDIOMAS_VERNACULOS and str(fila.get("vernacularName") or "").strip():
                    guardados.append(fila)
            if pagina.get("endOfRecords", True) or not resultados:
                break
            offset += int(pagina.get("limit") or limite)
        return guardados


def _sesion_catalogo() -> requests.Session:
    """Sesión corta para el listado de especies: un reintento y sin esperar Retry-After."""
    session = requests.Session()
    session.headers.update({"User-Agent": "BiodiversidadGBIF/1.0", "Accept": "application/json"})
    retry = Retry(
        total=1,
        backoff_factor=0.3,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        respect_retry_after_header=False,
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def _alternar_por_clase(especies: list[dict], orden_clases: tuple[str, ...]) -> list[dict]:
    """Una especie de cada clase en cada vuelta, para que las aves no ocupen toda la tabla."""
    grupos: dict[str, list[dict]] = {}
    for especie in especies:
        grupos.setdefault(especie.get("clase") or "", []).append(especie)
    for grupo in grupos.values():
        grupo.sort(key=lambda fila: fila["ocurrencias_con_coordenadas"], reverse=True)
    orden = [clase for clase in orden_clases if grupos.get(clase)]
    orden.extend(clase for clase in grupos if clase not in orden)
    mezcla: list[dict] = []
    while any(grupos[clase] for clase in orden):
        for clase in orden:
            if grupos[clase]:
                mezcla.append(grupos[clase].pop(0))
    return mezcla


def listar_especies_con_coordenadas(
    paises: list[str] | None = None,
    year_range: str | None = None,
    limite: int = ESPECIES_POR_CLASE,
    on_progreso=None,
    event_date: str | None = None,
) -> list[dict]:
    """Especies con coordenadas: cinco de cada clase, no solo las más numerosas.

    La clave de cada clase sale de GET /v1/species/match?rank=CLASS.
    Las especies, de GET /v1/occurrence/search con classKey, facet=speciesKey
    y hasCoordinate=true. year_range y event_date se añaden a esa búsqueda si vienen rellenos.
    El nombre y la familia salen de GET /v1/species/{speciesKey}.
    """
    paises_consulta = list(paises or ["ES", "PT"])
    sesion = _sesion_catalogo()

    def aviso(mensaje: str) -> None:
        if on_progreso is not None:
            on_progreso(mensaje)

    def parametros_base() -> list[tuple[str, str]]:
        base = [("limit", "0"), ("hasCoordinate", "true")]
        base.extend(("country", pais) for pais in paises_consulta)
        if year_range:
            base.append(("year", year_range))
        if event_date:
            base.append(("eventDate", event_date))
        return base

    pendientes: list[tuple[str, int]] = []
    vistos: set[str] = set()
    for indice_clase, nombre_clase in enumerate(CLASES_A_MOSTRAR, start=1):
        aviso(f"Clase {indice_clase}/{len(CLASES_A_MOSTRAR)}: {nombre_clase}")
        try:
            coincidencia = sesion.get(
                f"{GBIF_API}/species/match",
                params={"name": nombre_clase, "rank": "CLASS", "strict": "true"},
                timeout=12,
            )
            coincidencia.raise_for_status()
        except requests.RequestException as exc:
            aviso(f"{nombre_clase}: no se pudo resolver la clase ({type(exc).__name__}). Se omite.")
            continue
        taxon_clase = coincidencia.json()
        clave_clase = taxon_clase.get("usageKey")
        if not clave_clase or str(taxon_clase.get("rank", "")).upper() != "CLASS":
            aviso(f"{nombre_clase}: GBIF no devolvió una clase. Se omite.")
            continue
        try:
            busqueda = sesion.get(
                f"{GBIF_API}/occurrence/search",
                params=[
                    *parametros_base(),
                    ("classKey", str(clave_clase)),
                    ("facet", "speciesKey"),
                    ("facetLimit", str(limite)),
                ],
                timeout=20,
            )
            busqueda.raise_for_status()
        except requests.RequestException as exc:
            aviso(f"{nombre_clase}: la faceta de ocurrencias no respondió ({type(exc).__name__}). Se omite.")
            continue
        faceta_especies = busqueda.json().get("facets") or []
        conteos = faceta_especies[0].get("counts", []) if faceta_especies else []
        for item in conteos:
            clave = str(item.get("name") or "")
            if not clave or clave in vistos:
                continue
            vistos.add(clave)
            pendientes.append((clave, int(item.get("count") or 0)))

    aviso(f"Nombres de {len(pendientes)} especies")

    def ficha_especie(clave: str, total: int) -> dict | None:
        try:
            ficha = requests.get(
                f"{GBIF_API}/species/{clave}",
                timeout=12,
                headers={"User-Agent": "BiodiversidadGBIF/1.0", "Accept": "application/json"},
            )
            ficha.raise_for_status()
        except requests.RequestException:
            return None
        taxon = ficha.json()
        nombre = taxon.get("canonicalName") or taxon.get("scientificName") or clave
        return {
            "nombre_cientifico": nombre,
            "clase": taxon.get("class") or "",
            "familia": taxon.get("family") or "",
            "taxon_key": int(clave),
            "ocurrencias_con_coordenadas": total,
            "endpoint": f"{GBIF_API}/species/{clave}",
        }

    with ThreadPoolExecutor(max_workers=8) as pool:
        fichas = list(pool.map(lambda par: ficha_especie(*par), pendientes))
    omitidas = sum(1 for ficha in fichas if ficha is None)
    if omitidas:
        aviso(f"{omitidas} especies no respondieron y se omiten.")
    especies = [ficha for ficha in fichas if ficha is not None]
    return _alternar_por_clase(especies, CLASES_A_MOSTRAR)

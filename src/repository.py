from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Sequence

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, defer, joinedload

from licencias import licencia_de_raw
from models import Dataset, Ingesta, NombreVernaculo, Ocurrencia, Organizacion, Taxon

CATEGORIAS_AMENAZADAS = ("CR", "EN", "VU")
DIAS_ENTRE_ENRIQUECIMIENTOS = 30


def _desde_fecha(cota: date):
    """Incluye el día indicado. Un registro sin mes o día solo entra si su año es posterior."""
    return or_(
        Ocurrencia.year > cota.year,
        and_(Ocurrencia.year == cota.year, Ocurrencia.month > cota.month),
        and_(
            Ocurrencia.year == cota.year,
            Ocurrencia.month == cota.month,
            Ocurrencia.day >= cota.day,
        ),
    )


def longitud_de_lista(session: Session, columna, ruta: str):
    """Cuántos elementos tiene el array JSON de `ruta`. MySQL: JSON_LENGTH. SQLite: json_array_length."""
    if session.get_bind().dialect.name == "sqlite":
        return func.json_array_length(columna, ruta)
    return func.json_length(func.json_extract(columna, ruta))


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _entero(valor: Any) -> int | None:
    if valor is None or valor == "":
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def claves_taxon_y_especie(registro: dict[str, Any]) -> tuple[int | None, int | None]:
    """taxonKey (o acceptedTaxonKey) y speciesKey de un registro de GBIF."""
    taxon = _entero(registro.get("taxonKey"))
    if taxon is None:
        taxon = _entero(registro.get("acceptedTaxonKey"))
    return taxon, _entero(registro.get("speciesKey"))


def _valor_vacio(valor: Any) -> bool:
    if valor is None:
        return True
    if isinstance(valor, str) and valor.strip() == "":
        return True
    if isinstance(valor, (list, dict)) and len(valor) == 0:
        return True
    return False


def fusionar_media(existente: list | None, nuevo: list | None) -> list:
    """Une ítems de media por identifier; un campo con valor no cae ante uno vacío."""
    viejos = [m for m in (existente or []) if isinstance(m, dict)]
    nuevos = [m for m in (nuevo or []) if isinstance(m, dict)]
    if not nuevos:
        return list(viejos)
    if not viejos:
        return list(nuevos)
    por_id: dict[str, dict] = {}
    orden: list[str] = []
    for item in viejos + nuevos:
        clave = str(item.get("identifier") or item.get("references") or id(item))
        if clave not in por_id:
            por_id[clave] = dict(item)
            orden.append(clave)
            continue
        base = por_id[clave]
        for campo, valor in item.items():
            if _valor_vacio(valor):
                continue
            if _valor_vacio(base.get(campo)):
                base[campo] = valor
            else:
                base[campo] = valor
    return [por_id[c] for c in orden]


def fusionar_raw_json(existente: dict[str, Any] | None, nuevo: dict[str, Any] | None) -> dict[str, Any]:
    """Al reimportar, un campo con valor no se sustituye por vacío."""
    if not nuevo:
        return dict(existente or {})
    if not existente:
        return dict(nuevo)
    salida = dict(existente)
    for campo, valor in nuevo.items():
        if campo == "media":
            salida[campo] = fusionar_media(existente.get("media"), valor if isinstance(valor, list) else None)
            continue
        if _valor_vacio(valor):
            continue
        salida[campo] = valor
    return salida


def fusionar_fila_ocurrencia(previa: Ocurrencia, propuesta: dict[str, Any]) -> dict[str, Any]:
    """Conserva columnas ya rellenadas si la importación nueva las trae vacías."""
    salida = dict(propuesta)
    for campo, valor in propuesta.items():
        if campo in {"occurrence_key", "updated_at", "raw_json", "issues"}:
            continue
        if not _valor_vacio(valor):
            continue
        antiguo = getattr(previa, campo, None)
        if not _valor_vacio(antiguo):
            salida[campo] = antiguo
    return salida


def clausula_perro():
    """Perro: el epíteto específico o el infraespecífico es familiaris."""
    epiteto = func.lower(func.coalesce(Ocurrencia.specific_epithet, ""))
    infra = func.lower(func.coalesce(Ocurrencia.infraspecific_epithet, ""))
    return or_(epiteto == "familiaris", infra == "familiaris")


def clausula_lobo():
    """Lobo: epíteto lupus y el infraespecífico vacío o distinto de familiaris."""
    epiteto = func.lower(func.coalesce(Ocurrencia.specific_epithet, ""))
    infra = func.lower(func.coalesce(Ocurrencia.infraspecific_epithet, ""))
    return and_(epiteto == "lupus", infra != "familiaris")


def _como_dict(valor: Any) -> dict | None:
    if isinstance(valor, str):
        try:
            valor = json.loads(valor)
        except json.JSONDecodeError:
            return None
    return valor if isinstance(valor, dict) else None


def _propuesta_canonical(registro: dict[str, Any], clave: int) -> tuple[int, str] | None:
    """Prioridad: campo species de la ficha de especie, luego epítetos, luego el recorte."""
    taxon, especie = claves_taxon_y_especie(registro)
    if clave not in {taxon, especie}:
        return None
    if clave == especie:
        species = _nombre(registro.get("species"))
        if species:
            return 3, species
    if clave == taxon or clave == especie:
        compuesto = _canonical_de_epitetos(registro)
        if compuesto:
            return 2, compuesto
    limpio = canonical_sin_autor(_nombre(registro.get("scientificName")))
    if limpio:
        return 1, limpio
    return None


def _nombre(*candidatos: Any) -> str:
    for candidato in candidatos:
        if isinstance(candidato, str) and candidato.strip():
            return candidato.strip()
    return ""


def canonical_sin_autor(scientific_name: str) -> str:
    """Quita la cita del autor: lo que va tras el último epíteto en minúscula.

    «Talpa occidentalis Cabrera, 1907» queda en «Talpa occidentalis».
    «Meles meles (Linnaeus, 1758)» queda en «Meles meles».
    """
    texto = (scientific_name or "").strip()
    if not texto:
        return ""
    tokens = texto.split()
    ultimo = -1
    for indice, token in enumerate(tokens):
        limpio = token.strip("()[],.;:")
        if limpio and limpio[0].islower():
            ultimo = indice
    if ultimo < 0:
        return texto
    return " ".join(tokens[: ultimo + 1])


def _canonical_de_epitetos(registro: dict[str, Any]) -> str:
    """genericName + specificEpithet, y el infraespecífico si viene."""
    genero = _nombre(registro.get("genericName"))
    especifico = _nombre(registro.get("specificEpithet"))
    if not genero or not especifico:
        return ""
    partes = [genero, especifico]
    infra = _nombre(registro.get("infraspecificEpithet"))
    if infra:
        partes.append(infra)
    return " ".join(partes)


def canonical_para_ficha(registro: dict[str, Any], clave: int) -> str:
    """Nombre sin autor para la ficha `clave` a partir de una ocurrencia.

    Si la ficha es la del speciesKey, manda el campo species. Si es la del
    taxonKey, se compone con los epítetos. Si falta todo, se recorta scientificName.
    """
    taxon, especie = claves_taxon_y_especie(registro)
    if clave == especie:
        species = _nombre(registro.get("species"))
        if species:
            return species
    if clave == taxon or clave == especie:
        compuesto = _canonical_de_epitetos(registro)
        if compuesto:
            return compuesto
    return canonical_sin_autor(_nombre(registro.get("scientificName")))


def _fila_taxon_minima(registro: dict[str, Any], clave: int) -> dict[str, Any]:
    nombre = _nombre(registro.get("scientificName"), registro.get("species")) or str(clave)
    canonico = _canonical_de_epitetos(registro) or canonical_sin_autor(nombre)
    return {
        "taxon_key": clave,
        "scientific_name": nombre,
        "canonical_name": canonico or None,
        "taxon_rank": registro.get("taxonRank"),
        "taxonomic_status": registro.get("taxonomicStatus"),
        "kingdom": registro.get("kingdom"),
        "phylum": registro.get("phylum"),
        "class_name": registro.get("class"),
        "order_name": registro.get("order"),
        "family": registro.get("family"),
        "genus": registro.get("genus"),
        "species": registro.get("species"),
    }


def _fila_especie_minima(registro: dict[str, Any], clave: int) -> dict[str, Any]:
    nombre = _nombre(registro.get("species"), registro.get("scientificName")) or str(clave)
    canonico = _nombre(registro.get("species")) or _canonical_de_epitetos(registro) or canonical_sin_autor(nombre)
    return {
        "taxon_key": clave,
        "scientific_name": nombre,
        "canonical_name": canonico or None,
        "taxon_rank": "SPECIES",
        "taxonomic_status": "ACCEPTED",
        "kingdom": registro.get("kingdom"),
        "phylum": registro.get("phylum"),
        "class_name": registro.get("class"),
        "order_name": registro.get("order"),
        "family": registro.get("family"),
        "genus": registro.get("genus"),
        "species": registro.get("species"),
    }


def _claves_de_familia(familia: str):
    consulta = select(Taxon.taxon_key)
    if familia == "Sin familia":
        return consulta.where(or_(Taxon.family.is_(None), Taxon.family == ""))
    return consulta.where(Taxon.family == familia)


def _claves_de_clase(clase: str):
    return select(Taxon.taxon_key).where(Taxon.class_name == clase)


def _especie_listable():
    """SPECIES o sin rango, y ACCEPTED, DOUBTFUL o sin estado. Fuera: sinónimos y subespecies."""
    rango = func.upper(func.coalesce(Taxon.taxon_rank, ""))
    estado = func.upper(func.coalesce(Taxon.taxonomic_status, ""))
    return and_(
        or_(rango == "SPECIES", rango == ""),
        or_(estado == "ACCEPTED", estado == "DOUBTFUL", estado == ""),
    )


def _especie_enriquecible():
    """Solo SPECIES con estado ACCEPTED o vacío. Un sinónimo o una subespecie no se pide a GBIF."""
    rango = func.upper(func.coalesce(Taxon.taxon_rank, ""))
    estado = func.upper(func.coalesce(Taxon.taxonomic_status, ""))
    return and_(rango == "SPECIES", or_(estado == "ACCEPTED", estado == ""))


def taxon_enriquecible(taxon: Taxon) -> bool:
    """La misma regla que `_especie_enriquecible`, sobre la ficha ya cargada."""
    rango = (taxon.taxon_rank or "").strip().upper()
    estado = (taxon.taxonomic_status or "").strip().upper()
    return rango == "SPECIES" and estado in {"ACCEPTED", ""}


def _hasta_fecha(cota: date):
    """Incluye el día indicado. Un registro sin mes o día solo entra si su año es anterior."""
    return or_(
        Ocurrencia.year < cota.year,
        and_(Ocurrencia.year == cota.year, Ocurrencia.month < cota.month),
        and_(
            Ocurrencia.year == cota.year,
            Ocurrencia.month == cota.month,
            Ocurrencia.day <= cota.day,
        ),
    )


class BiodiversidadRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _upsert(self, modelo, filas: dict[str, Any] | list[dict[str, Any]], columnas_a_actualizar: Sequence[str]) -> None:
        """Inserta o actualiza según el dialecto. Las columnas no listadas se quedan como estaban."""
        if not filas:
            return
        dialecto = self.session.get_bind().dialect.name
        claves = [columna.name for columna in modelo.__table__.primary_key.columns]
        if dialecto == "mysql":
            stmt = mysql_insert(modelo).values(filas)
            stmt = stmt.on_duplicate_key_update(**{nombre: getattr(stmt.inserted, nombre) for nombre in columnas_a_actualizar})
        elif dialecto == "sqlite":
            stmt = sqlite_insert(modelo).values(filas)
            stmt = stmt.on_conflict_do_update(
                index_elements=claves,
                set_={nombre: getattr(stmt.excluded, nombre) for nombre in columnas_a_actualizar},
            )
        else:
            raise RuntimeError(f"No hay upsert para el dialecto {dialecto}")
        self.session.execute(stmt)

    def _insertar_si_no_existe(self, modelo, filas: list[dict[str, Any]]) -> None:
        """Inserta y, si la clave ya existe, no cambia la fila."""
        if not filas:
            return
        dialecto = self.session.get_bind().dialect.name
        claves = [columna.name for columna in modelo.__table__.primary_key.columns]
        if dialecto == "mysql":
            stmt = mysql_insert(modelo).values(filas)
            stmt = stmt.on_duplicate_key_update(**{nombre: getattr(stmt.inserted, nombre) for nombre in claves})
        elif dialecto == "sqlite":
            stmt = sqlite_insert(modelo).values(filas)
            stmt = stmt.on_conflict_do_nothing(index_elements=claves)
        else:
            raise RuntimeError(f"No hay inserción para el dialecto {dialecto}")
        self.session.execute(stmt)

    # ------------------------------------------------------------------
    # INGESTA IDEMPOTENTE (UPSERT POR CLAVE PRIMARIA)
    # ------------------------------------------------------------------
    def upsert_taxon(self, taxon_data: dict[str, Any]) -> None:
        self._upsert(
            Taxon,
            {
                "taxon_key": taxon_data["usageKey"],
                "scientific_name": taxon_data.get("scientificName", ""),
                "canonical_name": taxon_data.get("canonicalName"),
                "taxon_rank": taxon_data.get("rank"),
                "taxonomic_status": taxon_data.get("status"),
                "kingdom": taxon_data.get("kingdom"),
                "phylum": taxon_data.get("phylum"),
                "class_name": taxon_data.get("class"),
                "order_name": taxon_data.get("order"),
                "family": taxon_data.get("family"),
                "genus": taxon_data.get("genus"),
                "species": taxon_data.get("species"),
                "raw_json": taxon_data,
            },
            ("scientific_name", "canonical_name", "taxonomic_status", "raw_json"),
        )

    def enriquecer_taxon(self, taxon_key: int, cliente: Any, forzar: bool = False) -> bool:
        """Pide la categoría global y los nombres comunes. False si no toca pedirlo.

        Solo un taxón SPECIES con estado ACCEPTED, o sin estado, genera llamadas.
        Una subespecie o un sinónimo se salta: en la interfaz hereda la categoría
        de su especie por `species_key`. Las llamadas HTTP van antes de escribir.
        Si fallan, `enriquecido_en` no cambia. Un enriquecimiento de menos de 30 días
        se salta, salvo que `forzar` sea verdadero.
        """
        taxon = self.session.get(Taxon, int(taxon_key))
        if taxon is None or not taxon_enriquecible(taxon):
            return False
        if not forzar and taxon.enriquecido_en is not None:
            momento = taxon.enriquecido_en
            if momento.tzinfo is not None:
                momento = momento.astimezone(timezone.utc).replace(tzinfo=None)
            if _ahora_utc() - momento < timedelta(days=DIAS_ENTRE_ENRIQUECIMIENTOS):
                return False
        categoria = cliente.iucn(taxon.taxon_key)
        nombres = cliente.vernaculos(taxon.taxon_key)
        from gbif_cliente import elegir_nombre_comun_es

        taxon.iucn_categoria = categoria
        taxon.nombre_comun_es = elegir_nombre_comun_es(nombres)
        taxon.enriquecido_en = _ahora_utc()
        self.session.execute(delete(NombreVernaculo).where(NombreVernaculo.taxon_key == taxon.taxon_key))
        for fila in nombres:
            fuente = str(fila.get("source") or "").strip() or None
            self.session.add(
                NombreVernaculo(
                    taxon_key=taxon.taxon_key,
                    nombre=str(fila["vernacularName"]).strip()[:255],
                    idioma=str(fila.get("language") or "").lower()[:3],
                    fuente=fuente[:255] if fuente else None,
                )
            )
        return True

    def recalcular_nombres_comunes(self) -> int:
        """Vuelve a elegir nombre_comun_es con los vernáculos ya guardados. No llama a GBIF."""
        from gbif_cliente import elegir_nombre_comun_es

        cambiados = 0
        taxones = list(self.session.scalars(select(Taxon.taxon_key)))
        for clave in taxones:
            filas = list(
                self.session.scalars(select(NombreVernaculo).where(NombreVernaculo.taxon_key == int(clave)))
            )
            if not filas:
                continue
            payload = [
                {"vernacularName": fila.nombre, "language": fila.idioma, "source": fila.fuente or ""}
                for fila in filas
            ]
            elegido = elegir_nombre_comun_es(payload)
            taxon = self.session.get(Taxon, int(clave))
            if taxon is None or taxon.nombre_comun_es == elegido:
                continue
            taxon.nombre_comun_es = elegido
            cambiados += 1
        return cambiados

    def anotar_ingesta(
        self,
        taxon_key: int,
        filtros: dict[str, Any],
        total_gbif: int,
        descargados: int,
        inicio: datetime,
        fin: datetime,
        estado: str,
        *,
        nuevos: int | None = None,
        actualizados: int | None = None,
        mensaje_error: str | None = None,
        metodo: str | None = None,
        doi: str | None = None,
        trozos: list | None = None,
    ) -> int:
        """Deja constancia de una descarga. Las anteriores a esta tabla no tienen fila."""
        fila = Ingesta(
            taxon_key=int(taxon_key),
            filtros=filtros,
            total_gbif=int(total_gbif),
            descargados=int(descargados),
            inicio=inicio,
            fin=fin,
            estado=estado,
            nuevos=nuevos,
            actualizados=actualizados,
            mensaje_error=mensaje_error,
            metodo=metodo,
            doi=doi,
            trozos=trozos,
        )
        self.session.add(fila)
        self.session.flush()
        return int(fila.id)

    def especies_truncadas(self, filtro) -> list[tuple[int, str]]:
        """Especies cuya última ingesta de ese ámbito bajó menos registros de los que anuncia GBIF.

        Una especie sin fila se queda fuera: es «sin información de truncado», no una descarga cortada.
        """
        return [especie for especie, estado in self._estado_de_ingesta(filtro) if estado == "truncada"]

    def especies_sin_informacion_de_truncado(self, filtro) -> list[tuple[int, str]]:
        """Especies del filtro que no tienen ninguna ingesta de ese ámbito."""
        return [especie for especie, estado in self._estado_de_ingesta(filtro) if estado == "sin_informacion"]

    def _estado_de_ingesta(self, filtro) -> list[tuple[tuple[int, str], str]]:
        from descarga import ambito_cubre, grupo_cubre_especie

        especie = func.coalesce(Ocurrencia.species_key, Ocurrencia.taxon_key)
        rango = func.upper(func.coalesce(Taxon.taxon_rank, ""))
        estado = func.upper(func.coalesce(Taxon.taxonomic_status, ""))
        consulta = (
            select(
                especie,
                Taxon.canonical_name,
                Taxon.scientific_name,
                Taxon.class_name,
                Taxon.order_name,
                Taxon.family,
            )
            .select_from(Ocurrencia)
            .join(Taxon, Taxon.taxon_key == especie)
            .where(and_(rango == "SPECIES", estado == "ACCEPTED"))
            .distinct()
        )
        from kpis.filtros import aplicar

        especies = list(self.session.execute(aplicar(consulta, self.session, filtro)))
        ingestas = list(self.session.scalars(select(Ingesta).order_by(Ingesta.id.desc())))
        salida: list[tuple[tuple[int, str], str]] = []
        for clave, canonico, cientifico, clase, orden, familia in especies:
            if clave is None:
                continue
            nombre = canonico or cientifico or str(clave)
            ultima = None
            for ingesta in ingestas:
                if not grupo_cubre_especie(ingesta.filtros, ingesta.taxon_key, clase, orden, familia, int(clave)):
                    continue
                if not ambito_cubre(ingesta.filtros, filtro):
                    continue
                ultima = ingesta
                break
            if ultima is None:
                salida.append(((int(clave), nombre), "sin_informacion"))
            elif ultima.descargados < ultima.total_gbif:
                salida.append(((int(clave), nombre), "truncada"))
            else:
                salida.append(((int(clave), nombre), "completa"))
        return salida

    def listar_claves_a_enriquecer(self) -> list[int]:
        """Especies aceptadas, o sin estado. No incluye sinónimos ni subespecies."""
        return [int(clave) for clave in self.session.scalars(select(Taxon.taxon_key).where(_especie_enriquecible()))]

    def upsert_taxones_desde_ocurrencias(self, registros: list[dict[str, Any]]) -> int:
        """Crea una ficha mínima por cada taxonKey y speciesKey que aún no exista.

        La fila del taxonKey guarda el taxonomicStatus del registro (SYNONYM en
        Canis familiaris). La de speciesKey se crea como ACCEPTED y SPECIES, y
        solo si esa clave no está ya en el lote ni en la base. Una ficha que
        vino de la búsqueda taxonómica del GBIF Backbone no se pisa.
        """
        propuestas: dict[int, dict[str, Any]] = {}
        for registro in registros:
            if not isinstance(registro, dict):
                continue
            taxon, _especie = claves_taxon_y_especie(registro)
            if taxon is not None and taxon not in propuestas:
                propuestas[taxon] = _fila_taxon_minima(registro, taxon)
        for registro in registros:
            if not isinstance(registro, dict):
                continue
            _taxon, especie = claves_taxon_y_especie(registro)
            if especie is not None and especie not in propuestas:
                propuestas[especie] = _fila_especie_minima(registro, especie)
        if not propuestas:
            return 0
        ya = self._claves_presentes(Taxon.taxon_key, set(propuestas))
        nuevas = [fila for clave, fila in propuestas.items() if clave not in ya]
        self._insertar_si_no_existe(Taxon, nuevas)
        return len(nuevas)

    def rellenar_canonical_vacios(self, simular: bool = False, tamano: int = 400) -> dict[str, int]:
        """Rellena canonical_name vacío con el raw_json de las ocurrencias de esa ficha.

        No pisa un nombre que ya existe. Con simular solo cuenta. Se puede repetir.
        """
        vacio = or_(Taxon.canonical_name.is_(None), Taxon.canonical_name == "")
        claves = [int(clave) for clave in self.session.scalars(select(Taxon.taxon_key).where(vacio))]
        antes = len(claves)
        mejores: dict[int, tuple[int, str]] = {}
        pendientes = set(claves)
        for inicio in range(0, len(claves), tamano):
            lote = claves[inicio : inicio + tamano]
            consulta = select(Ocurrencia.taxon_key, Ocurrencia.species_key, Ocurrencia.raw_json).where(
                or_(Ocurrencia.taxon_key.in_(lote), Ocurrencia.species_key.in_(lote))
            )
            for taxon_key, species_key, crudo in self.session.execute(consulta):
                registro = _como_dict(crudo)
                if registro is None:
                    continue
                for clave in {taxon_key, species_key}:
                    if clave not in pendientes:
                        continue
                    propuesta = _propuesta_canonical(registro, int(clave))
                    if propuesta is None:
                        continue
                    previa = mejores.get(int(clave))
                    if previa is None or propuesta[0] > previa[0]:
                        mejores[int(clave)] = propuesta
        if simular:
            return {"antes": antes, "despues": antes - len(mejores), "rellenados": len(mejores)}
        for inicio in range(0, len(claves), tamano):
            lote = [clave for clave in claves[inicio : inicio + tamano] if clave in mejores]
            if not lote:
                continue
            for ficha in self.session.scalars(select(Taxon).where(Taxon.taxon_key.in_(lote))):
                if (ficha.canonical_name or "").strip():
                    continue
                propuesta = mejores.get(int(ficha.taxon_key))
                if propuesta:
                    ficha.canonical_name = propuesta[1]
        self.session.flush()
        despues = int(self.session.scalar(select(func.count()).select_from(Taxon).where(vacio)) or 0)
        return {"antes": antes, "despues": despues, "rellenados": len(mejores)}

    def upsert_organizaciones(self, lista_orgs: list[dict[str, Any]]) -> None:
        if not lista_orgs:
            return
        filas = [
            {
                "organization_key": o["key"],
                "title": o.get("title", "Sin título"),
                "country": o.get("country"),
                "city": o.get("city"),
                "latitude": o.get("latitude"),
                "longitude": o.get("longitude"),
                "homepage": (o.get("homepage") or [None])[0] if isinstance(o.get("homepage"), list) else o.get("homepage"),
                "raw_json": o,
            }
            for o in lista_orgs
            if o.get("key")
        ]
        self._upsert(Organizacion, filas, ("title", "country", "city", "raw_json"))

    def upsert_datasets(self, lista_datasets: list[dict[str, Any]]) -> None:
        if not lista_datasets:
            return
        filas = [
            {
                "dataset_key": d["key"],
                "organization_key": d.get("publishingOrganizationKey"),
                "title": d.get("title", "Sin título"),
                "dataset_type": d.get("type"),
                "license": d.get("license"),
                "doi": d.get("doi"),
                "raw_json": d,
            }
            for d in lista_datasets
            if d.get("key")
        ]
        self._upsert(Dataset, filas, ("organization_key", "title", "license", "doi", "raw_json"))

    def upsert_ocurrencias(self, registros_crudos: list[dict[str, Any]], tamano_lote: int = 250) -> int:
        if not registros_crudos:
            return 0
        from kpis.catalogo_issues import unir_codigos

        from datetime import datetime, timezone

        self.upsert_taxones_desde_ocurrencias(registros_crudos)
        ahora = datetime.now(timezone.utc).replace(tzinfo=None)
        claves = [int(r["key"]) for r in registros_crudos if r.get("key")]
        existentes = self._ocurrencias_por_clave(claves)
        filas = []
        for r in registros_crudos:
            key = r.get("key")
            if not key:
                continue
            previa = existentes.get(int(key))
            raw_previo = previa.raw_json if previa is not None else None
            raw = fusionar_raw_json(raw_previo if isinstance(raw_previo, dict) else None, r)
            gadm = raw.get("gadm") or r.get("gadm") or {}
            taxon, especie = claves_taxon_y_especie(raw)
            propuesta = {
                "occurrence_key": key,
                "taxon_key": taxon,
                "species_key": especie,
                "dataset_key": raw.get("datasetKey"),
                "organization_key": raw.get("publishingOrgKey"),
                "scientific_name": raw.get("scientificName"),
                "accepted_scientific_name": raw.get("acceptedScientificName"),
                "taxon_rank": raw.get("taxonRank"),
                "specific_epithet": raw.get("specificEpithet"),
                "infraspecific_epithet": raw.get("infraspecificEpithet"),
                "country_code": raw.get("countryCode"),
                "state_province": raw.get("stateProvince"),
                "comunidad_gadm": (gadm.get("level1") or {}).get("name"),
                "provincia_gadm": (gadm.get("level2") or {}).get("name"),
                "municipio_gadm": (gadm.get("level3") or {}).get("name"),
                "locality": raw.get("locality"),
                "decimal_latitude": raw.get("decimalLatitude"),
                "decimal_longitude": raw.get("decimalLongitude"),
                "coordinate_uncertainty_m": raw.get("coordinateUncertaintyInMeters"),
                "event_date": raw.get("eventDate"),
                "year": raw.get("year"),
                "month": raw.get("month"),
                "day": raw.get("day"),
                "basis_of_record": raw.get("basisOfRecord"),
                "occurrence_status": raw.get("occurrenceStatus"),
                "vitality": raw.get("vitality"),
                "individual_count": raw.get("individualCount"),
                "sex": raw.get("sex"),
                "life_stage": raw.get("lifeStage"),
                "recorded_by": raw.get("recordedBy"),
                "identified_by": raw.get("identifiedBy"),
                "catalog_number": raw.get("catalogNumber"),
                "institution_code": raw.get("institutionCode"),
                "license": raw.get("license") or raw.get("licence"),
                "licencia": licencia_de_raw(raw),
                "gbif_url": f"https://www.gbif.org/occurrence/{key}",
                "issues": unir_codigos(raw),
                "raw_json": raw,
                "updated_at": ahora,
            }
            if previa is not None:
                propuesta = fusionar_fila_ocurrencia(previa, propuesta)
            filas.append(propuesta)

        self._soltar_claves_foraneas_desconocidas(filas)

        for i in range(0, len(filas), tamano_lote):
            lote = filas[i : i + tamano_lote]
            self._upsert(
                Ocurrencia,
                lote,
                (
                    "taxon_key",
                    "species_key",
                    "accepted_scientific_name",
                    "comunidad_gadm",
                    "provincia_gadm",
                    "municipio_gadm",
                    "decimal_latitude",
                    "decimal_longitude",
                    "vitality",
                    "license",
                    "licencia",
                    "issues",
                    "raw_json",
                    "updated_at",
                ),
            )

        return len(filas)

    def _ocurrencias_por_clave(self, claves: Sequence[int]) -> dict[int, Ocurrencia]:
        if not claves:
            return {}
        salida: dict[int, Ocurrencia] = {}
        lista = [int(c) for c in claves]
        for inicio in range(0, len(lista), 500):
            lote = lista[inicio : inicio + 500]
            for occ in self.session.scalars(select(Ocurrencia).where(Ocurrencia.occurrence_key.in_(lote))):
                salida[int(occ.occurrence_key)] = occ
        return salida

    def _claves_presentes(self, columna, claves: set) -> set:
        if not claves:
            return set()
        presentes: set = set()
        lista = list(claves)
        for inicio in range(0, len(lista), 500):
            lote = lista[inicio : inicio + 500]
            presentes.update(self.session.scalars(select(columna).where(columna.in_(lote))).all())
        return presentes

    def _soltar_claves_foraneas_desconocidas(self, filas: list[dict[str, Any]]) -> None:
        """
        La base ya puede tener catálogo. Si una ocurrencia cita un taxón, dataset
        u organización que no está cargado, se guarda el registro con esa clave vacía.
        """
        citadas = {f["taxon_key"] for f in filas if f["taxon_key"] is not None}
        citadas.update(f["species_key"] for f in filas if f.get("species_key") is not None)
        taxones = self._claves_presentes(Taxon.taxon_key, citadas)
        datasets = self._claves_presentes(
            Dataset.dataset_key, {f["dataset_key"] for f in filas if f["dataset_key"]}
        )
        organizaciones = self._claves_presentes(
            Organizacion.organization_key, {f["organization_key"] for f in filas if f["organization_key"]}
        )

        sin_taxon = sin_especie = sin_dataset = sin_org = 0
        for fila in filas:
            if fila["taxon_key"] is not None and fila["taxon_key"] not in taxones:
                fila["taxon_key"] = None
                sin_taxon += 1
            if fila.get("species_key") is not None and fila["species_key"] not in taxones:
                fila["species_key"] = None
                sin_especie += 1
            if fila["dataset_key"] and fila["dataset_key"] not in datasets:
                fila["dataset_key"] = None
                sin_dataset += 1
            if fila["organization_key"] and fila["organization_key"] not in organizaciones:
                fila["organization_key"] = None
                sin_org += 1

        if not (sin_taxon or sin_especie or sin_dataset or sin_org):
            return

        partes = []
        if sin_taxon:
            partes.append(f"{sin_taxon} con un taxon_key que no está en taxones")
        if sin_especie:
            partes.append(f"{sin_especie} con un species_key que no está en taxones")
        if sin_dataset:
            partes.append(f"{sin_dataset} con un dataset que no está en datasets")
        if sin_org:
            partes.append(f"{sin_org} con una organización que no está en organizaciones")
        print(
            "La base ya contiene datos de catálogo. "
            + ", ".join(partes)
            + ". Esas claves se dejan vacías y la ocurrencia se inserta, o se actualiza si ya existía."
        )

    # ------------------------------------------------------------------
    # CONSULTAS ANALÍTICAS ORM (FASE B OFFLINE)
    # ------------------------------------------------------------------
    def _filtros_ocurrencias(
        self,
        paises: Sequence[str] | None,
        solo_lobo_silvestre: bool,
        anio_min: int | None,
        comunidad: str | None,
        taxon_key: int | None,
        anio_max: int | None = None,
        fecha_desde: date | None = None,
        fecha_hasta: date | None = None,
        taxon_keys: Sequence[int] | None = None,
        provincia: str | None = None,
        localidad: str | None = None,
        familia: str | None = None,
        excluir_graves: bool = False,
        excluir_duplicados: bool = False,
        solo_amenazadas: bool = False,
        clase: str | None = None,
        excluir_domesticas: bool = False,
        excluir_retirados: bool = True,
        uso: str = "todo",
    ) -> list[Any]:
        filtros: list[Any] = []
        if excluir_retirados:
            filtros.append(Ocurrencia.retirado_en.is_(None))
        if paises:
            filtros.append(Ocurrencia.country_code.in_(list(paises)))
        if taxon_keys:
            claves = tuple(taxon_keys)
            filtros.append(or_(Ocurrencia.species_key.in_(claves), Ocurrencia.taxon_key.in_(claves)))
        elif taxon_key is not None:
            filtros.append(or_(Ocurrencia.species_key == taxon_key, Ocurrencia.taxon_key == taxon_key))
        elif familia:
            filtros.append(
                or_(
                    Ocurrencia.species_key.in_(_claves_de_familia(familia)),
                    Ocurrencia.taxon_key.in_(_claves_de_familia(familia)),
                )
            )
        if clase:
            filtros.append(
                or_(
                    Ocurrencia.species_key.in_(_claves_de_clase(clase)),
                    Ocurrencia.taxon_key.in_(_claves_de_clase(clase)),
                )
            )
        if solo_lobo_silvestre:
            filtros.append(clausula_lobo())
        if fecha_desde is not None or fecha_hasta is not None:
            if fecha_desde is not None:
                filtros.append(_desde_fecha(fecha_desde))
            if fecha_hasta is not None:
                filtros.append(_hasta_fecha(fecha_hasta))
        else:
            if anio_min is not None:
                filtros.append(Ocurrencia.year >= anio_min)
            if anio_max is not None:
                filtros.append(Ocurrencia.year <= anio_max)
        if comunidad:
            filtros.append(Ocurrencia.comunidad_gadm == comunidad)
        if provincia:
            filtros.append(Ocurrencia.provincia_gadm == provincia)
        if localidad:
            filtros.append(Ocurrencia.locality.ilike(f"%{localidad}%"))
        if excluir_graves:
            from kpis.catalogo_issues import clausula_sin_graves

            filtros.append(clausula_sin_graves())
        if excluir_duplicados:
            from kpis.duplicados import claves_a_descartar

            descartadas = claves_a_descartar(self.session, filtros)
            if descartadas:
                filtros.append(Ocurrencia.occurrence_key.notin_(list(descartadas)))
        if solo_amenazadas:
            especie = func.coalesce(Ocurrencia.species_key, Ocurrencia.taxon_key)
            amenazadas = select(Taxon.taxon_key).where(Taxon.iucn_categoria.in_(CATEGORIAS_AMENAZADAS))
            filtros.append(especie.in_(amenazadas))
        if excluir_domesticas:
            from kpis.catalogo_domesticas import clausula_nombre_domestico

            filtros.append(~or_(clausula_perro(), clausula_nombre_domestico()))
        if uso == "comercial":
            from licencias import COMERCIALES

            filtros.append(Ocurrencia.licencia.in_(tuple(COMERCIALES)))
        return filtros

    def contar_ocurrencias(
        self,
        paises: Sequence[str] | None = ("ES", "PT"),
        solo_lobo_silvestre: bool = True,
        anio_min: int | None = None,
        comunidad: str | None = None,
        taxon_key: int | None = None,
        anio_max: int | None = None,
        fecha_desde: date | None = None,
        fecha_hasta: date | None = None,
        provincia: str | None = None,
        localidad: str | None = None,
        excluir_graves: bool = False,
        excluir_duplicados: bool = False,
        solo_amenazadas: bool = False,
        excluir_domesticas: bool = False,
        excluir_retirados: bool = True,
        taxon_keys: Sequence[int] | None = None,
        familia: str | None = None,
        clase: str | None = None,
        uso: str = "todo",
    ) -> int:
        """Cuenta las filas del mismo filtro que buscar_ocurrencias, sin el límite de pantalla."""
        filtros = self._filtros_ocurrencias(
            paises,
            solo_lobo_silvestre,
            anio_min,
            comunidad,
            taxon_key,
            anio_max,
            fecha_desde,
            fecha_hasta,
            taxon_keys=taxon_keys,
            provincia=provincia,
            localidad=localidad,
            familia=familia,
            excluir_graves=excluir_graves,
            excluir_duplicados=excluir_duplicados,
            solo_amenazadas=solo_amenazadas,
            clase=clase,
            excluir_domesticas=excluir_domesticas,
            excluir_retirados=excluir_retirados,
            uso=uso,
        )
        consulta = select(func.count()).select_from(Ocurrencia)
        if filtros:
            consulta = consulta.where(*filtros)
        return self.session.scalar(consulta) or 0

    def buscar_ocurrencias(
        self,
        paises: Sequence[str] | None = ("ES", "PT"),
        solo_lobo_silvestre: bool = True,
        anio_min: int | None = None,
        comunidad: str | None = None,
        taxon_key: int | None = None,
        limite: int | None = None,
        anio_max: int | None = None,
        fecha_desde: date | None = None,
        fecha_hasta: date | None = None,
        provincia: str | None = None,
        localidad: str | None = None,
        excluir_graves: bool = False,
        excluir_duplicados: bool = False,
        solo_amenazadas: bool = False,
        excluir_domesticas: bool = False,
        excluir_retirados: bool = True,
        taxon_keys: Sequence[int] | None = None,
        familia: str | None = None,
        clase: str | None = None,
        offset: int = 0,
        uso: str = "todo",
    ) -> Sequence[Ocurrencia]:
        """
        Ordena solo las claves. MySQL falla con el error 1038 si el ORDER BY
        incluye raw_json, porque el buffer de ordenación no cabe con ese JSON.
        """
        filtros = self._filtros_ocurrencias(
            paises,
            solo_lobo_silvestre,
            anio_min,
            comunidad,
            taxon_key,
            anio_max,
            fecha_desde,
            fecha_hasta,
            taxon_keys=taxon_keys,
            provincia=provincia,
            localidad=localidad,
            familia=familia,
            excluir_graves=excluir_graves,
            excluir_duplicados=excluir_duplicados,
            solo_amenazadas=solo_amenazadas,
            clase=clase,
            excluir_domesticas=excluir_domesticas,
            excluir_retirados=excluir_retirados,
            uso=uso,
        )
        if comunidad:
            orden = (
                Ocurrencia.provincia_gadm.is_(None),
                Ocurrencia.provincia_gadm.asc(),
                Ocurrencia.year.desc(),
                Ocurrencia.occurrence_key.desc(),
            )
        else:
            orden = (Ocurrencia.year.desc(), Ocurrencia.occurrence_key.desc())

        claves_stmt = select(Ocurrencia.occurrence_key)
        if filtros:
            claves_stmt = claves_stmt.where(*filtros)
        claves_stmt = claves_stmt.order_by(*orden)
        if offset and offset > 0:
            claves_stmt = claves_stmt.offset(int(offset))
        if limite:
            claves_stmt = claves_stmt.limit(limite)

        claves = list(self.session.scalars(claves_stmt).all())
        return self._cargar_por_claves(claves)

    def _cargar_por_claves(self, claves: Sequence[int]) -> list[Ocurrencia]:
        """Carga las entidades ya ordenadas, sin repetir el ORDER BY sobre el JSON."""
        if not claves:
            return []

        ocurrencias: list[Ocurrencia] = []
        for inicio in range(0, len(claves), 500):
            lote = list(claves[inicio : inicio + 500])
            stmt = (
                select(Ocurrencia)
                .options(
                    joinedload(Ocurrencia.taxon).defer(Taxon.raw_json),
                    joinedload(Ocurrencia.dataset).defer(Dataset.raw_json),
                    joinedload(Ocurrencia.organizacion).defer(Organizacion.raw_json),
                )
                .where(Ocurrencia.occurrence_key.in_(lote))
            )
            ocurrencias.extend(self.session.scalars(stmt).unique().all())

        posicion = {clave: indice for indice, clave in enumerate(claves)}
        ocurrencias.sort(key=lambda occ: posicion[occ.occurrence_key])
        return ocurrencias

    def eliminar_ocurrencia(self, occurrence_key: int) -> bool:
        """Elimina una ocurrencia local por su clave GBIF. False si no existe."""
        ocurrencia = self.session.get(Ocurrencia, int(occurrence_key))
        if ocurrencia is None:
            return False
        self.session.delete(ocurrencia)
        return True

    def resumen_conteo_tablas(self) -> dict[str, int]:
        return {
            "taxones": self.session.scalar(select(func.count()).select_from(Taxon)) or 0,
            "organizaciones": self.session.scalar(select(func.count()).select_from(Organizacion)) or 0,
            "datasets": self.session.scalar(select(func.count()).select_from(Dataset)) or 0,
            "ocurrencias": self.session.scalar(select(func.count()).select_from(Ocurrencia)) or 0,
        }

    def conteo_por_comunidad(self, pais: str = "ES") -> list[tuple[str, str, int]]:
        stmt = (
            select(
                func.coalesce(Ocurrencia.comunidad_gadm, "Sin especificar").label("region"),
                func.coalesce(Ocurrencia.basis_of_record, "N/D").label("evidencia"),
                func.count(Ocurrencia.occurrence_key).label("total"),
            )
            .where(Ocurrencia.country_code == pais)
            .group_by("region", "evidencia")
            .order_by(func.count(Ocurrencia.occurrence_key).desc())
        )
        return [(r.region, r.evidencia, r.total) for r in self.session.execute(stmt).all()]

    def listar_taxones(self) -> list[tuple[int, str]]:
        """Especies aceptadas o dudosas, o sin estado. Los sinónimos y las subespecies no salen."""
        nombre = func.coalesce(Taxon.canonical_name, Taxon.scientific_name).label("nombre")
        stmt = select(Taxon.taxon_key, nombre).where(_especie_listable()).order_by(nombre)
        return [(r.taxon_key, r.nombre) for r in self.session.execute(stmt).all()]

    def listar_taxones_con_familia(self) -> list[tuple[int, str, str | None]]:
        """El mismo recorte que listar_taxones, con la familia para las casillas de Indicadores."""
        nombre = func.coalesce(Taxon.canonical_name, Taxon.scientific_name).label("nombre")
        stmt = (
            select(Taxon.taxon_key, nombre, Taxon.family)
            .where(_especie_listable())
            .order_by(Taxon.family.is_(None), Taxon.family, nombre)
        )
        return [(r.taxon_key, r.nombre, r.family) for r in self.session.execute(stmt).all()]

    def listar_fichas_especie(self) -> list[tuple[int, str, str | None, str | None, str | None]]:
        """Clave, nombre científico, nombre común, categoría UICN y familia. Mismo recorte que listar_taxones."""
        nombre = func.coalesce(Taxon.canonical_name, Taxon.scientific_name).label("nombre")
        stmt = (
            select(Taxon.taxon_key, nombre, Taxon.nombre_comun_es, Taxon.iucn_categoria, Taxon.family)
            .where(_especie_listable())
            .order_by(nombre)
        )
        return [
            (r.taxon_key, r.nombre, r.nombre_comun_es, r.iucn_categoria, r.family)
            for r in self.session.execute(stmt).all()
        ]

    def categorias_de_ocurrencias(self, claves: Sequence[int]) -> dict[int, str | None]:
        """Categoría global de la especie de cada ocurrencia. La columna vacía no entra."""
        if not claves:
            return {}
        especie = func.coalesce(Ocurrencia.species_key, Ocurrencia.taxon_key)
        stmt = (
            select(Ocurrencia.occurrence_key, Taxon.iucn_categoria)
            .outerjoin(Taxon, Taxon.taxon_key == especie)
            .where(Ocurrencia.occurrence_key.in_(list(claves)))
        )
        return {
            fila.occurrence_key: fila.iucn_categoria
            for fila in self.session.execute(stmt)
            if fila.iucn_categoria
        }

    def nombres_comunes_de_ocurrencias(self, claves: Sequence[int]) -> dict[int, str]:
        """Nombre común en español de la especie de cada ocurrencia."""
        if not claves:
            return {}
        especie = func.coalesce(Ocurrencia.species_key, Ocurrencia.taxon_key)
        stmt = (
            select(Ocurrencia.occurrence_key, Taxon.nombre_comun_es)
            .outerjoin(Taxon, Taxon.taxon_key == especie)
            .where(Ocurrencia.occurrence_key.in_(list(claves)))
        )
        return {
            fila.occurrence_key: fila.nombre_comun_es
            for fila in self.session.execute(stmt)
            if fila.nombre_comun_es
        }

    def listar_provincias(self, paises: Sequence[str] | None = None, comunidad: str | None = None) -> list[str]:
        condiciones: list[Any] = [
            Ocurrencia.provincia_gadm.is_not(None),
            Ocurrencia.provincia_gadm != "",
        ]
        if paises:
            condiciones.append(Ocurrencia.country_code.in_(list(paises)))
        if comunidad:
            condiciones.append(Ocurrencia.comunidad_gadm == comunidad)
        stmt = (
            select(Ocurrencia.provincia_gadm)
            .where(*condiciones)
            .distinct()
            .order_by(Ocurrencia.provincia_gadm)
        )
        return list(self.session.scalars(stmt).all())

    def listar_localidades(
        self,
        paises: Sequence[str] | None = None,
        comunidad: str | None = None,
        provincia: str | None = None,
        limite: int = 400,
    ) -> list[str]:
        """Valores distintos de ``locality`` (texto libre de GBIF), acotados al territorio."""
        condiciones: list[Any] = [
            Ocurrencia.locality.is_not(None),
            Ocurrencia.locality != "",
        ]
        if paises:
            condiciones.append(Ocurrencia.country_code.in_(list(paises)))
        if comunidad:
            condiciones.append(Ocurrencia.comunidad_gadm == comunidad)
        if provincia:
            condiciones.append(Ocurrencia.provincia_gadm == provincia)
        stmt = (
            select(Ocurrencia.locality)
            .where(*condiciones)
            .distinct()
            .order_by(Ocurrencia.locality)
            .limit(limite)
        )
        return list(self.session.scalars(stmt).all())

    def mapa_provincias_por_comunidad(
        self, paises: Sequence[str] | None = None
    ) -> tuple[list[str], dict[str, list[str]], list[str]]:
        """Comunidades, provincias por comunidad y listado plano — una sola consulta."""
        condiciones: list[Any] = [
            Ocurrencia.comunidad_gadm.is_not(None),
            Ocurrencia.comunidad_gadm != "",
            Ocurrencia.provincia_gadm.is_not(None),
            Ocurrencia.provincia_gadm != "",
        ]
        if paises:
            condiciones.append(Ocurrencia.country_code.in_(list(paises)))
        stmt = (
            select(Ocurrencia.comunidad_gadm, Ocurrencia.provincia_gadm)
            .where(*condiciones)
            .distinct()
            .order_by(Ocurrencia.comunidad_gadm, Ocurrencia.provincia_gadm)
        )
        por_comunidad: dict[str, list[str]] = {}
        todas: set[str] = set()
        for comunidad, provincia in self.session.execute(stmt):
            por_comunidad.setdefault(str(comunidad), []).append(str(provincia))
            todas.add(str(provincia))
        comunidades = sorted(por_comunidad)
        return comunidades, por_comunidad, sorted(todas)

    def listar_paises(self) -> list[str]:
        stmt = (
            select(Ocurrencia.country_code)
            .where(Ocurrencia.country_code.is_not(None), Ocurrencia.country_code != "")
            .distinct()
            .order_by(Ocurrencia.country_code)
        )
        return list(self.session.scalars(stmt).all())

    def listar_comunidades(self, paises: Sequence[str] | None = ("ES", "PT")) -> list[str]:
        condiciones: list[Any] = [
            Ocurrencia.comunidad_gadm.is_not(None),
            Ocurrencia.comunidad_gadm != "",
        ]
        if paises:
            condiciones.append(Ocurrencia.country_code.in_(list(paises)))
        stmt = (
            select(Ocurrencia.comunidad_gadm)
            .where(*condiciones)
            .distinct()
            .order_by(Ocurrencia.comunidad_gadm)
        )
        return list(self.session.scalars(stmt).all())

    def resumen_territorial(self, pais: str = "ES") -> list[tuple[Any, ...]]:
        """Agrupa por región GADM y tipo de evidencia, con el rango de años."""
        region_expr = func.coalesce(
            Ocurrencia.comunidad_gadm, Ocurrencia.state_province, "Sin asignar"
        ).label("region")
        stmt = (
            select(
                region_expr,
                func.coalesce(Ocurrencia.basis_of_record, "N/D").label("tipo_evidencia"),
                func.count(Ocurrencia.occurrence_key).label("total_registros"),
                func.min(Ocurrencia.year).label("desde_anio"),
                func.max(Ocurrencia.year).label("hasta_anio"),
            )
            .where(Ocurrencia.country_code == pais)
            .group_by(region_expr, Ocurrencia.basis_of_record)
            .order_by(func.count(Ocurrencia.occurrence_key).desc())
        )
        return [
            (r.region, r.tipo_evidencia, int(r.total_registros), r.desde_anio, r.hasta_anio)
            for r in self.session.execute(stmt).all()
        ]

    def top_datasets_publicadores(self, limite: int = 10) -> list[tuple[Any, ...]]:
        """Datasets con más ocurrencias y la organización que los publica."""
        stmt = (
            select(
                Dataset.title.label("dataset"),
                Organizacion.title.label("organizacion"),
                Organizacion.country.label("pais_org"),
                Dataset.license.label("licencia"),
                func.count(Ocurrencia.occurrence_key).label("registros_en_bd"),
            )
            .join(Dataset, Ocurrencia.dataset_key == Dataset.dataset_key)
            .outerjoin(Organizacion, Dataset.organization_key == Organizacion.organization_key)
            .group_by(
                Dataset.dataset_key,
                Dataset.title,
                Organizacion.title,
                Organizacion.country,
                Dataset.license,
            )
            .order_by(func.count(Ocurrencia.occurrence_key).desc())
            .limit(limite)
        )
        return [
            (r.dataset, r.organizacion, r.pais_org, r.licencia, int(r.registros_en_bd))
            for r in self.session.execute(stmt).all()
        ]

    def muestras_con_media_o_habitat(self, limite: int = 15) -> Sequence[Ocurrencia]:
        """Ocurrencias cuyo JSON guarda multimedia o hábitat."""
        media_len = longitud_de_lista(self.session, Ocurrencia.raw_json, "$.media")
        habitat = func.json_extract(Ocurrencia.raw_json, "$.habitat")
        claves_stmt = (
            select(Ocurrencia.occurrence_key)
            .where(or_(media_len > 0, habitat.is_not(None)))
            .order_by(Ocurrencia.year.desc(), Ocurrencia.occurrence_key.desc())
            .limit(limite)
        )
        claves = list(self.session.scalars(claves_stmt).all())
        return self._cargar_por_claves(claves)
# Diccionario de Datos del JSON de GBIF (`datos/registros_gbif_brutos.json`)

Este documento describe la estructura y cobertura de los **600 registros** del cuaderno 01, descargados desde `/v1/occurrence/search` para `taxonKey=5219173` (*Canis lupus* en España, 2020–2026). Los porcentajes son de esa muestra. La aplicación también descarga otras especies, otros países y otros periodos, y los guarda en SQLite o en MySQL.

El archivo JSON bruto contiene **130 campos de nivel superior**, que al aplanarse con `pd.json_normalize()` generan **181 columnas**. Tras la limpieza y creación de variables derivadas en el notebook, el DataFrame principal `df` conserva **42 columnas** organizadas en seis bloques temáticos.

---

## 1. Taxonomía e identificación

| Campo en JSON / DataFrame | Cobertura (600 reg.) | Tipo | Significado y utilidad práctica |
| :--- | :---: | :---: | :--- |
| **`key`** / `gbifID` | 100 % | `string` / `int` | Identificador único del registro en GBIF (`https://www.gbif.org/occurrence/<key>`). |
| **`specificEpithet`** | 100 % | `string` | Epíteto específico del nombre suministrado. Solo con esta columna la muestra 01 da `lupus` 316 / `familiaris` 284; la regla del proyecto también mira `infraspecificEpithet` y queda en **293** lobos / **307** perros (51,2 %). |
| **`infraspecificEpithet`** | 3,8 % | `string` | Epíteto infraespecífico. En 23 registros de la muestra es `familiaris` con `specificEpithet == lupus` (*Canis lupus familiaris*); la regla del proyecto los cuenta como perro.
| **`acceptedScientificName`** | 100 % | `string` | Nombre científico válido según el *GBIF Backbone Taxonomy* (`Canis lupus Linnaeus, 1758` frente a `Canis lupus familiaris Linnaeus, 1758`). |
| **`scientificName`** | 100 % | `string` | Nombre tal como fue publicado originalmente por la fuente (incluye sinónimos como `Canis familiaris Linnaeus, 1758`). |
| **`taxonomicStatus`** | 100 % | `string` | Estado taxonómico en GBIF: en la muestra 01, `ACCEPTED` (316) o `SYNONYM` (284, *Canis familiaris*). No coincide con la separación lobo/perro de la regla del proyecto (293 / 307). |
| **`taxonRank`** | 100 % | `string` | Rango taxonómico resuelto (`SPECIES`, `SUBSPECIES`). |
| **`vernacularName`** | 21,3 % | `string` | Nombre común informado por el proveedor (p. ej., `Feral Dog` en Observation.org). |
| *Otros en JSON bruto* | 100 % | Varios | `kingdom`, `phylum`, `class`, `order`, `family`, `genus`, `species`, sus respectivas claves (`*Key`), `iucnRedListCategory` (`LC` para lobo, `NE` para perro) y la jerarquía completa en `classifications`. |

---

## 2. Espacio y división administrativa

| Campo en JSON / DataFrame | Cobertura (600 reg.) | Tipo | Significado y utilidad práctica |
| :--- | :---: | :---: | :--- |
| **`decimalLatitude`** | 100 % | `float` | Latitud decimal en datum WGS84. |
| **`decimalLongitude`** | 100 % | `float` | Longitud decimal en datum WGS84. |
| **`coordinateUncertaintyInMeters`** | 91,3 % | `float` | Radio de incertidumbre espacial en metros (desde `2.0` m en puntos exactos hasta `~27500` m cuando iNaturalist ofusca coordenadas de especies protegidas). |
| **`informationWithheld`** | 36,8 % | `string` | Motivo por el que se ha degradado la precisión espacial (p. ej., *"Coordinate uncertainty increased to 27661m to protect threatened taxon"*). |
| **`comunidad_gadm`** (`gadm.level1.name`) | 98,8 % | `string` | Comunidad Autónoma normalizada por GBIF mediante cartografía GADM (elimina variantes como *Asturias* vs. *Principado de Asturias*). |
| **`provincia_gadm`** (`gadm.level2.name`) | 98,8 % | `string` | Provincia normalizada por GBIF (Zamora, Ourense, Asturias, Jaén, Albacete, etc.). |
| **`comarca_gadm`** (`gadm.level3.name`) | 98,8 % | `string` | Subdivisión administrativa de nivel 3 (comarca o municipio según disponibilidad de GADM; en algunos códigos figura como `n.a. (código)`). |
| **`stateProvince`** | 79,0 % | `string` | Región o comunidad tal como la escribió el proveedor original. |
| **`locality`** | 33,0 % | `string` | Nombre del paraje, término municipal o localidad puntual. |
| *Otros en JSON bruto* | Variable | Varios | `gadm.level0` (`ESP`), códigos `gid` de cada nivel GADM, `verbatimLocality` (54,5 %, texto original sin normalizar), `municipality` (1,8 %) y `county` (1,8 %). |

---

## 3. Dimensión temporal

| Campo en JSON / DataFrame | Cobertura (600 reg.) | Tipo | Significado y utilidad práctica |
| :--- | :---: | :---: | :--- |
| **`eventDate`** | 100 % | `string` | Fecha (y en ocasiones hora) del evento en formato ISO 8601. |
| **`eventDateParsed`** *(derivada)* | 29,8 % | `datetime` | Conversión estricta a fecha UTC en Pandas para los registros con formato ISO completo. |
| **`eventTime`** | 77,2 % | `string` | Hora exacta del registro con desplazamiento horario (p. ej., `14:29:08+01:00` o intervalo `12:05/13:04`). |
| **`hora_evento`** *(derivada)* | 77,2 % | `float/int` | Hora entera (`0` a `23`) extraída de `eventTime` para analizar patrones de actividad diurna, crepuscular y nocturna. |
| **`year`**, **`month`**, **`day`** | 100 % | `int` | Año, mes y día desglosados como enteros. |
| **`startDayOfYear`** | 100 % | `int` | Día juliano del año (`1` a `366`), útil para comparar fenología y estacionalidad interanual. |

---

## 4. Biología, estado vital y evidencia de presencia

| Campo en JSON / DataFrame | Cobertura (600 reg.) | Tipo | Significado y utilidad práctica |
| :--- | :---: | :---: | :--- |
| **`vitality`** | 4,7 % (28 reg.) | `string` | Estado vital del ejemplar: `alive` (18), `dead` (7 — atropellos, hallazgos de cadáveres/huesos) y `undetermined` (3). |
| **`individualCount`** | 32,8 % | `float/int` | Número de individuos detectados en ese evento cuando se contabilizan. |
| **`lifeStage`** | 22,8 % | `string` | Clase de edad (`Adult`, `Juvenile`, `Unknown`). |
| **`sex`** | 0,7 % (4 reg.) | `string` | Sexo del animal cuando ha podido determinarse (`Female`, `Male`). |
| **`dynamicProperties`** | 60,8 % | `string` (JSON) | Cadena JSON con metadatos adicionales del proveedor; en iNaturalist recoge **`evidenceOfPresence`** (`organism`, `scat` [excremento], `track` [huella], `bone` [hueso]). |
| **`basisOfRecord`** | 100 % | `string` | Naturaleza del registro Darwin Core (`HUMAN_OBSERVATION`, `MACHINE_OBSERVATION`, `PRESERVED_SPECIMEN`, etc.). |
| **`occurrenceStatus`** | 100 % | `string` | Presencia o ausencia (`DETECTED` / `PRESENT`). |

---

## 5. Metodología, esfuerzo y contexto ambiental

| Campo en JSON / DataFrame | Cobertura (600 reg.) | Tipo | Significado y utilidad práctica |
| :--- | :---: | :---: | :--- |
| **`samplingProtocol`** | 41,8 % | `string` | Método o protocolo de muestreo empleado: `paw prints` (huellas), `Fototrampeo General`, `Camera trap`, `excreta` (excrementos), `seen` (avistamiento directo), `Multiespecie en un punto`, etc. |
| **`samplingEffort`** | 20,3 % | `string` | Esfuerzo invertido en el muestreo (p. ej., `70 camera-trap days`, `49 camera-trap days`, `20 minutes`, `Distancia 0.6 km; Tiempo 56 min`). |
| **`habitat`** | 21,2 % | `string` | Descripción del hábitat consignada en el muestreo. |
| *Otros en JSON bruto* | 0,2 %–18,3 % | `string` | `occurrenceRemarks` (18,3 %, notas de campo del observador), `fieldNotes` (0,2 %), `behavior` (0,2 %, p. ej. `call` [aullido]) y `preparations` (0,2 %, p. ej. `field recording`). |

---

## 6. Procedencia, auditoría y calidad de datos

| Campo en JSON / DataFrame | Cobertura (600 reg.) | Tipo | Significado y utilidad práctica |
| :--- | :---: | :---: | :--- |
| **`issues`** (`issues_str` y `num_issues`) | 79,0 % con avisos | `list` / `string` | Banderas de validación automática de GBIF (`COORDINATE_ROUNDED`, `TAXON_ID_NOT_FOUND`, `CONTINENT_DERIVED_FROM_COORDINATES`, etc.). |
| **`institutionCode`** / **`datasetName`** | 78,7 % | `string` | Plataforma o institución que publica el dato (p. ej. `iNaturalist`) y nombre del conjunto de datos. |
| **`publishingCountry`** | 100 % | `string` | País del publicador en GBIF (`ES`, `US` para iNaturalist global, `NL` para Observation.org, `PT`). |
| **`recordedBy`** / **`identifiedBy`** | 98,0 % / 56,2 % | `string` | Autor de la observación y persona que validó la identificación taxonómica. |
| **`references`** | 56,3 % | `string` (URL) | Enlace directo a la observación original (p. ej., ficha en iNaturalist con fotografías). |
| **`license`** | 100 % | `string` | Licencia Creative Commons aplicable al uso y redistribución del registro. |
| *Otros en JSON bruto* | Variable | Varios | `media` / `extensions` (74,5 %, enlaces directos a imágenes JPEG), `datasetKey`, `lastCrawled`, `lastParsed` y metadatos internos de ingesta (`http://unknown.org/*`, `crawlId`). |

---

## 7. Categoría UICN y nombres comunes, ya guardados en la base

Estos campos no vienen en el JSON de la ocurrencia. Se piden a GBIF para cada taxón de rango `SPECIES` y estado `ACCEPTED`, o sin estado, y se guardan en el catálogo local. Una subespecie o un sinónimo no se pide: la interfaz usa la categoría de su especie, la de `species_key`. La categoría es la **global de la UICN**, no la del Catálogo Español de Especies Amenazadas. *Oryctolagus cuniculus* es EN en esa escala y abundante en la península.

| Columna o tabla | Tipo | Significado |
| :--- | :--- | :--- |
| **`taxones.iucn_categoria`** | `VARCHAR(8)` | Código corto: `EX`, `EW`, `CR`, `EN`, `VU`, `NT`, `LC`, `DD` o `NE`. Vacío si esa especie aún no se ha enriquecido. |
| **`taxones.nombre_comun_es`** | `VARCHAR(255)` | Nombre en español elegido. Los que coinciden al quitar tildes y mayúsculas se agrupan y se suman sus fuentes. Gana el grupo con `preferred` o, si no hay, el de más fuentes. Dentro del grupo se conserva la forma con tildes y, a igualdad, la que solo lleva mayúscula en la primera letra. `nombres_vernaculos` guarda cada forma tal como llegó. |
| **`taxones.enriquecido_en`** | `DATETIME` | Momento del último enriquecimiento. Si tiene menos de 30 días, `enriquecer_taxones` no vuelve a llamar a GBIF, salvo con `--forzar`. |
| **`nombres_vernaculos`** | tabla | Un nombre por fila: `taxon_key` (clave ajena a `taxones`, al borrar el taxón se borran sus nombres), `nombre`, `idioma` (ISO 639-3: `spa`, `cat`, `glg`, `eus`, `por`) y `fuente`. |

Una base creada antes de estas columnas se actualiza con `uv run python -m herramientas.migrar`. La segunda ejecución no añade nada. Los taxones que ya estaban se enriquecen con `uv run python -m herramientas.enriquecer_taxones`. `--recalcular-nombres` vuelve a elegir `nombre_comun_es` sin llamar a GBIF.

---

## 8. Esquema actual de la aplicación (ORM)

Además de la muestra JSON del cuaderno 01, la base persistente (MySQL o SQLite) incluye:

| Pieza | Dónde | Significado |
| :--- | :--- | :--- |
| **`species_key`** | `ocurrencias` | Clave de la especie aceptada; las consultas filtran por `species_key` **o** `taxon_key`. |
| **`issues`** | `ocurrencias` | Códigos de calidad GBIF (JSON/lista) extraídos de `raw_json`. |
| **`retirado_en`** | `ocurrencias` | Marca de baja tras comparar con GBIF; por defecto las consultas la excluyen. |
| **`iucn_categoria`**, **`nombre_comun_es`** | `taxones` | Enriquecimiento global UICN y nombre en español. |
| **`nombres_vernaculos`** | tabla | Nombres por idioma/fuente ligados al taxón. |
| **`ingestas`** | tabla | Historial de descargas (filtros, método, DOI, trozos, estado). |
| **`esfuerzo_referencia`** | tabla | Denominador por clase/país/año/mes (y GADM/ámbito). |
| **`migraciones_aplicadas`** | tabla | Scripts de `migraciones/` ya anotados en esa base. |

Índices territoriales: `(comunidad_gadm, provincia_gadm)` y `municipio_gadm` (migración `009_indices_gadm.py`).

## 9. Métricas espaciales derivadas (no son campos de GBIF)

La pestaña **Espacial** calcula estas medidas a partir de las coordenadas de los registros y de los filtros aplicados. No son valores suministrados por GBIF ni una evaluación oficial de la UICN.

| Término | Significado y cálculo |
| :--- | :--- |
| **EOO** (*Extent of Occurrence*, extensión de presencia) | Área del polígono convexo más pequeño que contiene los puntos de presencia. Puede abarcar zonas sin registros entre puntos alejados. El proyecto calcula el área en una proyección de áreas iguales. |
| **AOO** (*Area of Occupancy*, área de ocupación) | Área de las celdas de **2 × 2 km** que contienen al menos un registro; cada celda ocupada cuenta una sola vez (4 km²). |
| **Celdas de 10 km** | Recuento separado de las celdas de **10 × 10 km** con registros. Este número se muestra junto a EOO y AOO, pero no se usa para calcular el AOO. |
| **Criterio B** | Referencia aproximada a los umbrales de EOO y AOO del criterio B de la UICN. No constituye una categoría ni una evaluación oficial: una evaluación formal considera también otros criterios y evidencias. |

### Cómo se calculan

1. Se limita el conjunto por los filtros seleccionados (especie, territorio y fechas). Se aplican las exclusiones activadas de especies domésticas, problemas graves, duplicados y coordenadas atípicas. Los registros sin latitud o longitud se descartan siempre.
2. Las coordenadas se proyectan a metros en una proyección de áreas iguales: EPSG:3035 (ETRS89-LAEA Europa) si todos los puntos están en su ámbito europeo; si no, se usa una LAEA centrada en el promedio de las coordenadas del conjunto.
3. **EOO:** se calcula la envolvente convexa de los puntos y se convierte su área de m² a km² (se divide entre 1.000.000). Si no hay al menos tres puntos que formen un polígono con área, no se obtiene EOO.
4. **AOO:** cada punto cae en una celda de 2 × 2 km de la cuadrícula proyectada. Se cuentan los códigos de celda distintos y se multiplica el total por 4 km². Por ejemplo, 2.146 celdas ocupadas dan 8.584 km².
5. **Celdas de 10 km:** se cuentan, por separado, los códigos distintos de la cuadrícula de 10 × 10 km; no se usan en la fórmula del AOO.

La casilla de exclusión por incertidumbre aplica umbrales distintos a cada medida: **5.000 m para EOO y celdas de 10 km**, y **2.000 m para AOO**. Se pueden cambiar con `ESPACIAL_MAX_INCERTIDUMBRE_10KM_M` y `ESPACIAL_MAX_INCERTIDUMBRE_M`, respectivamente. Si la casilla está desactivada, esos umbrales no eliminan registros. En filtros que mezclan península e islas, la envolvente puede cruzar el mar.

### Referencia aproximada al criterio B

La aplicación compara cada área con estos umbrales (km²):

| Referencia | EOO inferior a | AOO inferior a |
| :--- | ---: | ---: |
| CR | 100 | 10 |
| EN | 5.000 | 500 |
| VU | 20.000 | 2.000 |

La etiqueta muestra la categoría más alta cuyo umbral cruza **EOO o AOO**. «Por encima de VU» significa que ninguna de las áreas disponibles queda por debajo de su umbral VU. Es solo una comparación de áreas: el criterio B también requiere otras condiciones y esta salida no reemplaza una evaluación oficial de la UICN.

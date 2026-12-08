# `src/gbif_cliente.py` — Cliente de comunicación con GBIF

## 1. Objetivo y responsabilidad

Este módulo concentra llamadas HTTP relacionadas con la taxonomía y determinados datos auxiliares de GBIF. Su responsabilidad principal es ofrecer una interfaz Python reutilizable para:

- Resolver nombres científicos contra el GBIF Backbone mediante Taxon API v2.
- Consultar la categoría global de la Lista Roja UICN.
- Recuperar nombres vernáculos.
- Construir un catálogo de especies con ocurrencias georreferenciadas para los países y periodos indicados.

No es el módulo que persiste las ocurrencias en la base de datos. Esa responsabilidad corresponde al servicio de ingesta y al repositorio.

## 2. Endpoints principales

| Operación | Endpoint | Uso |
|---|---|---|
| Búsqueda taxonómica exacta | `GET https://api.gbif.org/v2/taxon/search/{datasetKey}` | Resolver el nombre en el Backbone. |
| Información completa del taxón | `GET https://api.gbif.org/v2/taxon/{datasetKey}/{taxonKey}/info` | Obtener clasificación y nombres vernáculos. |
| Categoría global UICN | `GET https://api.gbif.org/v1/species/{key}/iucnRedListCategory` | Consultar la categoría global. |
| Ocurrencias | `GET https://api.gbif.org/v1/occurrence/search` | Facetas de especies con coordenadas. |

El identificador del dataset Backbone utilizado por el módulo es:
`d7dddbf4-2cf0-4f39-9b2a-bb099caae36c`.

## 3. Configuración HTTP

### `crear_sesion(reintentos=5, espera=0.8)`

Crea una `requests.Session` con:

- Cabecera `User-Agent: BiodiversidadGBIF/1.0`.
- Cabecera `Accept: application/json`.
- Un `HTTPAdapter` con política `urllib3.Retry`.
- Reintentos para respuestas `429`, `500`, `502`, `503` y `504`.
- Reintentos limitados a `GET`.

El `backoff_factor` introduce esperas crecientes entre reintentos. La sesión se reutiliza para no crear una conexión independiente en cada petición.

El módulo también ejecuta `truststore.inject_into_ssl()` para utilizar el almacén de certificados del sistema, algo útil en entornos con certificados corporativos.

## 4. Normalización de taxones

### `buscar_taxon(nombre, *, sesion_http=None, rank=None, timeout=30)`

Realiza una búsqueda exacta en Taxon API v2.

Parámetros:
- `nombre`: nombre científico solicitado.
- `sesion_http`: sesión Requests opcional.
- `rank`: rango opcional para desambiguar, por ejemplo `SPECIES` o `CLASS`.
- `timeout`: tiempo máximo de espera.

La petición utiliza `searchType=EXACT`, `searchContent=SCIENTIFIC` y `limit=100`. Después comprueba de nuevo que `scientificName` coincida exactamente, ignorando diferencias de mayúsculas/minúsculas. Si hay varias coincidencias, prioriza estados aceptados; si persiste la ambigüedad, lanza `ValueError`.

La respuesta v2 se adapta al formato de claves que utiliza el resto del proyecto mediante `_normalizar_taxon_v2()`.

### `_normalizar_taxon_v2(payload)`

Transforma campos de Taxon API v2 en un diccionario compatible con el modelo interno del proyecto. Por ejemplo:

- `taxonID` se utiliza como `usageKey`, `nubKey` y `taxonKey`.
- `taxonRank` se normaliza como `rank`.
- `taxonomicStatus` se expone como `status`.
- `acceptedNameUsageID` se adapta a `acceptedUsageKey`.
- La lista `classification` se recorre para extraer kingdom, phylum, class, order, family, genus y species, junto con sus claves.

Esto evita que el resto de la aplicación tenga que conocer todas las diferencias entre el formato v2 y el formato que espera el código heredado.

## 5. Clase `ClienteGbif`

### Constructor

```python
ClienteGbif(sesion=None, timeout=30)
```

- Reutiliza una sesión HTTP inyectada o crea una con `crear_sesion()`.
- Guarda el timeout.
- Inicializa `llamadas`.
- Registra un hook de respuesta que incrementa el contador por cada respuesta HTTP recibida.

La inyección de sesión facilita las pruebas y permite compartir configuración HTTP.

### `match_especie(nombre, rank=None)`

Delegación a `buscar_taxon()`. Devuelve el diccionario normalizado del taxón. Es el método que el servicio de ingesta utiliza para resolver el nombre introducido por el usuario.

### `iucn(taxon_key)`

Consulta la categoría global de la Lista Roja UICN. Si GBIF devuelve 404, una respuesta vacía o no hay categoría utilizable, devuelve `NE`. En otro caso normaliza el código.

**Importante:** la categoría es global; no debe confundirse con la categoría del Catálogo Español de Especies Amenazadas.

### `vernaculos(taxon_key)`

Consulta el objeto `info` de Taxon API v2 y filtra nombres vernáculos a los idiomas configurados: español, catalán, gallego, euskera y portugués. Conserva campos originales y añade equivalencias internas `source` y `preferred`.

## 6. Selección de nombres comunes

### `codigo_iucn(payload)`

Intenta leer primero `code` y, si falta o no es válido, traduce el valor textual de `category`. Los valores no reconocidos se convierten en `NE`.

### `elegir_nombre_comun_es(nombres)`

Selecciona una etiqueta española de entre las variantes recibidas:

1. Filtra el idioma `spa`.
2. Agrupa nombres sin distinguir tildes ni mayúsculas.
3. Da prioridad a grupos que incluyan una fuente marcada como preferida.
4. Si no hay preferidos, compara el número de fuentes.
5. Dentro del grupo ganador, prefiere la grafía con tildes y una sola inicial mayúscula.

Las funciones `_clave_nombre`, `_tiene_tilde`, `_solo_inicial_mayuscula`, `_normalizar_nombre` y `_forma_del_grupo` implementan esa normalización.

## 7. Catálogo de especies con coordenadas

### `listar_especies_con_coordenadas(...)`

Recibe países, rango de años o fechas, límite de especies por clase y callback de progreso.

Proceso general:

1. Resuelve cada clase configurada con `buscar_taxon(..., rank="CLASS")`.
2. Consulta `/v1/occurrence/search` con `hasCoordinate=true`, países y periodo.
3. Solicita una faceta `speciesKey` con `facetLimit`.
4. Reúne las claves de especies sin duplicados.
5. Recupera la ficha de cada especie mediante Taxon API v2.
6. Ejecuta las consultas de fichas en paralelo con `ThreadPoolExecutor(max_workers=8)`.
7. Mezcla los resultados alternando clases para que las aves no monopolicen la lista.

`_sesion_catalogo()` crea una sesión de catálogo con una política de reintentos más corta. `_alternar_por_clase()` distribuye las especies por clase.

La lista de clases incluye mamíferos, reptiles, anfibios, insectos y grupos de plantas, además de aves.

## 8. Ejemplos de Postman

### Buscar un nombre exacto

```http
GET https://api.gbif.org/v2/taxon/search/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c
```

Query Params:
```text
q=Canis lupus
searchType=EXACT
searchContent=SCIENTIFIC
limit=100
```

### Obtener información de un taxón

```http
GET https://api.gbif.org/v2/taxon/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c/5219173/info
```

La clave `5219173` se ha utilizado como ejemplo de *Canis lupus* en el material de estudio; verificar siempre la respuesta actual de GBIF antes de reutilizarla.

### Consultar UICN global

```http
GET https://api.gbif.org/v1/species/5219173/iucnRedListCategory
```

### Buscar ocurrencias georreferenciadas

```http
GET https://api.gbif.org/v1/occurrence/search
```

Query Params orientativos:
```text
country=ES
hasCoordinate=true
classKey={clave_de_clase}
facet=speciesKey
facetLimit=5
limit=0
```

## 9. Relación con otros módulos

- `servicio_ingesta.py` utiliza `ClienteGbif` para resolver el taxón y recuperar información auxiliar.
- `repository.py` recibe los datos normalizados para persistirlos.
- `gui/pestana_descarga.py` utiliza `listar_especies_con_coordenadas()` para alimentar el catálogo visual.

## 10. Ideas para explicar en clase

- Una sesión HTTP reutilizable evita repetir configuración en cada petición.
- Los reintentos se limitan a errores transitorios y a métodos GET.
- La API v2 se adapta a la estructura interna del proyecto.
- El cliente conoce GBIF, pero no conoce la base de datos ni los widgets Tkinter.
- La categoría IUCN es global y debe interpretarse con esa limitación.

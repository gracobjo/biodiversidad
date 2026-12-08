# `src/descarga.py` — Utilidades de consulta y paginación de GBIF

## 1. Responsabilidad

Este módulo reúne funciones de apoyo para consultar ocurrencias de GBIF, validar filtros, controlar límites, paginar resultados y resolver el ámbito territorial GADM. También contiene una función de coordinación histórica, `ejecutar_descarga()`.

**Distinción importante:** la pestaña Tkinter actual no llama directamente a `ejecutar_descarga()`. La ruta principal de la GUI llama a `ejecutar_ingesta()` de `servicio_ingesta.py`, que reutiliza varias funciones de este módulo.

## 2. Constantes principales

```python
PAGINA_GBIF = 300
TOPE_DURO = 100_000
DESCARGA_MAX_DEFECTO = 20_000
RANGOS_GRUPO = frozenset({"CLASS", "ORDER", "FAMILY"})
```

- `PAGINA_GBIF`: tamaño máximo de página utilizado por la aplicación.
- `TOPE_DURO`: límite de seguridad para una consulta de búsqueda.
- `DESCARGA_MAX_DEFECTO`: máximo predeterminado de registros.
- `RANGOS_GRUPO`: conjunto de rangos taxonómicos de grupo declarado en el módulo.

La expresión `_GID` valida la forma de los identificadores GADM.

## 3. Validación y planificación

### `descarga_max()`

Lee la variable de entorno `DESCARGA_MAX`; si no está definida, usa el valor predeterminado. Aplica el límite duro configurado por el proyecto.

### `leer_maximo_registros(texto)`

Valida el texto introducido por el usuario y devuelve un entero admisible. Se utiliza desde la interfaz antes de arrancar la tarea.

### `planificar(total_gbif, maximo)`

Calcula cuántos registros se pueden traer. Si el total anunciado supera el tope duro, bloquea la estrategia de búsqueda ordinaria; si no, limita la cantidad al máximo solicitado.

### `tamano_pagina(offset, restantes)`

Calcula el tamaño de la siguiente página, sin superar el tamaño de página ni el número de registros que quedan por recuperar.

### `aviso_de_cuota()`

Prepara un mensaje explicativo relacionado con los límites de consulta.

## 4. Estructura de resumen

`ResumenDescarga` es una dataclass congelada (`frozen=True`) que agrupa el resultado de una descarga coordinada por este módulo.

Incluye datos como:
- taxon y nombre;
- rango;
- total anunciado por GBIF;
- descargados y guardados;
- fichas nuevas y especies;
- enriquecimientos y llamadas de enriquecimiento;
- duración;
- estado y aviso.

La dataclass permite devolver un resultado estructurado en vez de una colección de valores sueltos.

## 5. Construcción de filtros

### `_parametros(...)`

Construye los parámetros de `/v1/occurrence/search` a partir de:
- `taxonKey`;
- país;
- límite y offset;
- `hasCoordinate=true`, cuando corresponde;
- `gadmGid`, si se ha seleccionado un ámbito;
- filtros de año o fecha.

El diccionario de fechas se incorpora a los parámetros de consulta.

### `contar_en_gbif(...)`

Consulta el número de ocurrencias para cada país con `limit=1` y `offset=0`, y suma los recuentos. La función sirve para estimar el volumen antes de descargar todos los registros.

### `paginar_ocurrencias(...)`

Es la función central de recuperación paginada.

Proceso:
1. Recorre los países solicitados.
2. Construye los parámetros de búsqueda.
3. Solicita páginas con un máximo de 300 registros.
4. Lee `results` y `endOfRecords`.
5. Acumula los registros hasta alcanzar el objetivo.
6. Incrementa el offset en función del tamaño real del lote.
7. Permite cancelar mediante callback.
8. Permite notificar cada página mediante `on_pagina`.
9. Introduce una pausa entre peticiones.

El límite es compartido entre países: no se descarga el máximo completo para cada país, sino que se respeta el objetivo global de la consulta.

## 6. GADM

### `resolver_gadm(texto, conocidos, sesion)`

Interpreta el ámbito territorial introducido por el usuario. Puede aceptar:
- un campo vacío;
- un nombre que incluya el código entre paréntesis;
- un identificador GID;
- un nombre libre que debe resolverse mediante el servicio de geocodificación de GBIF.

La búsqueda utiliza:

```http
GET https://api.gbif.org/v1/geocode/gadm/search?q={texto}
```

Se valida que el identificador corresponda al nivel territorial esperado.

### `listar_gadm_nivel1(session)`

Examina los datos locales de `Ocurrencia`, en particular `raw_json`, para recuperar los GADM de nivel 1 ya presentes en la base de datos. La GUI usa esta función para rellenar el desplegable territorial.

## 7. Catálogos de datasets y organizaciones

### `_catalogos(...)`

A partir de las ocurrencias, recoge claves de datasets y organizaciones y consulta las fichas correspondientes.

Endpoints:
```http
GET https://api.gbif.org/v1/dataset/{datasetKey}
GET https://api.gbif.org/v1/organization/{organizationKey}
```

### `aplicar_org_desde_datasets(...)`

Completa la clave de organización de una ocurrencia cuando se puede deducir a partir de la ficha del dataset.

### `completar_publishing_org(...)`

Comprueba qué catálogos están disponibles localmente, consulta GBIF cuando faltan datos y actualiza las entidades relacionadas.

## 8. Función `ejecutar_descarga()`

Coordina una ruta de descarga desde este módulo:

1. Resuelve el taxón con `ClienteGbif.match_especie()`.
2. Resuelve el GADM.
3. Cuenta ocurrencias.
4. Planifica el volumen permitido.
5. Recupera páginas.
6. Deduplica por clave de ocurrencia.
7. Obtiene datasets y organizaciones.
8. Guarda mediante `BiodiversidadRepository`.
9. Puede enriquecer fichas taxonómicas.
10. Devuelve `ResumenDescarga`.

Recibe callbacks para log, progreso y cancelación, además de una función o fábrica de sesiones de base de datos.

**No confundir con el flujo principal actual de Tkinter:** `pestana_descarga.py` invoca `servicio_ingesta.ejecutar_ingesta()`.

## 9. Funciones auxiliares de estado y deduplicación

- `_estado()`: clasifica el resultado como completo, truncado, vacío, cancelado o bloqueado.
- `_claves_de_registros()`: obtiene claves taxonómicas, priorizando `speciesKey` y recurriendo a `taxonKey`.
- `_especies_distintas()`: cuenta especies distintas.
- `_unicos()`: deduplica ocurrencias por su clave `key`.
- `_filtros()`: construye el diccionario de filtros que se conserva en el historial.
- `_anotar()` y `_resumen_cancelado()`: registran situaciones sin resultados o canceladas.
- `ambito_cubre()`, `_year_cubre()` y `grupo_cubre_especie()`: ayudan a decidir si una ingesta previa cubre una consulta posterior.

## 10. Ejemplo orientativo de Postman

```http
GET https://api.gbif.org/v1/occurrence/search
```

Parámetros de ejemplo:
```text
taxonKey=5219173
country=ES
year=2020,2026
hasCoordinate=true
limit=300
offset=0
```

La página siguiente cambia `offset` a `300`. El valor `5219173` es un ejemplo de estudio, no evidencia de una consulta ejecutada en ese momento.

## 11. Ideas para explicar en clase

- GBIF devuelve resultados paginados; no se debe asumir que una sola petición contiene todos los registros.
- El conteo previo permite decidir si la consulta cabe en el límite.
- La clave de ocurrencia permite evitar duplicados.
- GADM permite filtrar por ámbito territorial.
- Los catálogos de dataset y organización enriquecen la información de cada ocurrencia.
- Este módulo ofrece utilidades reutilizadas por el servicio de ingesta.

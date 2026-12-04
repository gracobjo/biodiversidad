# Guía de desarrollo — Tarea 2

Este documento acompaña al [README](README.md) y está pensado para quien abre la carpeta `tarea2` por primera vez. Explica qué hace cada archivo, cómo viajan los datos desde GBIF hasta SQLite, cómo funciona el ORM y por dónde conviene empezar a leer o modificar el programa.

## 1. Qué hace el programa

Es una aplicación de consola para guardar y gestionar localmente algunas ocurrencias de biodiversidad. GBIF es la fuente externa; la base SQLite conserva las copias que el usuario elige y sus anotaciones.

La aplicación no modifica el catálogo ni los registros originales de GBIF:

- **Create:** elegir una o varias ocurrencias devueltas por GBIF y guardarlas en SQLite.
- **Read:** filtrar/listar las copias locales o mostrar una por su clave.
- **Update:** cambiar la nota local o el estado de revisión.
- **Delete:** borrar una copia local después de confirmar.

La actualización de la nota está separada de los datos publicados. El borrado tampoco se comunica con GBIF.

## 2. Mapa de la carpeta

```text
tarea2/
├── app.py                 # Punto de entrada y menú interactivo
├── database.py            # Motor SQLAlchemy y creación del esquema local
├── gbif_client.py         # Cliente HTTP para las APIs de GBIF
├── models.py              # Modelo ORM y tabla local
├── repository.py          # CRUD y conversión entre GBIF y el modelo
├── requirements.txt       # Dependencias de ejecución
├── README.md              # Resumen, instalación y uso
├── DESARROLLO.md          # Esta guía para desarrolladores
├── REQUISITOS.md          # Alcance y funciones de la consola
├── CASOS_DE_USO.md        # Escenarios del menú
├── UML.md                 # Componentes, secuencia y modelo local
├── PRUEBAS.md             # Guía de pruebas
├── .gitignore             # Excluye entornos y base de datos local
├── tests/
│   └── test_crud.py       # Pruebas de repositorio y parámetros de API
└── data/                  # Se crea al ejecutar; guarda tarea2.sqlite
```

`data/` no necesita estar en el repositorio. La aplicación la crea si no existe, y `.gitignore` excluye sus archivos SQLite.

## 3. Por dónde empezar

Para entender un recorrido completo, sigue esta secuencia:

1. Lee `main()` en [`app.py`](app.py): muestra las opciones y decide qué operación ejecutar.
2. Sigue la importación: `import_occurrences()` busca el taxón, obtiene páginas limitadas de ocurrencias y guarda las seleccionadas.
3. Mira [`gbif_client.py`](gbif_client.py): allí están las direcciones, parámetros y comprobaciones de las respuestas HTTP.
4. Revisa [`models.py`](models.py): define la forma de una fila local como objeto Python.
5. Sigue [`repository.py`](repository.py): convierte el registro GBIF y realiza el CRUD con SQLAlchemy.
6. Termina en [`database.py`](database.py): muestra cómo se crea el motor SQLite y cómo se inicializa la tabla.
7. Ejecuta las pruebas de [`tests/test_crud.py`](tests/test_crud.py) para ver ejemplos sin depender de GBIF ni de la base persistente.

## 4. Recorrido de los datos

```text
Usuario
  │ elige nombre, taxón, filtros y ocurrencia
  ▼
app.py ──► gbif_client.py ──► GBIF Taxon API v2
                    │         GBIF Occurrence API v1
                    ▼
              registro JSON de GBIF
                    │
                    ▼
app.py ──► repository.py ──► modelo Occurrence (ORM)
                    │
             sesión SQLAlchemy
                    │
                    ▼
             SQLite: occurrences
```

La búsqueda taxonómica determina qué clave usar. El usuario puede elegir un nombre distinto de todas las ocurrencias locales o escribir uno nuevo; si la base está vacía, lo escribe directamente. La API busca ese nombre exacto, responde con candidatos y el usuario elige uno o cancela. Los nombres guardados no forman un catálogo taxonómico completo y pueden no tener coincidencia exacta en GBIF. Puede conservar los resultados relacionados que devuelve GBIF o filtrar por el taxón aceptado exacto. En este último caso se usa `acceptedNameUsageID` del candidato si es un sinónimo, o su `taxonID` si está aceptado, y se compara con `acceptedTaxonKey` de cada ocurrencia; solo si falta y la ocurrencia está explícitamente aceptada se usa su `taxonKey`. No se incluyen registros cuya clave no se pueda comprobar. La aplicación obtiene páginas de hasta 20 resultados, con un tope de 60 por importación, y permite elegir varios registros. El filtro se aplica a esos 60 como máximo, no al total de GBIF; excluye subespecies y no verifica la identificación biológica.

## 5. Qué contiene cada archivo Python

### `app.py` — consola y coordinación

Es el punto de entrada: se inicia con `python app.py`. No contiene widgets ni interfaz gráfica; emplea `input()` y `print()`.

Responsabilidades:

- `main()` crea el motor, inicializa la tabla, prepara una fábrica de sesiones y presenta el menú.
- `_choose_taxon()` ofrece los nombres locales por número o solicita uno nuevo, llama a la búsqueda de GBIF y muestra los candidatos.
- `_choose_number()` valida la elección de un nombre o taxón; `_choose_multiple_numbers()` interpreta una lista de posiciones, `todos` o `0` para cancelar.
- `fetch_limited_occurrences()` pagina GBIF hasta alcanzar el total disponible o el límite `MAX_IMPORT_RECORDS`.
- `import_occurrences()` muestra los resultados y guarda los elegidos en una sola transacción; las claves que ya existen se omiten.
- `list_occurrences()` pregunta filtros opcionales y lista las copias locales; `show_occurrence()` muestra una por su clave.
- `edit_notes()` y `update_review_status()` cambian datos locales; `delete_occurrence()` elimina una copia previa confirmación.

Las operaciones que escriben usan `with session_factory.begin()`. Si el bloque termina normalmente, SQLAlchemy confirma la transacción; si ocurre una excepción, la revierte. En el bucle del menú se muestran errores de GBIF, de entrada y de base de datos sin ocultarlos.

### `gbif_client.py` — comunicación con GBIF

`GBIFClient` concentra las peticiones HTTP. Así, la lógica del menú y la base de datos no necesita conocer detalles de `requests` ni repetir URLs.

`search_taxa(scientific_name)` consulta:

```text
GET https://api.gbif.org/v2/taxon/search/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c
```

Envía `q=<nombre>`, `searchType=EXACT`, `searchContent=SCIENTIFIC` y `limit=10`. Solo devuelve resultados con `taxonID`.

`search_occurrences(taxon_key, country_code, year, limit)` consulta:

```text
GET https://api.gbif.org/v1/occurrence/search
```

Incluye `taxonKey`, `country`, `hasCoordinate=true`, `limit` y `offset`; `year` solo se envía cuando se especifica. El límite se valida entre 1 y 300. La aplicación solicita páginas de 20 y aplica un tope de 60 registros por importación.

Las respuestas HTTP fallidas, JSON con forma inesperada o un recuento inválido generan `GBIFAPIError`. El cliente usa un timeout para no dejar la consola esperando indefinidamente. No usa credenciales ni claves privadas.

### `models.py` — modelo ORM

`Base` es la base declarativa de SQLAlchemy. `Occurrence` describe la tabla local `occurrences`: sus atributos representan columnas y cada fila consultada puede convertirse en una instancia de esa clase.

Campos principales:

| Atributo Python | Procedencia o función |
|---|---|
| `occurrence_key` | `key` de GBIF; clave primaria local. Evita importar dos veces la misma ocurrencia. |
| `taxon_key` | `taxonKey` o `acceptedTaxonKey`; si faltan, se usa el taxón que eligió el usuario. |
| `scientific_name` | Nombre científico del registro o, si falta, el del taxón elegido. |
| `country_code`, `event_date`, `year` | Lugar y fecha informados por GBIF. |
| `decimal_latitude`, `decimal_longitude` | Coordenadas, si existen. |
| `dataset_key` | Clave del dataset publicador. |
| `gbif_url` | Enlace web al registro de GBIF. |
| `notes` | Nota editable propia de esta aplicación. |
| `review_status` | Estado local: `pending`, `reviewed` o `discarded`. |
| `raw_json` | Diccionario completo del registro recibido, para conservar los campos originales. |
| `created_at` | Fecha de creación de la fila local, establecida por la base. |

Esta versión tiene una sola tabla y no crea una tabla local de taxones o datasets; sus claves se guardan como datos asociados a la ocurrencia. Por eso el `taxon_key` de este proyecto pequeño no es una clave foránea local.

### `database.py` — motor y esquema

`build_engine()` crea el motor SQLAlchemy:

- Si existe `TAREA2_DB_URL`, usa esa URL.
- Si no, crea `data/` y usa `data/tarea2.sqlite`.
- Para SQLite configura el acceso desde la aplicación.

`initialize_database()` llama a `Base.metadata.create_all(engine)` y luego comprueba si la tabla ya tiene `review_status`. Si la base viene de la versión anterior, añade esa columna con el valor por defecto `pending`, conservando las filas. Es una actualización concreta para este campo, no un sistema general de migraciones: para futuros cambios de esquema hay que ampliar el mecanismo de migración antes de depender de él.

### `repository.py` — operaciones de datos

`OccurrenceRepository` recibe una sesión SQLAlchemy y agrupa las operaciones que trabajan con `Occurrence`. `app.py` coordina la interacción, mientras que el repositorio concentra las reglas de persistencia.

- `create_from_gbif()` valida la clave, rechaza duplicados, transforma los nombres de campos (`key` → `occurrence_key`, `decimalLatitude` → `decimal_latitude`, etc.), conserva el JSON original y añade el objeto a la sesión.
- `get()` busca una ocurrencia por su clave primaria.
- `list()` puede filtrar por fragmento de nombre científico, país y año; ordena por fecha de creación y limita el número de resultados.
- `update_notes()` solo cambia la nota local; informa si la clave no existe.
- `update_review_status()` acepta exclusivamente `pending`, `reviewed` o `discarded`.
- `delete()` elimina la fila local; informa si la clave no existe.

El repositorio hace `flush()` para enviar los cambios pendientes a la transacción. El `commit` o el `rollback` lo administra el bloque `session_factory.begin()` de la aplicación.

### `tests/test_crud.py` — pruebas

Las pruebas usan SQLite en memoria y sesiones aisladas:

- Verifican crear, leer, actualizar y borrar una ocurrencia.
- Comprueban filtros locales, cambios de estado, duplicados y claves inexistentes.
- Simulan paginación y comprueban que no se supera el tope de importación.
- Simulan fallos HTTP, JSON inesperado y registros inválidos; verifican que un registro inválido no se persiste.
- Comprueban que una base anterior recibe `review_status` sin perder sus filas.

No consultan la red ni utilizan `data/tarea2.sqlite`.
La descripción prueba por prueba y los comandos para ejecutarlas están en [PRUEBAS.md](PRUEBAS.md).

## 6. Cómo se corresponden ORM, base y CRUD

| Acción | Código que coordina | Código que accede a los datos | Efecto |
|---|---|---|---|
| Create | `app.import_occurrences()` | `repository.create_from_gbif()` | Inserta una o varias filas `Occurrence` dentro de una transacción. |
| Read lista | `app.list_occurrences()` | `repository.list()` | Recupera instancias ORM filtradas por nombre, país y año. |
| Read detalle | `app.show_occurrence()` | `repository.get()` | Recupera por `occurrence_key`. |
| Update nota | `app.edit_notes()` | `repository.update_notes()` | Modifica `notes`, no los datos de GBIF. |
| Update revisión | `app.update_review_status()` | `repository.update_review_status()` | Cambia el estado local validando sus tres valores posibles. |
| Delete | `app.delete_occurrence()` | `repository.delete()` | Borra la copia SQLite tras confirmación. |

El ORM no carga toda la base automáticamente: cada método del repositorio ejecuta una operación concreta mediante una sesión.

## 7. Instalación, ejecución y pruebas

Desde PowerShell, en la raíz del repositorio:

```powershell
cd tarea2
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Para probar el CRUD y las llamadas simuladas:

```powershell
python -m unittest discover -s tests -v
```

Para usar otro archivo SQLite sin cambiar el código:

```powershell
$env:TAREA2_DB_URL = "sqlite:///./data/pruebas.sqlite"
python app.py
```

La conexión a GBIF sí requiere Internet; la lectura, edición y borrado de copias ya guardadas no requieren consultar la API.

## 8. Cambios realizados y siguientes pasos

Las cuatro mejoras descritas en esta sección ya están implementadas:

1. **Importación por páginas:** GBIF se consulta con páginas de 20; `MAX_IMPORT_RECORDS` en `app.py` limita cada importación a las primeras 60 ocurrencias. Se pueden elegir varios resultados, escribir `todos` o cancelar con `0`. Los resultados posteriores al límite no se ofrecen en esta versión y las claves que ya estaban guardadas se omiten.
2. **Búsqueda local:** la opción 2 admite fragmentos del nombre científico, país ISO y año. Si se deja un campo vacío, no se aplica ese filtro.
3. **Estado de revisión:** cada copia empieza en `pending`; el menú permite cambiarla a `reviewed` o `discarded`. Los estados no sustituyen ni editan la clasificación de GBIF.
4. **Errores y persistencia:** las pruebas simulan fallos HTTP, JSON inesperado, recuentos inválidos y registros con coordenadas inválidas. También comprueban la paginación, los filtros y la actualización de una base anterior.

Como siguiente mejora, sería útil añadir reintentos controlados para respuestas HTTP `429` o `5xx`, y una prueba de integración del flujo completo de importación con la entrada del menú simulada. Si se añade un nuevo filtro remoto —por ejemplo `basisOfRecord`—, hay que pasarlo desde `app.py` hasta `GBIFClient.search_occurrences()` y comprobar el parámetro en una prueba. Solo se añade una columna al modelo si también se quiere guardar ese dato en SQLite.

La interfaz sigue siendo de consola. Si se incorpora una interfaz gráfica más adelante, puede reutilizar `GBIFClient` y `OccurrenceRepository` en lugar de duplicar sus reglas.

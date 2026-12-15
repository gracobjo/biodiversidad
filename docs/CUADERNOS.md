# Cuadernos del proyecto

Para explicarlos en clase antes de la ventana, el orden no es el 01–04. Es el de [GUION_CUADERNOS.md](./GUION_CUADERNOS.md): how-to de la API y la lista en memoria, ingesta con `ejecutar_ingesta`, how-to del ORM y análisis sin red. Ahí se dice qué cuaderno no abrir en ese tramo.

Los cuadernos viven en `notebooks/`. Se abren con Jupyter o con el editor.

El entorno virtual es la carpeta `.venv` de la raíz (Python 3.14, dependencias de `pyproject.toml`). `uv sync` instala ahí las librerías. En Jupyter o VS Code se elige el kernel **Python (biodiversidad)**: es el nombre con el que se registra el intérprete `.venv\Scripts\python.exe`.

Las rutas de salida ya no dependen de la carpeta desde la que se lance el kernel. Si el directorio de trabajo es la raíz del proyecto o `notebooks/`, los CSV, JSON y HTML van a `salidas_gbif_multiespecie/` y el JSON bruto de la exploración a `datos/registros_gbif_brutos.json`.

Ejecución habitual:

1. Activar el entorno (`.venv\Scripts\Activate.ps1`).
2. Abrir el cuaderno.
3. Elegir el kernel **Python (biodiversidad)**.
4. Ejecutar las celdas en orden. Si una celda se queda en `[*]` y no imprime el intérprete, interrumpe y vuelve a lanzarla con ese kernel.

La ventana de escritorio es `uv run python app_tkinter.py` (ingesta, consulta con CSV/JSON/mapa, indicadores, galería e informe) sobre `DB_URL`. El cuadro web es `uv run streamlit run app_web.py`. Antes de poblar o consultar: `uv run python -m herramientas.crear_bd` y `uv run python -m herramientas.migrar`.

Los indicadores de esa base MySQL están en la pestaña Indicadores de `uv run python app_tkinter.py`, la tercera de la ventana (antes van Traer datos de GBIF y Consultar). Al abrirla calcula el volumen de toda la base y dibuja el gráfico por país; el resto de temas se elige a la izquierda y, si hay varios gráficos, con los botones de esa zona. Se pueden marcar varias especies de una familia, en la misma comunidad y provincia: la comparación es la primera fila y el gráfico Por especie. Los nombres de la lista no llevan la cita del autor. Contraer datos oculta la tabla. Los mismos números salen por consola, sin gráfico, con `python src\kpi_volumen.py` y el resto de `kpi_*.py`, con el entorno activado. El detalle está en [documentacion_del_pipeline.md](./documentacion_del_pipeline.md#lectura-y-kpis).

## Cuál usar

Los cuatro cuadernos de exploración llevan un número. Abre el **01** primero. El **04** es el archivo de la primera versión: no empieces por ahí.

| Orden | Si quieres… | Cuaderno |
|---|---|---|
| 01 | Estudiar *Canis lupus* en España, separar lobo y perro, y mirar mortalidad | `exploracion_01_canis_lupus_espana_mortalidad.ipynb` |
| 02 | Listar especies de España y Portugal y luego bajar una especie | `exploracion_02_catalogo_especies_es_pt.ipynb` |
| 03 | *Canis lupus* en ES y PT, solo entre 1.000 y 3.000 m, sin perro doméstico | `exploracion_03_canis_lupus_es_pt_altitud.ipynb` |
| 04 | Consultar la primera exploración ibérica (muestra histórica) | `exploracion_04_archivo_catalogo_es_pt.ipynb` |
| | Ver especies de varias clases (no solo las aves más registradas) | `gbif_especies_por_clase_es_pt.ipynb` |
| | Varias especies a CSV y mapas, sin base de datos | `gbif_multiespecie_es_pt.ipynb` |
| | Llenar MySQL/SQLite vía `servicio_ingesta` | `ingesta_gbif_mysql.ipynb` y después `analisis_offline_gbif.ipynb` |
| | Ver cómo está construido el ORM y lanzar sus consultas | `consultas_orm_mysql.ipynb` |
| | Multi-especie SQLite/MySQL *paralelo* (histórico) | `gbif_multiespecie_es_pt_sqlite_mysql.ipynb` — solo referencia |

## Exploración de una especie

### `exploracion_01_canis_lupus_espana_mortalidad.ipynb`

Empieza por este. Cuaderno principal de una sola especie en **España**. Antes se llamaba `exploracion_biodiversidad_gbif_v7_mortalidad.ipynb`. Resuelve *Canis lupus* con `/v1/species/match`, descarga 2020–2026 con coordenadas, guarda el JSON bruto en `datos/registros_gbif_brutos.json` y separa lobo (`specificEpithet == lupus`) de perro (`familiaris`) antes de interpretar nada. Revisa vitalidad, protocolo de muestreo, evidencia de presencia y territorio GADM. El mapa distingue el epíteto, no el país.

Para repetir el análisis sin red, carga `datos/registros_gbif_brutos.json` y sigue desde la normalización.

La muestra de referencia del manual (600 registros, **293** lobos y **307** perros con la regla del proyecto) sale de este cuaderno, no del 04. El 04 reparte el mismo tope entre España y Portugal, así que la muestra española no coincide.

### `exploracion_02_catalogo_especies_es_pt.ipynb`

Catálogo vigente de España y Portugal. Antes se llamaba `exploracion_biodiversidad_gbif-v6-es-pt.ipynb`. Tiene dos fases: catálogo alfabético de especies en ES y PT (faceta `speciesKey`, nombre científico y nombre común) y, después, descarga paginada de `ESPECIE_OBJETIVO`. Incluye diagnóstico de filtros, normalización, CSV y mapa por país. Para trabajo nuevo de catálogo, usa este y no el 04.

### `exploracion_03_canis_lupus_es_pt_altitud.ipynb`

Consulta solo *Canis lupus* en España y Portugal, años 2020–2026, en la franja de 1.000 a 3.000 m, y aparta *Canis lupus familiaris*. Antes se llamaba `exploracion_biodiversidad_gbif-v5-es-pt.ipynb`. Exporta un CSV Darwin Core y `mapa_canis_lupus_es_pt.html`. No recorre un catálogo de especies.

La copia ya generada de ese CSV está archivada en `datos/canis_lupus_es_pt_2020_2026_darwin_core.csv`. Una ejecución nueva escribe otra copia en `salidas_gbif_multiespecie/` y no pisa el archivo de `datos/`.

### `exploracion_04_archivo_catalogo_es_pt.ipynb`

Archivo de la primera exploración ibérica. Antes se llamaba `exploracion_biodiversidad_gbif_v4_es_pt.ipynb`. Descubre especies en España y Portugal con facetas de `/v1/occurrence/search`, resuelve nombres comunes y descarga la especie elegida (por defecto *Canis lupus*). El tope es de unos 600 registros **en total** para los dos países, no 600 por país. El mapa pinta España y Portugal con colores distintos. El CSV y el HTML quedan en `salidas_gbif_multiespecie/`.

Úsalo como referencia histórica de aquella muestra. Para repetir el catálogo, el cuaderno vigente es el 02.

## Ingesta y análisis con base de datos

### `ingesta_gbif_mysql.ipynb`

Fase A del pipeline actual ([documentacion_del_pipeline.md](./documentacion_del_pipeline.md)). Llama a `servicio_ingesta.ejecutar_ingesta` (misma vía que la pestaña Traer datos y `herramientas.ingestar`). Hace falta `.env` con `DB_URL` y migraciones al día.

### `analisis_offline_gbif.ipynb`

Fase B. Lee la base de `DB_URL` (MySQL o SQLite) con `src/consulta_gbif.py`, que abre `get_session()` y usa `BiodiversidadRepository`: resumen, ocurrencias, filtro de lobo silvestre, territorio, datasets, campos dentro de `raw_json` y mapa Folium. La celda de multimedia cuenta `$.media` con `json_array_length` en SQLite y con `JSON_LENGTH` en MySQL. El mapa llama a `activar_enlaces_externos` para que la ficha de GBIF se abra desde la vista del cuaderno. No llama a la API. La misma consulta está en la pestaña Consultar de `uv run python app_tkinter.py`: al abrir muestra la tabla y la ficha del registro. El país admite un código ISO, varios o Todos. Desde y Hasta admiten un año (`2018`) o una fecha (`2018-03-01`); el mismo valor en los dos acota ese año o ese día, y Hasta vacío llega hasta hoy. El mapa y el CSV salen de las filas que quedan en pantalla. Si el país no se ha descargado, el contador queda en cero y lo indica.

Las copias en Markdown de estos cuadernos en `docs/exportaciones/` son históricas y pueden contener código retirado; usa los `.ipynb` versionados. El mapa Folium del análisis offline no se incrusta: queda en `salidas_gbif_multiespecie/mapa_ocurrencias_gbif.html`.

### `consultas_orm_mysql.ipynb`

Explica el ORM de `src/` y consulta MySQL con él. No llama a GBIF y no escribe en la base. Recorre las cuatro piezas: `Base` y las clases de `models.py` (`mapped_column` y `relationship`), la sesión de `get_session()` a partir de `.env`, un `select()` con el SQL que recibe MySQL, el cruce de ocurrencia y taxón, la comparación de especies de una familia, la lectura de `raw_json` y el `FiltroKpi` de Indicadores. Los nombres salen de `canonical_name`. Hace falta MySQL en marcha, la base `gbif_biodiversidad` y `.env`. El kernel es el de `.venv`. Un conteo sigue siendo de registros publicados.

### `gbif_especies_por_clase_es_pt.ipynb`

Catálogo para ver especies antes de lanzar el multi-especie. Usa la misma función que *Cargar especies disponibles* en Traer datos de GBIF: cinco especies con coordenadas de Mammalia, Squamata, Amphibia, Insecta, Magnoliopsida, Liliopsida y Aves, en España y Portugal (2000–2026). Muestra clase, familia y el recuento, y guarda `salidas_gbif_multiespecie/especies_por_clase_es_pt.csv`. No descarga ocurrencias ni crea base de datos. Si una clase no responde, se omite y la celda termina con el resto. Los nombres se pueden copiar a `ESPECIES_OBJETIVO` de `gbif_multiespecie_es_pt.ipynb`. El kernel tiene que ser **Python (biodiversidad)** (el intérprete de `.venv`).

### `gbif_multiespecie_es_pt.ipynb`

Recorre una lista fija:

- *Canis lupus*
- *Lynx pardinus*
- *Ursus arctos*
- *Gypaetus barbatus*

Para cada una resuelve `/v1/species/match` y descarga `/v1/occurrence/search` en España y Portugal, con coordenadas y con un máximo de 600 registros por país. Limpia URLs de `media`, escribe un CSV por especie y un CSV maestro `gbif_multiespecie_es_pt.csv`, y genera un mapa HTML por especie más `mapa_comparativo_multiespecie_es_pt.html` (una capa por especie). Todo queda en `salidas_gbif_multiespecie/`.

No crea tablas. Si solo necesitas archivos y mapas, usa este.

### `gbif_multiespecie_es_pt_sqlite_mysql.ipynb`

Es el mismo pipeline multi-especie y añade la sección 5 de persistencia. El nombre anterior era `gbif_multiespecie_es_pt (1).ipynb`; se renombró para que no parezca un duplicado de Windows.

Después de los CSV y los mapas:

- crea `salidas_gbif_multiespecie/biodiversidad_gbif.db` (SQLite) con `taxones`, `ocurrencias`, `ocurrencia_media` y la vista `vw_ocurrencias_completas`;
- si `ACTIVAR_MYSQL = True` y existe un `.env` con `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` y `MYSQL_DATABASE`, repite la carga en MySQL 8.

Ese esquema no es el de `docs/schema_gbif_sqlite.sql`. La base que usan `src/` y la interfaz es `datos/gbif_biodiversidad.sqlite` (taxones, organizaciones, datasets y ocurrencias, con el JSON completo del Registry). No mezcles las dos.

## Lectura de los resultados

Un recuento de filas es un recuento de registros GBIF, no de individuos. *Canis lupus* incluye perros mientras no se filtre `specificEpithet`. El año en curso está incompleto. Si el total que anuncia la API supera el máximo del cuaderno, las cifras describen la muestra descargada.


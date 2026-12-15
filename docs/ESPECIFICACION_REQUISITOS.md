> **v0.2.** La ventana de escritorio es solo `app_tkinter.py`. `interfaz_gbif.py`, `src/ingesta_gbif_sqlite.py`, `src/volcarEndpoints.py` y `src/prueba_lectura_sqlite.py` se retiraron. La guía de uso es [GUIA_USO.md](./GUIA_USO.md).

# Especificación de requisitos

Sistema de consulta, ingesta y análisis de ocurrencias de biodiversidad a partir de la API pública de GBIF. Cubre los cuadernos de `notebooks/`, el código de `src/` y la ventana `app_tkinter.py` (SQLite o MySQL, según `DB_URL`). El cuadro Streamlit (`app_web.py`) es de solo lectura. El cribado ambiental preliminar añade un cliente React/Leaflet y una API FastAPI independientes de esos flujos; su guía está en [CRIBADO_MVP.md](./CRIBADO_MVP.md).

Los casos de uso están en [CASOS_DE_USO.md](./CASOS_DE_USO.md). Los diagramas están en [UML.md](./UML.md). El manual operativo sigue en [MANUAL_USUARIO.md](./MANUAL_USUARIO.md).

## 1. Alcance

Dentro del alcance:

- Resolver un nombre científico contra el Backbone Taxonomy de GBIF.
- Descargar ocurrencias georreferenciadas, paginadas, para uno o varios países.
- Separar lobo silvestre y perro doméstico cuando el taxón es *Canis lupus*.
- Normalizar territorio con GADM cuando la respuesta lo trae.
- Exportar CSV, JSON y mapas HTML.
- Persistir de forma idempotente en SQLite o en MySQL 8.
- Consultar la base local sin volver a llamar a la API.
- Calcular indicadores de la base MySQL (volumen, territorio, cobertura, evidencia, taxonomía, calidad y publicadores), sobre toda la base o acotados por país y por tiempo.
- Filtrar un listado de ocurrencias ya cargado por país, año, provincia y epíteto.
- Repetir la descarga para un catálogo corto de especies y compararlas en un mapa.
- Realizar un cribado preliminar de biodiversidad para una parcela española, con consulta espacial a GBIF, cruce con un catálogo legal suministrado por el usuario, mapa y exportaciones Excel y PDF.

Fuera del alcance:

- Sustituir el portal de GBIF o republicar datasets.
- Estimar abundancia o tamaño de población.
- Editar registros en GBIF.
- Autenticación de usuarios de la aplicación.
- Considerar el cribado una evaluación ambiental definitiva o acreditar la ausencia de especies protegidas.

## 2. Actores

| Actor | Qué hace |
|---|---|
| Persona investigadora | Elige especie, ámbito y periodo, interpreta tablas y mapas. |
| Persona analista | Valida cobertura, nulos, epíteto y territorio. |
| Persona ingeniera de datos | Crea la base, lanza la ingesta y revisa la idempotencia. |
| API GBIF | Fuente externa. No forma parte del sistema. |
| MySQL 8 | Destino opcional. Tiene que estar instalado, en marcha y con la base `gbif_biodiversidad` creada antes de poblar o consultar. |
| SQLite del pipeline | Archivo `datos/gbif_biodiversidad.sqlite`. Tiene que estar iniciado (esquema aplicado) antes de las consultas. El archivo homónimo de la raíz no es esta base. |
| Persona consultora ambiental | Introduce una parcela, interpreta el cribado y descarga sus resultados. |
| Persona responsable del catálogo legal | Prepara y revisa el JSON de especies para seleccionarlo en Streamlit o configurar `CRIBADO_CATALOGO`. |
| Catastro de la DGC | Servicio WFS externo de geometrías catastrales, dentro de su ámbito territorial. |
| IGN | Servicios WMS externos de ortofoto PNOA y cartografía topográfica. |

## 3. Requisitos funcionales

### Consulta a la API

| ID | Requisito |
|---|---|
| RF-01 | El sistema busca nombres científicos exactos en el GBIF Backbone mediante `GET /v2/taxon/search/{datasetKey}` (`searchType=EXACT`, `searchContent=SCIENTIFIC`) y convierte `taxonID` en el `taxonKey` numérico de Occurrence API. |
| RF-02 | La descarga de ocurrencias usa `GET /v1/occurrence/search`, pagina con `limit` máximo 300 y se detiene con `endOfRecords` o con el máximo configurado. |
| RF-03 | La sesión HTTP reintenta 429 y errores 5xx. En la red de la Junta, la verificación TLS usa el almacén de Windows (`truststore`) porque el proxy Netskope sustituye el certificado. |
| RF-04 | Se puede limitar por uno o varios países (código ISO de dos letras, no solo `ES` y `PT`), por un año, por un intervalo de años o por un intervalo de fechas (`2018-03-01`), y por presencia de coordenadas. En la ventana, Hasta vacío llega hasta hoy. |
| RF-05 | De cada registro se conservan los campos Darwin Core usados en el análisis y, en el pipeline de `src/`, el JSON íntegro en `raw_json`. |
| RF-06 | Si el taxón es *Canis lupus*, el sistema puede quedarse solo con `specificEpithet = lupus` y excluir el epíteto infraespecífico `familiaris`. |
| RF-07 | El territorio de análisis preferente es `gadm` (comunidad, provincia, municipio). `stateProvince` se conserva porque no siempre equivale a una comunidad autónoma. |
| RF-08 | Se puede extraer evidencia de presencia (`dynamicProperties` / `samplingProtocol`) y vitalidad (`vitality`) cuando el registro las trae. |

### Exportación y mapas

| ID | Requisito |
|---|---|
| RF-09 | Un resultado tabular se exporta a CSV (UTF-8 con BOM) y a JSON. |
| RF-10 | Un resultado con coordenadas se exporta a HTML de Folium, con teselas que no exigen clave (OpenStreetMap y Esri) y un enlace a la ficha GBIF. |
| RF-11 | El cuaderno multi-especie escribe un CSV y un mapa por especie, más un CSV maestro y un mapa con una capa por especie. |

### Persistencia

| ID | Requisito |
|---|---|
| RF-12 | `uv run python -m herramientas.crear_bd` crea las tablas del ORM en la base de `DB_URL` (SQLite o MySQL). Volver a ejecutarlo no borra datos. `docs/schema_gbif_sqlite.sql` y `docs/schema_gbif.sql` documentan el mismo modelo. |
| RF-13 | El mismo modelo sirve en MySQL 8 si `DB_URL` apunta a ese servidor. |
| RF-14 | La ingesta de `src/` inserta taxón, organizaciones (`/v1/organization/{key}`), datasets (`/v1/dataset/{key}`) y ocurrencias, en ese orden, con upsert por clave primaria. |
| RF-15 | Las consultas de análisis (resumen, ocurrencias, territorio, ranking de datasets y campos JSON) funcionan contra SQLite y contra MySQL sin llamar a la API. `notebooks/consultas_orm_mysql.ipynb` explica el mapeo de `src/models.py` y lanza esas consultas sobre MySQL con `get_session()`. No escribe en la base. |
| RF-16 | El cuaderno `gbif_multiespecie_es_pt_sqlite_mysql.ipynb` puede guardar el lote multi-especie en `salidas_gbif_multiespecie/biodiversidad_gbif.db` y, si se activa, en MySQL. Ese esquema es distinto del de RF-12. |

### Interfaz de escritorio

| ID | Requisito |
|---|---|
| RF-17 | La interfaz muestra el resultado de Taxon API v2 y de `/v1/occurrence/search`. |
| RF-18 | La pestaña Traer datos de GBIF resuelve el nombre, pagina ocurrencias con coordenadas, pide organización y dataset, y guarda. Buscar país escribe el código ISO a partir del nombre en español o en inglés (`src/paises_gbif.py`); pulsar una fila lo añade a Países. Se puede cancelar antes de escribir. La base tiene que existir (`herramientas.crear_bd` y `herramientas.migrar`). *SALIR*, a la derecha de *Actualizar conteos*, cierra la ventana. |
| RF-19 | Permite lanzar las consultas de RF-15, limitadas a la especie elegida, y exportar la tabla de esa especie a CSV, JSON y HTML. El nombre del fichero y el contenido identifican la especie. |
| RF-20 | Consultar filtra en la base por especie, país, fechas, comunidad, provincia y localidad, y por las casillas de calidad. *Buscar en la tabla* recorta el texto ya cargado sin otra consulta. |
| RF-21 | El catálogo de especies con coordenadas muestra cinco especies de Mammalia, Squamata, Amphibia, Insecta, Magnoliopsida, Liliopsida y Aves, con clase y familia, aunque no sean las más registradas del país. En Traer datos de GBIF, Cargar especies disponibles usa los países y el periodo de esa pestaña; pulsar una fila deja ese nombre como especie a descargar. |

### Indicadores de la base MySQL

| ID | Requisito |
|---|---|
| RF-22 | Sobre la base de `DB_URL` (MySQL o SQLite), `src/kpis/` calcula volumen, territorio GADM, cobertura de campos, evidencia y vitalidad, lobo frente a perro, fotografía, hábitat, incertidumbre de la coordenada, publicadores, diversidad, espacial y tendencias. La ventana abre Traer datos de GBIF, Consultar, Indicadores y Galería. Indicadores muestra la tabla y un gráfico del mismo recuento (`src/kpis/grafico.py`). País, fechas, comunidad, provincia, familia y las especies marcadas aplican el recorte de RF-04. Las listas usan el nombre canónico, sin la cita del autor. Si no hay ninguna casilla marcada, entran todas las especies de la familia elegida. Con dos o más especies, la tabla y el gráfico abren por la comparación entre ellas. Si el tema tiene varios gráficos, se muestra uno cada vez. La tabla se puede contraer. Los mismos temas se imprimen, sin gráfico, con `uv run python src/kpi_*.py`. Un conteo de ocurrencias mide esfuerzo de publicación, no abundancia. La proporción normalizada del informe exige antes `uv run python -m herramientas.esfuerzo --clase CLASE` (el argumento `--clase` es obligatorio). Sin esa tabla, el gráfico del informe dibuja los registros por año y lo dice en el título; no deja los ejes en 0–1. El HTML del informe explica, bajo cada sección, qué es cada variable. |

### Cribado ambiental preliminar

Estos requisitos describen la implementación actual de `src/cribado/` y `frontend/`; no sustituyen los RF de ingesta y consulta anteriores.

| ID | Requisito |
|---|---|
| RF-C01 | La persona usuaria elige referencia catastral de 14 o 20 caracteres o un archivo GeoJSON, KML o ZIP de shapefile. Para una referencia de 20 caracteres se consulta en el WFS la parcela identificada por los primeros 14. La API JSON acepta geometría o Feature GeoJSON; la subida también admite FeatureCollection poligonal. |
| RF-C02 | El ZIP debe contener un único shapefile con `.shp`, `.shx`, `.dbf` y `.prj`; se lee su CRS y se reproyecta a EPSG:4326. Los polígonos válidos de un archivo se unen en un área de estudio. Se rechazan geometrías no poligonales, enlaces remotos KML, GeoJSON con CRS heredado y rutas inseguras en ZIP. |
| RF-C03 | Se elige un radio de 1, 5 o 10 km. El buffer se calcula en la zona UTM correspondiente al centroide: ETRS89 para la península y Baleares y WGS84 para Canarias; la salida se expresa en EPSG:4326. |
| RF-C04 | Se consultan páginas de GBIF para el rectángulo envolvente del buffer con país ES, coordenadas, sin problemas geoespaciales, incertidumbre entre 0 y 1000 m y periodo configurable de 1 a 100 años, 15 por defecto. Se consultan por separado CC0 1.0 y CC BY 4.0, se comprueba la licencia de cada cita y se filtran los puntos por el polígono real del buffer. |
| RF-C05 | El catálogo JSON local se consulta por `speciesKey` y después por nombre exacto de especie. Admite `EN_PELIGRO`, `VULNERABLE`, `LESRPE` e `INVASORA`, no la categoría global UICN como clasificación española. En el modo territorial preliminar, la especie prevalece sobre género y familia; se aplican reglas y excepciones curadas y ámbitos reconocidos por región aproximada de cada cita. Los casos dudosos quedan pendientes. Los catálogos sin ese modo conservan su comportamiento anterior. Véase [CRIBADO_MVP.md](./CRIBADO_MVP.md). |
| RF-C06 | Para cada especie con nombre se devuelven número de citas, distancia mínima a la parcela original, última observación e incertidumbres media y mínima. Un punto interior o en el borde tiene distancia cero. Las citas sin nombre se contabilizan aparte y no se incluyen en el mapa ni las exportaciones. |
| RF-C07 | El mapa Leaflet muestra parcela, buffer y citas, con fondos WMS PNOA y topográfico del IGN. La prioridad según los estatus aplicados es crítica para `EN_PELIGRO`/`VULNERABLE`, después protegida para `LESRPE` e invasora para `INVASORA`; sin estatus aplicado, es revisión si hay coincidencias pendientes y general si no las hay. Las citas generales se ocultan por defecto y pueden mostrarse. |
| RF-C08 | El panel muestra contadores de **especies** por prioridad, detalles de coincidencias y avisos de taxonomía incompleta; permite buscar por nombre científico y ordenar la tabla por distancia mínima. El conteo de citas se muestra por separado. |
| RF-C09 | El Excel contiene las hojas `Resumen_Especies`, `Registros_Detalle`, `Atribucion_GBIF` y `Catalogo`. Conserva los estatus aplicados, pendientes y fuera de ámbito, vías y metadatos disponibles. La atribución cuenta las citas exportadas por `datasetKey`; el detalle conserva las licencias y los datos de publicación disponibles. |
| RF-C10 | El PDF contiene datos de la parcela, especies con coincidencias aplicadas o pendientes, detalles disponibles, aviso de cribado preliminar y atribución de datasets GBIF. El pie identifica la versión y fecha disponible del catálogo. La versión actual no incluye una imagen del mapa. |
| RF-C11 | En la portada de Streamlit, si el servidor escucha en localhost, se puede seleccionar un JSON legal y arrancar FastAPI y Vite en puertos locales libres. Si no se selecciona archivo, se usa `CRIBADO_CATALOGO` si está configurado. El gestor valida el catálogo, permite abrir el cliente y detener únicamente sus procesos; exige detenerlos antes de cambiar de catálogo. |
| RF-C12 | El formulario ofrece referencias catastrales de ejemplo que rellenan el campo sin iniciar el análisis. Indica que con un catálogo vacío deben activarse las citas generales para verlas en el mapa. |
| RF-C13 | Tras el análisis, el panel explica cómo exportar el Excel, descargar los nombres y contrastarlos con fuentes oficiales antes de preparar o actualizar el JSON legal. Ofrece un TXT UTF-8 con nombres científicos únicos ordenados, de todas las especies detectadas independientemente del filtro de la tabla; se deshabilita si no hay especies. |

## 4. Requisitos no funcionales

| ID | Requisito |
|---|---|
| RNF-01 | Python 3.14. Dependencias declaradas en `pyproject.toml`. |
| RNF-02 | La paginación y la pausa entre páginas respetan el límite de GBIF. Una ingesta de referencia (1.000 por país, dos países) termina en el orden de unas decenas de segundos cuando la red responde. |
| RNF-03 | Una carga interrumpida no deja una transacción a medias: SQLite y MySQL hacen commit al final o rollback. |
| RNF-04 | Repetir la ingesta con las mismas claves no duplica filas. |
| RNF-05 | Las consultas locales no necesitan red. La descarga sí. |
| RNF-06 | La contraseña de MySQL está en `.env` y no se versiona. `src/db_config.py` solo la lee. |
| RNF-07 | Los cuadernos y la interfaz se pueden volver a ejecutar cambiando especie, países, años y máximo. |
| RNF-08 | Los textos de la interfaz y de los mensajes de error están en español. |
| RNF-09 | La interfaz no bloquea la ventana durante la descarga ni durante las consultas. |
| RNF-C01 | El cribado necesita acceso a GBIF y, si se usa una referencia, a Catastro. El objetivo de 30 segundos es orientativo, no está garantizado ni se impone como límite. |
| RNF-C02 | La subida admite hasta 20 MiB, 100 MiB descomprimidos y 10.000 geometrías. Si la paginación de GBIF alcanza su límite de 100.000 resultados, se informa del error en lugar de devolver un resultado truncado como completo. |
| RNF-C03 | El cribado no guarda resultados en SQLite o MySQL: el cliente conserva el JSON de la respuesta y lo envía a la API para exportar. Las exportaciones reflejan ese JSON y no constituyen una certificación verificable. |
| RNF-C04 | El catálogo legal debe existir y estar configurado; no se distribuye un catálogo oficial. Los estatus aplicados y pendientes son preliminares y requieren revisión experta; una especie sin coincidencia no se considera demostrablemente no protegida. |
| RNF-C05 | El despliegue comercial requiere controles de acceso, observabilidad, gestión de grandes descargas y revisión legal; la implementación actual no ofrece autenticación ni aislamiento multiinquilino. |
| RNF-C06 | El arranque desde Streamlit está pensado para uso local; el JSON seleccionado se copia temporalmente durante la ejecución y se elimina al detener los servicios. Un cierre abrupto puede dejar procesos o archivos temporales. |

## 5. Datos persistentes

Modelo de `src/` (SQLite y MySQL), una fila por clave de GBIF:

| Tabla | Clave | Origen |
|---|---|---|
| `taxones` | `taxon_key` | `/v2/taxon/search/{datasetKey}` (GBIF Backbone) |
| `organizaciones` | `organization_key` | `/v1/organization/{key}` |
| `datasets` | `dataset_key` | `/v1/dataset/{key}` |
| `ocurrencias` | `occurrence_key` | `/v1/occurrence/search` |

`ocurrencias` referencia a las otras tres. En MySQL esas claves foráneas son anulables: si el registro cita un taxón, un dataset o una organización que no está en el catálogo, el ORM deja la clave vacía y guarda la ocurrencia. En SQLite las claves foráneas solo se comprueban si la conexión ejecuta `PRAGMA foreign_keys = ON`. `raw_json` guarda la respuesta original (tipo `TEXT` en SQLite y `JSON` en MySQL). Las clases `Taxon`, `Organizacion`, `Dataset` y `Ocurrencia` de `src/models.py` mapean estas tablas.

Modelo del cuaderno multi-especie con base de datos: `taxones`, `ocurrencias`, `ocurrencia_media`, vista `vw_ocurrencias_completas`, archivo `salidas_gbif_multiespecie/biodiversidad_gbif.db`.

El cribado usa un catálogo JSON externo y devuelve resultados al cliente; no escribe las tablas anteriores. El contrato devuelve `parcela`, `buffer`, `ocurrencias`, `especies` y metadatos como `superficie_m2`, `centroide`, `radio_m` y `catalogo_version` en el nivel raíz.

## 6. Interfaces externas

| Interfaz | Uso |
|---|---|
| `https://api.gbif.org/v2/taxon/search/{datasetKey}` | Búsqueda taxonómica exacta dentro del GBIF Backbone. |
| `https://api.gbif.org/v2/taxon/{datasetKey}/{taxonKey}/info` | Detalle taxonómico y nombres vernáculos. |
| `https://api.gbif.org/v1/occurrence/search` | Ocurrencias. `limit` ≤ 300. |
| `https://api.gbif.org/v1/organization/{key}` | Institución publicadora, solo en la ingesta de `src/`. |
| `https://api.gbif.org/v1/dataset/{key}` | Metadatos del dataset, solo en la ingesta de `src/`. |
| MySQL 8 o SQLite, vía `DB_URL` en `.env` (`app_tkinter.py`, `app_web.py`, cuadernos y `src/kpi_*.py`) | Destino. La sesión la abre `src/database.get_session`. |
| Sistema de archivos | `datos/`, `salidas_gbif_multiespecie/`, `notebooks/`. |
| `https://ovc.catastro.meh.es/INSPIRE/wfsCP.aspx` | WFS de parcelas catastrales de la DGC para el cribado. |
| `https://www.ign.es/wms-inspire/pnoa-ma` | WMS PNOA, capa `OI.OrthoimageCoverage`. |
| `https://www.ign.es/wms-inspire/mapa-raster` | WMS cartográfico, capa `mtn_rasterizado`. |
| FastAPI del cribado | `POST /cribados`, `POST /cribados/archivo`, `POST /exportar/excel` y `POST /exportar/pdf`. |

## 7. Restricciones

- Un registro GBIF no es un individuo.
- El `taxonKey` de *Canis lupus* mezcla lobo y perro hasta que se filtra el epíteto.
- El máximo de registros es una muestra. El campo `count` de la API es el total disponible.
- Las coordenadas de observaciones sensibles pueden estar ofuscadas (`coordinateUncertaintyInMeters` de decenas de kilómetros).
- En la red corporativa, sin `truststore`, la descarga falla con `CERTIFICATE_VERIFY_FAILED`.
- MySQL solo funciona si el servidor acepta la conexión. SQLite no necesita servidor.
- La DGC no cubre todos los territorios forales; se puede aportar una geometría cuando no haya respuesta catastral.
- El cruce legal no resuelve automáticamente sinónimos, subespecies, diferencias autonómicas ni vigencia normativa. El resultado requiere revisión experta.
- GBIF Search no emite DOI de descarga; para publicar el resultado debe revisarse la atribución y, cuando corresponda, registrar un conjunto derivado.

## 8. Criterios de aceptación

`uv run pytest -q` comprueba el repositorio y los indicadores principalmente sobre SQLite en memoria, sin servicios externos. La excepción `test_url_especie_lince_472_mysql_y_exportado` consulta la base configurada localmente y se omite si no contiene exactamente 472 ocurrencias de *Lynx pardinus* para España y Portugal entre 2015 y 2025. `.env` puede definir la conexión, pero no contiene esos datos. El criterio histórico de 2.000 ocurrencias de *Canis lupus* (ES y PT, máximo 1.000 por país) ya no se comprueba con `src/prueba_lectura_sqlite.py`: ese script no existe.

Para el cribado, `tests/test_cribado.py` y `tests/test_cribado_entrega2.py` comprueban, entre otros, proyección, filtros y paginación, importación vectorial, atribución y exportación. La construcción del cliente se comprueba con `npm run build` en `frontend/`. Las pruebas automatizadas no garantizan la disponibilidad de los servicios externos ni el tiempo de respuesta.

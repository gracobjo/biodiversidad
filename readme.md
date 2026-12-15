# Exploración de Biodiversidad con la API Pública de GBIF

![Python](https://img.shields.io/badge/Python-3.14-3776AB?style=flat-square&logo=python&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2-D71F00?style=flat-square&logo=sqlalchemy&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.0-4479A1?style=flat-square&logo=mysql&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-Data_Analysis-150458?style=flat-square&logo=pandas&logoColor=white)
![Folium](https://img.shields.io/badge/Folium-Interactive_Maps-77B829?style=flat-square&logo=leaflet&logoColor=white)
![GBIF API](https://img.shields.io/badge/GBIF-OpenAPI_v1-4BA82E?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-blue?style=flat-square)

Aplicación en Python (`gracobjo/biodiversidad`) para consultar la API REST pública de **GBIF** (*Global Biodiversity Information Facility*), persistir las ocurrencias en **MySQL 8** (mediante **SQLAlchemy 2**) o en **SQLite**, explorarlas sin depender de la red, cartografiarlas y calcular indicadores ecológicos y de calidad de datos. La especie, el país y el periodo se configuran dinámicamente en cada consulta.

---

## Instalación

```bash
uv sync
cp .env.example .env   # rellena DB_URL o las piezas MySQL
uv run python -m herramientas.crear_bd
uv run python -m herramientas.migrar
uv run python app_tkinter.py
# o
uv run streamlit run app_web.py
```

Equivalente con pip (mismo `pyproject.toml`): `pip install -e .` dentro del venv.

## 🎯 ¿Qué resuelve este proyecto?

Trabajar con datos abiertos de biodiversidad requiere ir más allá de descargar una tabla y pintar puntos en un mapa. Este repositorio cubre la descarga, la persistencia relacional-documental, la consulta *offline* y la auditoría de los sesgos habituales en repositorios agregados:

1. **Resolución taxonómica dinámica (Taxon API v2):** los nombres científicos exactos se buscan en el *GBIF Backbone* (`taxonID`), que se usa como `taxonKey` para las ocurrencias. Incluye un catálogo por clases (mamíferos, escamosos, anfibios, insectos, plantas y aves, cinco especies por clase).
2. **Consulta multicriterio y paginada (`/v1/occurrence/search`):** permite filtrar por uno o varios códigos ISO de país, un año, un intervalo de años o de fechas, paginando con `offset`/`limit` sobre una sesión HTTP persistente con reintentos (`urllib3.Retry`).
3. **Persistencia unificada y dos clientes:**
   * **`uv run python app_tkinter.py`:** Traer datos, Consultar (CSV/JSON/mapa), Indicadores, Galería e Informe.
   * **`uv run streamlit run app_web.py`:** cuadro de mando de solo lectura (MySQL local o SQLite exportado).
4. **Indicadores de calidad y esfuerzo (`src/kpis/`):** análisis de volumen, cobertura territorial GADM, completitud de campos, tipo de evidencia, desambiguación taxonómica, incertidumbre espacial y entidades publicadoras. Un conteo de registros mide esfuerzo de publicación, no abundancia.
5. **Desambiguación lobo vs. perro (*Canis lupus*):** `taxonKey=5219173` agrupa lobo silvestre (`specificEpithet == 'lupus'`) y perro doméstico (`familiaris`), permitiendo aislar ambos grupos en consultas, mapas e indicadores. En la muestra de 600 registros del cuaderno 01, con la regla del proyecto (perro = `familiaris` en el epíteto específico o en el infraespecífico) salen **293** lobos y **307** perros (51,2 %). Esa cifra es de esa descarga, no de toda la base.

---

## 📈 Evolución arquitectónica del proyecto

Detalle por fase en [CHANGELOG.md](./CHANGELOG.md). Resumen:

| Fase | Hito | Artefactos |
| :--- | :--- | :--- |
| **1 / 1b** | API GBIF y multi-especie | Sesión HTTP, Registry |
| **2** | Notebooks de exploración | `notebooks/exploracion_0*.ipynb` |
| **3** | Persistencia MySQL/SQLite + `raw_json` | esquemas, `.env` |
| **4** | ORM SQLAlchemy 2 | `models`, `repository`, `database` |
| **5** | KPIs + GUI Tkinter | `src/kpis/`, `app_tkinter.py` |
| **6** | Espacial y diversidad | EOO/AOO, `kpi_espacial`, `kpi_diversidad` |
| **7** | Tendencias y esfuerzo | `esfuerzo_referencia`, Theil-Sen |
| **8** | Ingesta avanzada | DWCA/Download API, `retirado_en` |
| **9** | Galería e informe | `galeria_imagenes`, `informes/` |
| **10** | Streamlit | `app_web.py`, `exportar_sqlite` |
| **0.2** | Limpieza | Un solo camino de ingesta; sin `interfaz_gbif` |

---

## 🗂️ Estructura del repositorio

```text
biodiversidad/
├── .env.example                       # Plantilla sin secretos. El .env real no se versiona
├── .env                               # Credenciales locales (DB_URL o DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME)
├── pyproject.toml / uv.lock           # Gestión reproducible de dependencias con uv
├── app_tkinter.py                     # Ventana (ORM): Traer datos, Consultar, Indicadores, Galería; SALIR cierra
├── app_web.py                         # Cuadro de mando Streamlit (solo lectura): uv run streamlit run app_web.py
├── pages/                             # Páginas Streamlit: Resumen…Informe, Ingestas
├── .streamlit/secrets.toml.example    # Plantilla de secretos (DB_URL); secrets.toml no se versiona
├── herramientas/exportar_sqlite.py    # Recorte SQLite para publicar en Community Cloud
├── src/web/                           # Filtros, caché, arranque y sesión del cuadro de mando
├── notebooks/                         # Cuadernos Jupyter (Guía en docs/CUADERNOS.md)
│   ├── exploracion_01_canis_lupus_espana_mortalidad.ipynb  # Punto de partida (auditoría n=600)
│   ├── exploracion_02_catalogo_especies_es_pt.ipynb
│   ├── exploracion_03_canis_lupus_es_pt_altitud.ipynb
│   ├── exploracion_04_archivo_catalogo_es_pt.ipynb        # Archivo histórico
│   ├── gbif_especies_por_clase_es_pt.ipynb
│   ├── gbif_multiespecie_es_pt.ipynb
│   ├── gbif_multiespecie_es_pt_sqlite_mysql.ipynb
│   └── consultas_orm_mysql.ipynb       # Construcción del ORM y consultas a MySQL, sin escribir
├── src/                               # Núcleo ORM, ingesta, adaptadores, GUI e indicadores
│   ├── db_config.py                   # Carga de variables de entorno desde .env con python-dotenv
│   ├── database.py                    # Motor SQLAlchemy, SessionLocal y contextmanager get_session()
│   ├── models.py                      # Entidades ORM: Taxon, NombreVernaculo, Organizacion, Dataset, Ocurrencia
│   ├── repository.py                  # BiodiversidadRepository (upserts masivos y consultas tipadas)
│   ├── gbif_cliente.py                # Sesión, match, UICN, vernáculos y listar_especies_con_coordenadas
│   ├── esquema_actual.sql             # Volcado de la base MySQL 8 ya creada
│   ├── consulta_gbif.py               # Fachada pandas para cuadernos (species_key, retirados)
│   ├── servicio_ingesta.py            # Ingesta: búsqueda, partición, Download API
│   ├── gui_tk.py                      # Fachada: from gui_tk import lanzar_gui
│   ├── gui/                           # Ventana Tkinter, una pestaña por módulo
│   │   ├── app.py                     # Cuaderno, cola de eventos y lista de pestañas
│   │   ├── comun.py                   # Fechas, países y textos, sin crear controles
│   │   ├── filtros.py                 # Formulario de Indicadores: periodos y exclusiones
│   │   ├── uicn.py                    # Nombre común y color de la categoría global UICN
│   │   ├── hilos.py                   # Hilo de descarga, cancelación y progreso
│   │   ├── pestana_descarga.py        # Traer datos de GBIF
│   │   ├── pestana_consultar.py       # Tabla, ficha, CSV y mapa
│   │   ├── pestana_indicadores.py     # Temas, especies, gráficos e informe
│   │   └── pestana_galeria.py         # Miniaturas StillImage (48/página)
│   ├── paises_gbif.py                 # Códigos ISO de GBIF y el nombre en español, para buscar país
│   ├── mapa_enlaces.py                # Apertura de fichas GBIF desde mapas generados en cuadernos
│   ├── kpis/                          # Consultas analíticas de indicadores, un módulo por tema
│   ├── kpi_volumen.py                 # CLI: distribución por país, año y mes
│   ├── kpi_territorio.py              # CLI: desglose GADM (comunidad, provincia, municipio)
│   ├── kpi_cobertura.py               # CLI: porcentaje de completitud por campo Darwin Core
│   ├── kpi_evidencia.py               # CLI: basisOfRecord, vitalidad, sexo y fase vital
│   ├── kpi_taxonomia.py               # CLI: desambiguación lobo vs. perro y fichas
│   ├── kpi_calidad.py                 # CLI: disponibilidad de foto, hábitat e incertidumbre espacial
│   ├── kpi_publicadores.py            # CLI: ranking de datasets, organizaciones y registradores
│   ├── kpi_diversidad.py              # CLI: riqueza, Chao1, Shannon, Pielou y Simpson
│   ├── kpi_espacial.py                # CLI: EOO, AOO, celdas de 10 km y GeoJSON
│   ├── kpi_tendencias.py              # CLI: proporción normalizada, Theil-Sen y fenología
│   ├── espacial.py                    # Proyección EPSG:3035, envolvente y cuadrícula, sin base de datos
│   ├── descarga.py                    # Tope de la descarga, páginas de 300 y gadmGid
│   ├── kpis/catalogo_domesticas.py    # Especies domésticas que no entran en fauna silvestre
│   ├── kpis/diversidad.py             # Índices por comunidad, provincia, municipio o celda de 10 km
│   ├── kpis/espacial.py               # EOO, AOO y comparación de dos periodos por especie
│   └── kpis/tendencias.py             # Esfuerzo de referencia, Theil-Sen, Mann-Kendall y fenología
├── herramientas/crear_bd.py           # create_all sobre DB_URL: uv run python -m herramientas.crear_bd
├── herramientas/reparar_taxones.py    # Rellena taxon_key y species_key desde raw_json
├── herramientas/enriquecer_taxones.py # UICN global y nombres comunes de las especies aceptadas ya guardadas
├── herramientas/migrar.py             # Aplica las migraciones pendientes: uv run python -m herramientas.migrar
├── herramientas/descargar.py          # Especie o grupo: uv run python -m herramientas.descargar
├── herramientas/ingestar.py           # Ingesta: --forzar-particion, --interpretado-desde, --download-api
├── herramientas/informe.py            # Informe HTML: --especie|--grupo, ámbito, periodo y --comparar
├── herramientas/comprobar_retirados.py # Marca ocurrencias que ya no están en GBIF
├── herramientas/esfuerzo.py           # Facetas de GBIF hacia esfuerzo_referencia
├── src/galeria_imagenes.py            # Miniaturas GBIF (Thumbor), caché en datos/cache_imagenes/ y licencias
├── src/informes/                      # Plantilla Jinja2, citas DOI/CSV derivado y figuras base64
├── migraciones/001_issues_ocurrencia.py  # Añade ocurrencias.issues y la rellena desde raw_json
├── migraciones/002_species_key.py     # Columna species_key, índice y clave ajena
├── migraciones/003_iucn_vernaculos.py # Categoría UICN, nombre común y tabla nombres_vernaculos
├── migraciones/004_ingestas.py        # Tabla ingestas: total de GBIF, descargados y estado
├── migraciones/005_esfuerzo_referencia.py  # Totales de la clase por país, año y mes
├── migraciones/006_esfuerzo_gadm.py   # gadm_gid en esfuerzo_referencia (comunidad o país entero)
├── migraciones/007_esfuerzo_ambito.py # ámbito completo/península en esfuerzo
├── migraciones/008_ingesta_avanzada.py # historial de ingestas, DOI, trozos, retirado_en
├── src/servicio_ingesta.py            # Servicio único de ingesta (GUI y CLI)
├── tests/                             # pytest, SQLite en memoria, sin red
├── datos/                             # Base SQLite del pipeline, JSON bruto y CSV archivado
├── salidas_gbif_multiespecie/         # Exportaciones CSV, mapas HTML y SQLite multi-especie
├── docs/                              # GUIA_USO, inicio rápido, manual, UML, schema y diccionario
└── readme.md
```

El script de creación está en [`docs/schema_gbif.sql`](./docs/schema_gbif.sql). `src/esquema_actual.sql` es un volcado de la base ya creada, no ese script.

---

## 🧩 Patrones de diseño y flujo de datos

### Patrones aplicados
* **Repository Pattern (`BiodiversidadRepository`):** Centraliza en `src/repository.py` todas las operaciones de persistencia y consulta (`upsert_ocurrencias`, `buscar_ocurrencias`, `listar_taxones`, `listar_comunidades`, `conteo_por_comunidad`), aislando del dialecto SQL tanto a la interfaz Tkinter como a los cuadernos y módulos KPI.
* **Unit of Work / Session Context Manager (`get_session`):** Implementado en `src/database.py` con `@contextmanager`, asegurando `commit()` automático o `rollback()` limpio ante fallos y cierre garantizado de conexiones.
* **Data Mapper & Hybrid Relational-JSON Modeling (`src/models.py`):** Mapea las tablas InnoDB (`taxones`, `nombres_vernaculos`, `organizaciones`, `datasets`, `ocurrencias`; `CHAR(36)` para UUIDs, `DECIMAL(10,7)` para coordenadas e índices compuestos) junto con propiedades calculadas (`@property` como `url_primera_imagen`, `es_lobo_silvestre`, `habitat_json`) que extraen atributos directamente del diccionario `raw_json`.
* **Adapter / Facade Pattern (`consulta_gbif.py`):** Mantiene intactas las firmas y alias Darwin Core (`decimalLatitude`, `scientificName`, `basisOfRecord`) que consumen los cuadernos, delegando internamente en SQLAlchemy 2. La ingesta unificada vive en `servicio_ingesta`.
* **Descarga en segundo plano (`src/gui/`):** La descarga HTTP paginada y los *upserts* por lotes (`tamano_lote=250`) corren en un `threading.Thread` (`gui/hilos.py`). El progreso y el resto de cambios de la ventana se encolan en una lista; el hilo principal la vacía cada 150 ms (`gui/app.py`). En este Python, llamar a `after()` desde el hilo de la descarga no programa nada. Cancelar usa un `threading.Event`: si se cancela antes de guardar, no se escribe. `src/gui_tk.py` solo reexporta `lanzar_gui`, así que `app_tkinter.py` no cambia. Una pestaña nueva es un módulo y una línea en `PESTANAS`. Al abrir `app_tkinter.py`, si hay migraciones sin anotar la ventana avisa y no guarda hasta `uv run python -m herramientas.migrar`.

### Flujo operativo y exportación
El flujo de ingesta ORM descrito aquí es independiente del cribado ambiental:
no usa el catálogo JSON de cribado ni almacena sus categorías legales.

1. **Fase A (Ingesta Idempotente):** Resuelve el nombre con Taxon API v2, adapta `taxonID` a `usageKey` y pagina las ocurrencias con coordenadas y consulta una única vez cada `publishingOrgKey` y `datasetKey` en el *Registry* de GBIF. Inserta mediante `ON DUPLICATE KEY UPDATE`, permitiendo ampliar años o países sin duplicar registros.
   Una ocurrencia guarda `taxon_key` (el taxón concreto de GBIF, a veces una subespecie o un sinónimo) y `species_key` (la especie). Filtrar por especie usa cualquiera de las dos, así que *Canis familiaris* y *Canis lupus familiaris* cuentan dentro de *Canis lupus*. Las listas solo muestran rango SPECIES, o sin rango, con estado ACCEPTED, DOUBTFUL o vacío: el sinónimo no aparece. El perro es el epíteto `familiaris`, sea el específico o el infraespecífico; el lobo es `lupus` con el infraespecífico vacío o distinto. Una base creada antes de estas columnas se actualiza con `uv run python -m herramientas.migrar` y, si faltan fichas de taxón, `uv run python -m herramientas.reparar_taxones`. `uv run python -m herramientas.reparar_taxones --simular` enseña el resumen sin escribir. Al guardar una especie de rango SPECIES y estado ACCEPTED, o sin estado, se pide la categoría global de la UICN y los nombres comunes (`spa`, y si existen `cat`, `glg`, `eus` y `por`). Un sinónimo o una subespecie no genera llamadas: donde se muestra la categoría, hereda la de su especie por `species_key`. Esa categoría es la global, no la del Catálogo Español de Especies Amenazadas. El conejo (*Oryctolagus cuniculus*) sale EN a escala global y es abundante en la península: la etiqueta no dice cuántos hay aquí. Para las especies ya guardadas: `uv run python -m herramientas.enriquecer_taxones` (salta las enriquecidas hace menos de 30 días; `--forzar` las vuelve a pedir). Una base anterior a esas columnas se actualiza con `uv run python -m herramientas.migrar`. La segunda ejecución no cambia nada. `--recalcular-nombres` vuelve a elegir el nombre español con los vernáculos ya guardados, sin llamar a GBIF. El máximo de la descarga sale de `DESCARGA_MAX` (20.000 si no está en `.env`) y es de toda la consulta, no de cada país. Cada página pide 300 registros. Si GBIF anuncia más de 100.000, la búsqueda no admite seguir (`offset` + `limit`). Una especie con más de 100.000 registros en un año se descarga acotando por comunidad (`gadmGid`) hasta la Fase 8, que es cuando llega la descarga completa. Antes de bajar se enseña el total de GBIF y cuántos se van a traer. Traer datos acepta también una clase, un orden o una familia (`Mammalia`, `Corvidae`): Taxon API v2 busca la clase en GBIF Backbone y devuelve su `taxonID`; `occurrence/search` trae todas sus especies. La comunidad se acota con `gadmGid` (nivel 1, por ejemplo `ESP.12_1` Galicia). Cada descarga deja una fila en `ingestas`. `uv run python -m herramientas.descargar --especie Mammalia --paises ES --desde 2024 --hasta 2024 --gadm ESP.12_1`. Si más adelante se quiere el catálogo nacional, se añadirá una tabla de categorías por ámbito.
2. **Fase B (Consulta, Indicadores y Exportación):**
   * **Interfaz Tkinter (`app_tkinter.py`):** Filtra por especie, códigos ISO de país, rango de fechas o de años y comunidad GADM. La tabla de Consultar arranca ordenada por año, del más reciente al más antiguo; pulsar una columna cambia ese orden. Los nombres de especie de las listas salen sin la cita del autor (`canonical_name`: *Canis lupus*, no *Canis lupus Linnaeus, 1758*) y, si hay nombre común, como *Canis lupus — lobo*, con una etiqueta de color (CR rojo, EN naranja, VU amarillo, NT verde claro, LC verde). La categoría es la global de la UICN, no la del Catálogo Español de Especies Amenazadas. El conejo (*Oryctolagus cuniculus*) es EN a escala global y abundante en la península. Consultar e Indicadores tienen, desmarcada, *Solo amenazadas (CR, EN, VU)*. En el tema Taxonomía hay registros y especies por categoría. El mapa incluye la categoría en el popup. En Traer datos, Buscar país localiza el código de dos letras por el nombre en español o en inglés y lo añade a Países. Cargar especies disponibles lista hasta cinco especies de cada clase para esos países y ese periodo, y pulsar una fila rellena la especie. El tema Diversidad da, por comunidad, la riqueza observada S, Chao1, Shannon H', Pielou J y Simpson. Son índices sobre registros, no sobre individuos. Chao1 cuenta días-localidad (fecha y coordenadas a 3 decimales). Si el filtro deja una sola especie, no calcula índices. Si alguna especie tiene la última ingesta cortada (`descargados` menor que el total de GBIF), los marca como no fiables. Si el filtro no sale de una descarga de clase, orden o familia, recuerda: «Riqueza sobre las especies descargadas, no sobre todas las del territorio», y la columna de la curva muestra «—». Una unidad entra en la tabla si tiene al menos 50 registros y 3 especies (`DIVERSIDAD_MIN_REGISTROS` y `DIVERSIDAD_MIN_ESPECIES` en `.env`); por debajo se ve «datos insuficientes» y su S. Los registros sin comunidad, provincia o municipio van en una línea aparte, igual que los que caen fuera de los países del filtro porque el gid GADM de nivel 0 no es uno de esos países: es el efecto de borde de la coordenada. Chao1 se escribe con su intervalo del 95 % (varianza de Chao 1987, con la corrección cuando f2 es 0, y transformación logarítmica; el límite inferior no baja de S) y el gráfico de S frente a Chao1 lo dibuja como bigote. En Diversidad la casilla Excluir especies domésticas sale marcada. Deja fuera a *Homo sapiens*, *Felis catus*, *Bos taurus*, *Ovis aries*, *Capra hircus*, *Equus caballus*, *Equus asinus* y *Sus domesticus*, y al perro por el epíteto `familiaris`. El jabalí (*Sus scrofa*) se queda. La comparación es por `species_key` y por el nombre canónico, para pillar subespecies y sinónimos. En los demás temas la casilla existe y sale desmarcada. La casilla Separar lobo y perro parte *Canis lupus* por el epíteto. Indicadores muestra la tabla y un gráfico del mismo recuento: si el tema tiene varios, se elige uno. Se pueden marcar varias especies de una familia y acotar comunidad y provincia; la comparación sale como primera fila y como gráfico Por especie. Contraer datos oculta la tabla y la división entre las dos se puede arrastrar. Desde Consultar se exporta a **CSV** y a un **mapa HTML**, y se abre la ficha de GBIF o la fotografía de `raw_json`. La ficha traduce los `issues` de GBIF y dice si son graves, avisos o informativos. El tema **Problemas de calidad** cuenta registros y porcentaje por código, por gravedad y por dataset. Consultar e Indicadores tienen, desmarcadas, *Excluir problemas graves* y *Excluir duplicados probables*: un duplicado es el mismo taxón, el mismo día y coordenadas a 3 decimales en datasets distintos, y se conserva el de menor incertidumbre o, a igualdad, el que tenga foto. En el mapa, las coordenadas atípicas (lejos de la mediana de su especie, o fuera del país declarado cuando GADM viene vacío y GBIF marca `COUNTRY_COORDINATE_MISMATCH`) van en naranja, en la capa *Coordenadas atípicas*. El tema Espacial mide, por especie aceptada, la extensión de presencia (EOO, área de la envolvente convexa) y el área de ocupación (AOO, celdas de 2×2 km ocupadas por 4). Las áreas van en ETRS89-LAEA Europa (EPSG:3035): `pyproj` proyecta y `shapely` construye la envolvente y los polígonos de celda. Canarias entra en ese ámbito; si algún punto cae fuera, todo el conjunto usa una LAEA centrada en el centroide. La cuadrícula de 10 km es la de referencia de la Agencia Europea de Medio Ambiente (`10kmE…N…`). Por defecto se excluyen las domésticas, los problemas graves, los duplicados, las coordenadas atípicas y los registros cuya `coordinate_uncertainty_m` supera el umbral de la medida. El AOO usa `ESPACIAL_MAX_INCERTIDUMBRE_M` (2.000 m). El EOO, las celdas de 10 km, el mapa de celdas y el GeoJSON usan `ESPACIAL_MAX_INCERTIDUMBRE_10KM_M` (5.000 m). La tabla indica el umbral de cada una. Si `informationWithheld` viene relleno, el registro cuenta como coordenada generalizada por ser especie sensible; el resto de los que superan el umbral es incertidumbre alta sin más. En el lince, iNaturalist escribe ahí que sube la incertidumbre a unos 28 km para proteger el taxón. Cada casilla informa de cuántos registros quita. La referencia usa los umbrales del criterio B de la UICN (EOO por debajo de 100, 5.000 y 20.000 km²; AOO por debajo de 10, 500 y 2.000 km²) y la nota fija «Aproximación con datos de presencia, no una evaluación oficial». Si el filtro mezcla península e islas, avisa de que el EOO incluye mar. Los periodos A y B comparan EOO, AOO y celdas, con la variación en porcentaje. Si la especie tiene una descarga cortada en alguno, el área se marca como no fiable. Diversidad también se calcula por esa cuadrícula, con umbrales propios: `DIVERSIDAD_MIN_REGISTROS_CELDA` (20) y `DIVERSIDAD_MIN_ESPECIES_CELDA` (3). El mapa de Consultar conserva los puntos agrupados, con el nombre común y la categoría en el popup, y añade capas que se encienden y apagan: mapa de calor, polígono del EOO, celdas de 10 km coloreadas por registros y, si hay varias especies, otra por riqueza. La leyenda de color va en el propio mapa. Solo los puntos agrupados se recortan a 2.500; el calor, el EOO y las celdas usan todas las coordenadas. En Indicadores, Exportar cuadrícula escribe un GeoJSON en EPSG:4326 (código, registros y especies por celda) para abrirlo en QGIS. La consola hace lo mismo con `--geojson`. El tema Tendencias y fenología muestra la serie anual de registros brutos, la proporción especie / grupo de referencia (la misma clase) y las celdas de 10 km. Se normaliza porque el número de registros crece con los observadores, no solo con la especie. El denominador preferente es `esfuerzo_referencia` (facetas de GBIF vía `herramientas.esfuerzo --clase Mammalia --paises ES,PT`; `--clase` es obligatorio). Solo si hay una ingesta de esa clase que cubre país, comunidad y años se usa lo descargado; si no, avisa «Sin esfuerzo de referencia: ejecuta herramientas.esfuerzo». El gráfico del informe, en ese caso, dibuja los registros por año y lo dice en el título; la proporción entra en el informe que se genere después del comando. *SALIR*, a la derecha de *Actualizar conteos*, cierra la ventana. El HTML del informe explica bajo cada sección qué es cada variable. Theil-Sen y Mann-Kendall (con corrección por empates) van con `numpy`; hacen falta al menos 6 años cerrados. El año en curso queda fuera; los dos últimos cerrados pueden estar incompletos por el retraso de GBIF; los años con descarga truncada se marcan no fiables. Por defecto se excluyen domésticas, graves, duplicados y atípicos. La fenología pide al menos 30 registros: mes de máxima actividad, dirección media y concentración circular r, desglose por `life_stage` y total DEAD por mes.
   * **Consola CLI (`src/kpi_*.py`):** Ejecuta los mismos indicadores de `src/kpis/` en terminal, sin dibujar el gráfico. `src/kpi_espacial.py` imprime EOO, AOO, celdas y las exclusiones, y con `--geojson` guarda la cuadrícula. `src/kpi_tendencias.py` imprime series bruta y normalizada, pendiente, p y fenología circular. El esfuerzo se pide con `uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES,PT --desde 2015 --hasta 2025` (opcional `--comunidad`); la caché evita repetir un año-país-clase de menos de 30 días, salvo los dos últimos años cerrados. Theil-Sen y Mann-Kendall van con `numpy`, sin `scipy`. Una base anterior se actualiza con `uv run python -m herramientas.migrar`.
   * **Galería e informe:** La pestaña Galería muestra miniaturas `StillImage` con los mismos filtros que Consultar (domésticas, graves, duplicados, retirados, amenazadas). Usa el servicio de imágenes de GBIF (`/v1/image/cache/…`) y guarda en `datos/cache_imagenes/` (ignorada en git). En Indicadores, *Generar informe* escribe un HTML único (resumen, calidad, mapa Folium en `srcdoc`, espacial, tendencias, diversidad si el filtro es de grupo, publicadores, fotos y cita). Solo se incrustan hasta 6 fotos con licencia CC0, CC BY o CC BY-NC; el resto se enlaza. Si la ingesta tiene DOI: `GBIF.org (fecha) GBIF Occurrence Download https://doi.org/…`. Si no (búsqueda), adjunta un CSV `datasetKey,n` para registrar el conjunto derivado en https://www.gbif.org/derived-dataset. Consola: `uv run python -m herramientas.informe --especie "Lynx pardinus" --paises ES,PT --desde 2015 --hasta 2025 --comparar 2015-2019,2020-2025`. WeasyPrint es opcional; en Windows suele faltar GTK y se imprime a PDF desde el navegador.

---

## 🚀 Instalación y ejecución rápida

El proyecto está preparado para **Python 3.14** utilizando un entorno virtual aislado (`.venv`) en la raíz del proyecto y el kernel registrado **Python (biodiversidad)** para Jupyter.

### 1. Configuración de variables de entorno (`.env`)
Copia [`.env.example`](./.env.example) a `.env` y rellénalo en local. Hasta esta rama `.env` no estaba en `.gitignore` (el readme decía que sí). Ahora el ignore excluye `.env`, `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/` y `datos/cache_imagenes/`.

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=tu_contrasena_mysql
DB_NAME=gbif_biodiversidad
```

`DB_URL`, si existe, sustituye a esas cinco variables. El motor no se crea al importar `database.py`: se crea en el primer `get_session()`.

```env
DB_URL=mysql+mysqlconnector://root:tu_contrasena_mysql@localhost:3306/gbif_biodiversidad?charset=utf8mb4
DB_URL=sqlite:///datos/gbif_biodiversidad.sqlite
```

`uv run python -m herramientas.crear_bd` crea las tablas del ORM en esa base. Las columnas coinciden con `docs/schema_gbif_sqlite.sql` (el SQL añade comprobaciones de longitud y escribe TEXT/REAL). No hace falta copiar un SQLite antiguo. La suite suele usar SQLite temporal y HTTP simulado; una prueba de `test_web_streamlit.py` consulta la base configurada localmente y se omite si no encuentra exactamente 472 ocurrencias de lince. `.env` aporta configuración de conexión, no datos de prueba. Ejecuta `uv run pytest -q`. En GitHub las lanza `.github/workflows/pruebas.yml` con `uv sync --all-groups`.

### 2. Instalación con `uv` (recomendado)

```bash
git clone https://github.com/gracobjo/biodiversidad.git
cd biodiversidad

uv venv --python 3.14 .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1
# Linux / macOS
# source .venv/bin/activate

uv sync
.venv\Scripts\python.exe -m ipykernel install --user --name=biodiversidad --display-name="Python (biodiversidad)"
```

*La configuración de uv usa el almacén de certificados del sistema para instalar paquetes. Para las llamadas de la aplicación a GBIF, `src/gbif_cliente.py` activa `truststore`.*

### 3. Instalación alternativa con `venv` y `pip`

```bash
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1
# Linux / macOS
# source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -e .
python -m ipykernel install --user --name=biodiversidad --display-name="Python (biodiversidad)"
```

### 4. Arranque de aplicaciones
```bash
# Escritorio (ingesta, consulta, indicadores, galería, informe)
uv run python app_tkinter.py

# Cuadro web de solo lectura
uv run streamlit run app_web.py
```

> **Modo offline sin red:** Puedes explorar los datos sin peticiones HTTP cargando `datos/registros_gbif_brutos.json` desde la Sección 2b de `notebooks/exploracion_01_canis_lupus_espana_mortalidad.ipynb`, o consultando directamente las bases locales ya pobladas.

---

## 📊 Auditoría de la muestra inicial (*Canis lupus* en España, `n = 600`)

Las siguientes métricas proceden de `notebooks/exploracion_01_canis_lupus_espana_mortalidad.ipynb` y `datos/registros_gbif_brutos.json` (corresponden exclusivamente a esa muestra exploratoria inicial y no al total de especies almacenadas en MySQL):

| Dimensión analizada | Hallazgo en la muestra (`n = 600`) |
| :--- | :--- |
| **Composición taxonómica** | **293** lobos silvestres frente a **307** (51,2 %) perros (regla del proyecto: `familiaris` en el epíteto específico o en el infraespecífico). |
| **Cobertura territorial GADM** | `stateProvince` faltaba en el 21 % de los registros, mientras que `gadm.level1.name` y `level2.name` cubrían el **98,8 %**. |
| **Distribución del lobo** | Concentrada en el noroeste peninsular: **Galicia** (161), **Castilla y León** (68) y **Principado de Asturias** (40). |
| **Evidencias y metodologías** | Predominan indicios indirectos en ciencia ciudadana (`scat`: 104 excrementos, `track`: 13 huellas) y fototrampeo sistemático (`Fototrampeo General`: 64, `Multiespecie en un punto`: 23). |
| **Incertidumbre espacial** | En observaciones sensibles de iNaturalist, las coordenadas se generalizan automáticamente (`coordinateUncertaintyInMeters ≈ 27,6 km`, documentado en `informationWithheld`). |
| **Mortalidad documentada** | **7** registros con `vitality == 'dead'`, incluyendo un ejemplar de lobo silvestre hallado junto a una carretera en León con signos compatibles con sarna sarcóptica. |

---

## 🌐 Evolución hacia un entorno web

El acceso a datos y la lógica analítica viven en `src/` (`database.py`, `models.py`, `repository.py`, `src/kpis/`, `src/informes/`). La **Fase 10** añade un cuadro de mando Streamlit de **solo lectura** que reutiliza ese núcleo sin duplicarlo.

### Cuadro de mando Streamlit (Fase 10)

```bash
uv sync
uv run streamlit run app_web.py
```

* **Entrada:** `app_web.py` y páginas en `pages/` (Inicio, Resumen, Consultar, Mapa, Indicadores, Galería, Informe, Ingestas). En Consultar, las URL de GBIF y de las imágenes disponibles son enlaces; los CSV conservan las URL completas.
* **Filtros:** los mismos criterios que Indicadores (especie/familia, países, comunidad, provincia, fechas, graves, duplicados, amenazadas, domésticas, retirados). Se guardan en `st.query_params` para compartir un enlace a una vista.
* **Núcleo:** `BiodiversidadRepository` (con `offset` en `buscar_ocurrencias`), `kpis/vista.py` y `kpis/grafico.py`, `exportacion_gbif.construir_mapa_folium` + `streamlit-folium`, `galeria_imagenes` e `informes.generar`.
* **Rendimiento:** `st.cache_resource` / `st.cache_data`. El frío de Resumen (~12 s) venía del catálogo territorial: N× `listar_provincias` (una por comunidad). `catalogo_web` (fichas, comunidades, conteos) se cachea aparte; las provincias de una comunidad van en `provincias_web` solo al elegirla (el DISTINCT de todas las provincias ~5 s ya no corre al arrancar). `metricas_resumen` (conteo + muestra ≤ 5.000) sigue ligada al filtro.
* **URL compartible:** `especie` (nombre científico), `grupo` (clase o familia), `familia`, `pais`, `comunidad`, `provincia`, `desde`/`hasta` y las casillas (`graves`, `duplicados`, `amenazadas`, `domesticas`, `retirados`) van en `st.query_params`.
* **Ingesta:** no. Traer datos sigue en `app_tkinter.py` y en `herramientas.descargar` / `herramientas.ingestar`. El historial aparece en la página **Ingestas** (solo lectura).
* **Migraciones:** al arrancar, si faltan scripts en `migraciones_aplicadas`, la app muestra `uv run python -m herramientas.migrar` y se detiene (`st.stop()`).

#### Local (MySQL o SQLite)

Copia `.env.example` a `.env` y apunta `DB_URL` (o `DB_HOST`…`DB_NAME`) a la misma base que usa la GUI. Opcionalmente, `.streamlit/secrets.toml` (plantilla en `.streamlit/secrets.toml.example`; el `secrets.toml` real está en `.gitignore`) puede definir `DB_URL` y tiene prioridad sobre el `.env`. No hay credenciales en el código.

#### Exportar un SQLite de publicación

Para Community Cloud (u otro hosting sin MySQL), genera un recorte con taxones, vernáculos, datasets, organizaciones, ingestas y esfuerzo de referencia:

```bash
uv run python -m herramientas.exportar_sqlite \
  --especie "Lynx pardinus" --paises ES,PT --desde 2015 --hasta 2025 \
  --grupo Mammalia --paises ES --comunidad Galicia --desde 2024 --hasta 2024 \
  --salida datos/publicacion.sqlite
```

Al terminar imprime registros, taxones y tamaño del archivo. Todas las migraciones quedan anotadas en el SQLite exportado.

#### Publicar en Streamlit Community Cloud

1. Sube el repo a GitHub (sin `.env` ni `.streamlit/secrets.toml`).
2. Genera `datos/publicacion.sqlite` con `herramientas.exportar_sqlite` y revisa que los datos se puedan compartir. El archivo está ignorado por Git; si decides subirlo y pesa unos 50 MB o menos, añádelo explícitamente con `git add -f datos/publicacion.sqlite`.
3. En [share.streamlit.io](https://share.streamlit.io): New app → elige el repo, rama y `app_web.py`.
4. En **Settings → Secrets** define:

```toml
DB_URL = "sqlite:///datos/publicacion.sqlite"
```

El panel no modifica los datos, pero esta URL no impone permisos de solo
lectura en SQLite. Si son necesarios, configúralos en el sistema de archivos;
no uses `?mode=ro` como garantía.

5. Deploy. La app es de solo lectura; no lanza ingestas.

##### Si el SQLite supera ~50 MB

No lo subas al repositorio Git normal. Alternativas:

* **Git LFS:** guarda el archivo con LFS y asegúrate de que Community Cloud (o el runner) recupere los punteros LFS al clonar.
* **Descarga al arrancar desde una release de GitHub:** publica el `.sqlite` como asset de una [GitHub Release](https://docs.github.com/en/repositories/releasing-projects-on-github) y, en el arranque (p. ej. al inicio de `app_web.py` o un script previo al deploy), descárgalo a `datos/publicacion.sqlite` si no existe. En Secrets deja `DB_URL` apuntando a esa ruta local. Así el binario grande no vive en el historial de Git.

No subas `.env` con contraseñas de MySQL.

### Camino posible: API REST + frontend

La API FastAPI de `src/cribado/` está limitada al cribado ambiental; no hay
`src/api.py` general para el pipeline ni Celery. Para ampliar el pipeline:

* **API:** una dependencia de sesión envolvería `get_session()`; la paginación ya admite `offset`.
* **Tareas largas:** la descarga de GBIF pasaría de `gui/hilos.py` a un worker del servidor.
* **Frontend:** podría consumir JSON; el mapa Folium y el cuadro Streamlit ya cubren exploración en el navegador.

| Capa | Ahora | Web |
| :--- | :--- | :--- |
| **Base de datos** | MySQL 8 o SQLite | El mismo esquema; en Cloud, SQLite en solo lectura |
| **ORM / KPI / informes** | `repository`, `kpis/`, `informes/` | Reutilizados por Streamlit |
| **Ingesta** | GUI + CLI | Fuera del cuadro de mando |
| **Visualización** | Tkinter + Folium HTML | Streamlit + `streamlit-folium` + matplotlib |
| **Credenciales** | `.env` fuera de git | Secretos del Cloud / `.env` local; nunca en el código |

---

## Cribado ambiental preliminar

El cribado local consulta Catastro y GBIF para una parcela o archivo vectorial,
cruza las citas con un catálogo JSON y ofrece mapa, Excel, PDF y lista de
nombres. El conversor
[`herramientas/construir_catalogo.py`](./herramientas/construir_catalogo.py)
genera catálogos a partir de las tablas LESRPE/CEEA y CEEEI; en
[`datos/catalogos/`](./datos/catalogos/README.md) están las instantáneas,
avisos, fuentes y el procedimiento de actualización y comparación. Deben
seleccionarse expresamente y revisarse: no son catálogos oficiales.

El cruce territorial es aproximado y distingue coincidencias aplicadas,
descartadas y pendientes. Las instantáneas no incluyen Directivas Hábitats o
Aves, CITES ni catálogos autonómicos. Se omiten subespecies por defecto,
las categorías sin confirmar no se incorporan y los ámbitos no normalizables
quedan pendientes sin filtrarse. Una ausencia de coincidencias no demuestra
ausencia de protección. Todo resultado es preliminar y requiere revisión
experta y contraste de la normativa.

## ⚠️ Lectura responsable de los datos y documentación adicional

* **Registros $\neq$ Individuos:** Un conteo de ocurrencias en GBIF mide esfuerzo de muestreo y reporte, nunca densidad ni tamaño poblacional.
* **Año 2026 en curso:** Los datos de 2026 corresponden a un año natural incompleto y no deben compararse directamente con series anuales cerradas.
* **Documentación:**
  * Guía de uso v0.2.0 (Tkinter, Streamlit, consola): [`docs/GUIA_USO.md`](./docs/GUIA_USO.md)
  * Cribado ambiental (catálogo, parcelas, mapa y exportaciones): [`docs/CRIBADO_MVP.md`](./docs/CRIBADO_MVP.md)
  * Guía detallada del cribado y su integración con GBIF: [`docs/GUIA_CRIBADO_GBIF.md`](./docs/GUIA_CRIBADO_GBIF.md)
  * Inicio rápido: [`docs/INICIO_RAPIDO.md`](./docs/INICIO_RAPIDO.md)
  * Guía de cuadernos: [`docs/CUADERNOS.md`](./docs/CUADERNOS.md)
  * Diccionario de datos Darwin Core y JSON: [`docs/diccionario_datos_gbif.md`](./docs/diccionario_datos_gbif.md)
  * Documentación del pipeline: [`docs/documentacion_del_pipeline.md`](./docs/documentacion_del_pipeline.md)
* **Referencias externas:** [GBIF Developer Portal](https://www.gbif.org/developer/summary) · [GBIF Taxon API v2](https://techdocs.gbif.org/en/openapi/v2/taxon) · [GBIF Occurrence API v1](https://techdocs.gbif.org/en/openapi/v1/occurrence) · [GBIF Species API v1 (obsoleta)](https://techdocs.gbif.org/en/openapi/v1/species) · [Estándar Darwin Core (TDWG)](https://dwc.tdwg.org/)


## Material adicional

La presentación, el vídeo y el informe de colecciones **no** están en el repositorio (pesan demasiado). Van como archivos adjuntos de la release **v0.2.0** en GitHub; la lista exacta está en [docs/RELEASE_v0.2.0.md](./docs/RELEASE_v0.2.0.md).

La ficha del lobo del Inventario Español de Especies Terrestres (MITECO) se consulta en la página oficial:

https://www.miteco.gob.es/es/biodiversidad/temas/inventarios-nacionales/inventario-especies-terrestres/inventario-nacional-de-biodiversidad/bdn-ieet-atlas-vert-mamif-c.html

## Licencias y uso comercial

La licencia es de cada registro, no del proyecto. Al guardar, se normaliza el campo `license` de GBIF (búsqueda, DWCA o SIMPLE_CSV) a un código corto: `CC0`, `CC-BY`, `CC-BY-NC`, `OTRA` o `DESCONOCIDA`. El texto original sigue en `raw_json`.

CC BY permite reutilizar el registro, también con fin comercial, si se cita al publicador. CC BY-NC no permite uso comercial. Una licencia vacía, `UNSPECIFIED` o `UNSUPPORTED` queda como `DESCONOCIDA` y el filtro comercial también la excluye: lo que no se puede comprobar no se trata como seguro. Esto no es asesoramiento jurídico.

En Indicadores, Consultar, Galería y la barra de Streamlit, la casilla *Solo uso comercial (CC0 y CC BY)* viene desmarcada. En la web viaja como `comercial=1`. En la consola: `--uso comercial` o `--uso todo` (este último es el de siempre). La exportación para publicar acepta el mismo parámetro:

```bash
uv run python -m herramientas.exportar_sqlite --especie "Lynx pardinus" --paises ES,PT --uso comercial --salida datos/publicacion.sqlite
```

## Cómo citar los datos

Los datos de ocurrencia proceden de GBIF. Cada descarga con DOI (Download API) debe citarse con el texto que muestra la app (página Ingestas / informe), del estilo:

`GBIF.org (AAAA-MM-DD) GBIF Occurrence Download https://doi.org/10.15468/…`

Si no hay DOI, documenta el filtro (especie, países, fechas) y la fecha de consulta a la API. El software de este repositorio: *Exploración de Biodiversidad con GBIF*, v0.2.0.


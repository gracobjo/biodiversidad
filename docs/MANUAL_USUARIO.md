# Manual de usuario de la aplicación de biodiversidad GBIF

Este manual describe la aplicación completa: los cuadernos de exploración, la interfaz de escritorio (Tkinter), el cuadro de mando web (Streamlit) y el cribado ambiental. Incluye los requisitos funcionales (RF) y no funcionales (FNF), los casos de uso principales y los diagramas UML más usados.

La especificación completa de requisitos está en [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md); los 22 casos de uso detallados, en [CASOS_DE_USO.md](./CASOS_DE_USO.md); los diagramas ampliados, en [UML.md](./UML.md). Este manual los resume y los organiza para quien empieza.

## 1. Qué es la aplicación

La aplicación descarga, valida, analiza y cartografía registros de presencia de especies procedentes de la API pública de GBIF (*Global Biodiversity Information Facility*), para España, Portugal o cualquier país, en un año o intervalo de fechas.

Tiene cuatro formas de uso:

| Componente | Qué hace | Cómo se arranca |
|---|---|---|
| **Cuadernos Jupyter** (`notebooks/`) | Exploración y análisis reproducible. El cuaderno principal es `exploracion_01_canis_lupus_espana_mortalidad.ipynb` (antes `exploracion_biodiversidad_gbif_v7_mortalidad.ipynb`). | `uv run jupyter lab` |
| **Interfaz de escritorio** | Ventana Tkinter con las pestañas Traer datos de GBIF, Consultar, Indicadores y Galería. | `uv run python app_tkinter.py` |
| **Cuadro de mando web** | Streamlit de solo lectura: Inicio, Resumen, Consultar, Mapa, Indicadores, Galería, Informe e Ingestas. | `uv run streamlit run app_web.py` |
| **Cribado ambiental** | Cliente web (FastAPI + Vite) que cruza parcelas con el catálogo legal y citas GBIF. | Desde la portada de Streamlit, o manual según [GUIA_CRIBADO_GBIF.md](./GUIA_CRIBADO_GBIF.md) |

*Canis lupus* es la especie de partida y el caso donde hay que separar lobo de perro; no es el límite de la aplicación, que resuelve cualquier nombre científico.

## 2. Flujo de datos central: del JSON bruto al CSV reutilizable

El cuaderno 01 (mortalidad en España) implementa el patrón de datos de todo el proyecto:

1. **Resolución taxonómica.** Con `/v1/species/match` se resuelve «Canis lupus» a su clave vigente (`taxonKey`), exigiendo coincidencia exacta.
2. **Descarga paginada.** `/v1/occurrence/search` con filtros `country=ES`, `year=2020,2026`, coordenadas presentes y sin incidencias geoespaciales. Máximo 300 registros por petición, paginando con `offset` hasta el máximo configurado (600 por defecto).
3. **Snapshot JSON.** Los registros crudos, tal como los devuelve GBIF, se guardan en `datos/registros_gbif_brutos.json`. Este archivo es la **fuente única de verdad**: permite generar cualquier CSV temático sin volver a llamar a la API.
4. **Normalización.** Con `pandas.json_normalize` se aplanan los 130 campos Darwin Core (más de 180 columnas con los objetos anidados), se seleccionan taxonomía, territorio GADM, fechas, vitalidad y metodología, y se depuran las filas sin coordenadas válidas.
5. **CSV reutilizable.** El conjunto limpio se exporta a `salidas_gbif_multiespecie/registros_biodiversidad_gbif.csv` (UTF-8 con BOM, sin la columna `issues`), listo para Excel, BI, SQL o herramientas estadísticas.
6. **Análisis y mapa.** Gráficos por año, comunidad GADM y mes; mapa Folium con `MarkerCluster`, dos fondos (CartoDB Positron y OpenTopoMap), popups enlazados a la ficha GBIF.

```mermaid
flowchart LR
    A[API GBIF<br/>occurrence/search] -->|paginado 300/página| B[registros_crudos]
    B -->|json.dump| C[(datos/registros_gbif_brutos.json)]
    C -->|recarga sin API| B2[análisis offline]
    B --> B2
    B2 -->|json_normalize + limpieza| D[DataFrame df]
    D -->|to_csv utf-8-sig| E[(salidas_gbif_multiespecie/<br/>registros_biodiversidad_gbif.csv)]
    D --> F[Gráficos matplotlib]
    D --> G[Mapa Folium HTML]
```

**Recarga sin API** (cuaderno 01, modo offline): si cierras Jupyter y quieres seguir trabajando, carga el JSON directamente y ejecuta solo las celdas de análisis:

```python
import json
with open("datos/registros_gbif_brutos.json", encoding="utf-8") as f:
    registros_crudos = json.load(f)
```

Si cambias la especie o los filtros, vuelve a ejecutar las celdas de descarga para actualizar el JSON antes de generar nuevos CSV.

## 3. Requisitos funcionales (RF)

Resumen de los RF-01 a RF-22 y RF-C del proyecto (detalle y criterios de aceptación en la especificación).

### Consulta a GBIF

- **RF-01.** Resolución dinámica del taxón: nombres exactos en el GBIF Backbone; sin coincidencia, no se inventa la clave.
- **RF-02.** Descarga multicriterio de ocurrencias (`taxonKey`, país, fechas, coordenadas) con paginación (`limit` ≤ 300, `endOfRecords`) y máximo configurable.
- **RF-03.** Sesión HTTP persistente con reintentos ante 429/5xx; verificación TLS con el almacén del sistema (`truststore`) para redes con proxy (Netskope en la red de la Junta).
- **RF-04.** Filtros por uno o varios países (ISO 2 letras), año, intervalo de años o de fechas, y presencia de coordenadas.
- **RF-05.** Conservación de los campos Darwin Core usados y, en el pipeline de `src/`, del JSON íntegro en `raw_json`.
- **RF-06.** Si el taxón es *Canis lupus*, separación de lobo (`specificEpithet == lupus` sin `familiaris` infraespecífico) y perro.
- **RF-07.** Territorio preferente normalizado GADM (comunidad, provincia, municipio); `stateProvince` se conserva como referencia de la fuente.
- **RF-08.** Extracción de evidencia de presencia (`dynamicProperties` / `samplingProtocol`) y vitalidad (`vitality`).

### Análisis, exportación y mapas

- **RF-09.** Exportación de resultados a CSV (UTF-8 con BOM) y JSON.
- **RF-10.** Exportación a HTML de Folium con teselas sin clave y enlace a la ficha GBIF.
- **RF-11.** El cuaderno multi-especie escribe un CSV y un mapa por especie, más un CSV maestro y un mapa con capa por especie.

### Persistencia

- **RF-12/13.** `uv run python -m herramientas.crear_bd` crea el modelo ORM en SQLite o MySQL según `DB_URL`; reejecutar no borra datos.
- **RF-14.** La ingesta inserta taxón, organizaciones, datasets y ocurrencias con upsert por clave primaria.
- **RF-15.** Consultas de análisis contra SQLite o MySQL sin llamar a la API.
- **RF-16.** El lote multi-especie puede guardarse en `salidas_gbif_multiespecie/biodiversidad_gbif.db` y en MySQL.

### Interfaces

- **RF-17 a RF-21.** La ventana de escritorio: pestaña Traer datos de GBIF (resolver, paginar, elegir organización/dataset, guardar, cancelar), Consultar (filtros por especie, país, fechas, comunidad, provincia, localidad y calidad), catálogo de especies por clase con cinco representantes de Mammalia a Aves.
- **RF-22.** Indicadores (`src/kpis/`): volumen, territorio, cobertura, evidencia, lobo/perro, fotografía, diversidad, espacial, tendencias; tabla y gráfico en la ventana y en Streamlit.

### Cribado ambiental (resumen)

- **RF-C01 a RF-C13.** Referencia catastral o archivo vectorial, buffer de 1/5/10 km, consultas GBIF filtradas por licencia e incertidumbre, cruce con el catálogo legal español (EN_PELIGRO, VULNERABLE, LESRPE, INVASORA), mapa Leaflet, exportación a Excel y PDF, y arranque desde la portada de Streamlit.

## 4. Requisitos no funcionales (FNF)

| ID | Requisito | Criterio |
|---|---|---|
| FNF-1 | **Rendimiento** | 600 registros en menos de 10 s; paginación automática; sesión HTTP reutilizable; pausa configurable (0,2 s por defecto). |
| FNF-2 | **Confiabilidad** | Manejo de timeouts, 429 y 404; validación de JSON antes de procesar; reintentos. |
| FNF-3 | **Escalabilidad** | Compatible con miles de registros; parámetros de página y máximo configurables. |
| FNF-4 | **Reproducibilidad** | Snapshot JSON como fuente única de verdad; transformaciones documentadas; recarga offline sin API. |
| FNF-5 | **Interoperabilidad** | Estándar Darwin Core (TDWG); fechas ISO 8601; formatos abiertos (CSV, JSON, HTML). |
| FNF-6 | **Usabilidad** | Interfaces de cuaderno, escritorio y web coherentes; mensajes de error descriptivos. |
| FNF-7 | **Seguridad** | Sin credenciales en el código; `User-Agent` identificable; validación de entrada. |
| FNF-8 | **Mantenibilidad** | Código modular (`src/`), tipado estático, docstrings. |

## 5. Casos de uso principales

Detalle completo de los 22 en [CASOS_DE_USO.md](./CASOS_DE_USO.md). Estos son los más usados:

### CU-01 · Explorar una especie en un país

**Actor:** técnico/a de biodiversidad.
1. Abrir la ventana (escritorio) o el cuaderno 01.
2. Escribir el nombre científico (p. ej. *Canis lupus*); el sistema resuelve el `taxonKey` con el Backbone.
3. Elegir país (código ISO, buscable en español o inglés) y periodo.
4. Descargar con coordenadas; la barra de progreso pagina y `count` muestra el total disponible en GBIF.
5. Guardar en la base (organización y dataset se piden antes de escribir; se puede cancelar).

### CU-03 · Separar lobo y perro

**Actor:** ecólogo/a.
1. Con la descarga de *Canis lupus* terminada, aplicar la regla del proyecto: perro = `familiaris` en el epíteto específico o infraespecífico; lobo = `lupus` con infraespecífico vacío o distinto.
2. En la muestra de 600 registros quedan 293 lobos y 307 perros (51,2 %).
3. Analizar por separado antes de extraer conclusiones ecológicas: `taxonKey=5219173` agrupa ambos.

### CU-08 · Crear y poblar la base local

1. `uv run python -m herramientas.crear_bd` (crea tablas; no borra).
2. `uv run python -m herramientas.migrar` (aplica migraciones pendientes; la web no arranca si faltan).
3. Descargar desde la pestaña Traer datos de GBIF y guardar.

### CU-10 · Analizar sin red (reutilización del JSON)

**Actor:** analista.
1. Con `datos/registros_gbif_brutos.json` ya descargado, cargarlo con `json.load`.
2. Ejecutar solo las celdas de normalización, análisis, gráficos y mapa (sección 3 en adelante del cuaderno 01).
3. El CSV `registros_biodiversidad_gbif.csv` se regenera desde el JSON sin una sola llamada a la API.

### CU-11 · Filtrar ocurrencias ya guardadas

En Consultar (escritorio o web), recortar por especie, país, fechas, comunidad, provincia, localidad y casillas de calidad. *Buscar en la tabla* recorta el texto ya cargado sin nueva consulta.

### CU-12 · Exportar tabla y mapa

Exportar el subconjunto a CSV, JSON y HTML de Folium; el nombre del fichero identifica la especie. En la web, Consultar ofrece el CSV de la página y un CSV ampliado de hasta 5.000 registros del filtro.

### CU-15 · Medir indicadores

En Indicadores (escritorio o web) elegir tema y filtro; se muestra la tabla y el gráfico del mismo recuento. La proporción normalizada del informe exige antes `uv run python -m herramientas.esfuerzo --clase CLASE`.

### CU-19 · Explorar el mapa y las especies

En el cuadro de mando, la página Mapa dibuja hasta 2.500 puntos del filtro con calor, extensión y celdas de 10 km.

### CU-21 · Arrancar el cribado desde Streamlit

En la portada, subir un catálogo legal JSON (revisado) y pulsar *Iniciar y abrir cribado*. Solo funciona con el servidor en localhost.

## 6. Diagramas UML más usados

Los diagramas ampliados están en [UML.md](./UML.md). Aquí están los cuatro que más se consultan.

### 6.1 Casos de uso

```mermaid
flowchart TB
    U((Usuario técnico))
    A((Analista))
    subgraph Aplicación
        UC1[UC-01 Explorar especie]
        UC3[CU-03 Separar lobo/perro]
        UC8[CU-08 Poblar base local]
        UC10[CU-10 Análisis offline JSON]
        UC12[CU-12 Exportar tabla y mapa]
        UC15[CU-15 Indicadores]
        UC21[CU-21 Cribado ambiental]
    end
    GBIF[[API GBIF]]
    U --> UC1 & UC8 & UC12 & UC15 & UC21
    A --> UC3 & UC10
    UC1 --> GBIF
    UC21 --> GBIF
    UC1 -. include .-> UC8
```

### 6.2 Clases (módulos principales)

```mermaid
classDiagram
    class GbifCliente {
        +resolver_taxon(nombre) taxonKey
        +contar(parametros) int
        +descargar_paginado(parametros, max) list
    }
    class ServicioIngesta {
        +insertar_taxon()
        +insertar_organizacion()
        +insertar_dataset()
        +insertar_ocurrencias(raw_json)
    }
    class Repository {
        +resumen(filtro)
        +ocurrencias(filtro, offset, limit)
        +territorio(filtro)
    }
    class Kpis {
        +volumen, territorio, diversidad
        +tendencias, espacial
    }
    class WebApp {
        +pages/ Inicio..Ingestas
    }
    class GuiTk {
        +Traer datos, Consultar
        +Indicadores, Galería
    }
    GbifCliente --> ServicioIngesta : descarga
    ServicioIngesta --> BD[(SQLite/MySQL)]
    Repository --> BD
    Kpis --> Repository
    WebApp --> Repository
    WebApp --> Kpis
    GuiTk --> ServicioIngesta
    GuiTk --> Kpis
```

### 6.3 Secuencia: descarga y reutilización del JSON

```mermaid
sequenceDiagram
    actor Usuario
    participant N as Cuaderno 01
    participant S as species/match
    participant O as occurrence/search
    participant J as registros_gbif_brutos.json
    participant C as registros_biodiversidad_gbif.csv
    Usuario->>N: Canis lupus, ES, 2020-2026
    N->>S: GET /v1/species/match (strict)
    S-->>N: usageKey 5219173 (EXACT)
    loop hasta 600 registros (páginas de 200-300)
        N->>O: GET search?taxonKey&country&year&offset&limit
        O-->>N: results[], count, endOfRecords
    end
    N->>J: json.dump (crudo, sin filtrar)
    Note over J: Fuente única de verdad
    Usuario->>N: recarga offline
    N->>J: json.load
    N->>N: json_normalize + limpieza
    N->>C: to_csv (utf-8-sig)
    N-->>Usuario: gráficos + mapa Folium
```

### 6.4 Entidad-relación (base local, resumen)

```mermaid
erDiagram
    TAXON ||--o{ OCURRENCIA : "clasifica"
    ORGANIZACION ||--o{ DATASET : "publica"
    DATASET ||--o{ OCURRENCIA : "contiene"
    OCURRENCIA {
        int key PK
        int taxon_key FK
        string dataset_key FK
        date event_date
        float decimal_latitude
        float decimal_longitude
        string comunidad_gadm
        string provincia_gadm
        string vitality
        text raw_json
    }
    INGESTA ||--o{ OCURRENCIA : "descargó"
```

## 7. Arranque

### Instalación (Windows, con `uv`)

```powershell
uv venv --python 3.14 .venv
.venv\Scripts\Activate.ps1
uv sync --system-certs          # en la red de la Junta, obligatorio
.venv\Scripts\python.exe -m ipykernel install --user --name=biodiversidad --display-name="Python (biodiversidad)"
```

### Cuadro de mando web

```powershell
uv run streamlit run app_web.py
```

⚠ **No uses** `python streamlit run .\app_web.py`: eso le pide a Python un *archivo* llamado `streamlit`. El comando correcto es `streamlit run .\app_web.py` o, equivalente, `python -m streamlit run .\app_web.py`. El arranque frena con un error explícito si hay migraciones pendientes; en ese caso ejecuta el `uv run python -m herramientas.migrar` que la propia página muestra.

### Escritorio

```powershell
uv run python app_tkinter.py
```

### Cuadernos

`uv run jupyter lab` y seleccionar el kernel *Python (biodiversidad)*. Por cuaderno, ver [CUADERNOS.md](./CUADERNOS.md).

## 8. Problemas frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `can't open file 'streamlit'` | `python streamlit run ...` | `streamlit run app_web.py` o `python -m streamlit run app_web.py` |
| «GBIF no ha encontrado un taxón» | nombre mal escrito o no binomial | revisar el nombre; la coincidencia debe ser EXACT |
| Timeout / 429 en descarga | rate limit o red | la sesión reintenta; aumentar `pausa_segundos` |
| `CERTIFICATE_VERIFY_FAILED` | proxy corporativo | `uv sync --system-certs` y `truststore` (ya activo en el código) |
| «Registros descargados: 0» | filtros muy restrictivos | relajar fechas o país; comprobar `count` |
| La web no continúa | migraciones pendientes | `uv run python -m herramientas.migrar` |
| El gráfico de proporción sale 0–1 | falta la tabla de esfuerzo | `uv run python -m herramientas.esfuerzo --clase CLASE` |

## 9. Referencias

- API GBIF: [gbif.org/developer/summary](https://www.gbif.org/developer/summary), specs OpenAPI en [techdocs.gbif.org/en/openapi](https://techdocs.gbif.org/en/openapi/).
- Guía del API en lenguaje natural: [GUIA_API_GBIF.md](./GUIA_API_GBIF.md).
- Diccionario de campos: [diccionario_datos_gbif.md](./diccionario_datos_gbif.md).
- Guía de uso operativo: [GUIA_USO.md](./GUIA_USO.md) y [INICIO_RAPIDO.md](./INICIO_RAPIDO.md).

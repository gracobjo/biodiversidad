# Manual de Usuario: Exploración de Biodiversidad con API GBIF

> **v0.2.0 — por dónde empezar.** Si solo quieres volver a manejar la aplicación (Tkinter, Streamlit, consola, publicación y avisos), abre **[GUIA_USO.md](./GUIA_USO.md)**. El arranque corto está en [INICIO_RAPIDO.md](./INICIO_RAPIDO.md).
>
> Este manual mezcla material de la 0.1 (cuadernos y requisitos RF) con notas densas de la GUI actual. Si algo discrepa de la guía de uso o del [CHANGELOG.md](../CHANGELOG.md), mandan esos dos.

La especificación, los casos de uso y los diagramas están en documentos propios:

- [CUADERNOS.md](./CUADERNOS.md): qué hace cada cuaderno y cómo ejecutarlo.
- [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md): requisitos funcionales y no funcionales (base 0.1 ampliada).
- [CASOS_DE_USO.md](./CASOS_DE_USO.md): flujos CU-01 a CU-22.
- [UML.md](./UML.md): casos de uso, componentes, secuencia, actividad y entidad-relación.
- [CRIBADO_MVP.md](./CRIBADO_MVP.md): catálogo legal, cribado de parcelas, mapa y exportaciones.
- [GUIA_CRIBADO_GBIF.md](./GUIA_CRIBADO_GBIF.md): uso detallado del cribado y su integración con GBIF.

La aplicación consulta cualquier especie, en cualquier país y en un año o un intervalo de fechas. Guarda en SQLite o en MySQL, y la ventana `app_tkinter.py` abre, por este orden, Traer datos de GBIF, Consultar, Indicadores y Galería. *Canis lupus* es la especie de partida y el caso en el que hay que separar lobo y perro; no es el límite de la aplicación.

Las secciones 1 a 4 de este manual describen los cuadernos 01 (mortalidad en España) y 04 (archivo del catálogo ES+PT), con su muestra de 600 registros. Los requisitos históricos son RF-01 a RF-22 y los casos CU-01 a CU-15; el cribado posterior se documenta en los enlaces anteriores.

## 1. Requisitos Funcionales (RF)

### RF1: Resolución Taxonómica Dinámica
- **Descripción:** El sistema busca nombres científicos exactos en el GBIF Backbone mediante Taxon API v2 (`/v2/taxon/search/{datasetKey}`).
- **Criterios de aceptación:**
  - Aceptar nombres científicos en formato `Género especie`.
  - Solicitar búsqueda exacta (`searchType=EXACT`, `searchContent=SCIENTIFIC`) en GBIF Backbone.
  - No elegir silenciosamente entre coincidencias ambiguas ni convertir coincidencias aproximadas.
  - Devolver el `taxonID` como clave numérica compatible con Occurrence API v1.

### RF2: Consulta Multicriterio de Ocurrencias
- **Descripción:** Implementar búsqueda de registros de biodiversidad filtrando simultáneamente por especie, país, período temporal y propiedades espaciales.
- **Criterios de aceptación:**
  - Permitir filtros combinados: `taxonKey`, `country`, `year`, `hasCoordinate`, `hasGeospatialIssue`.
  - Realizar diagnóstico progresivo: mostrar el impacto de cada filtro en el número de registros.
  - Respetar el límite de 300 registros por petición HTTP.
  - Manejar paginación automática mediante `offset` y `limit`.
  - Permitir limitar el número máximo de registros descargados (ej: 600).

### RF3: Gestión de Sesión HTTP Persistente
- **Descripción:** Mantener una conexión reutilizable a lo largo de múltiples consultas para optimizar la velocidad y respetar las políticas de rate limiting de GBIF.
- **Criterios de aceptación:**
  - Crear una sesión única con headers HTTP apropiados (User-Agent).
  - Incluir pausa entre peticiones (configurables, por defecto 0.2 segundos).
  - Implementar timeouts para evitar bloqueos indefinidos.

### RF4: Normalización Territorial GADM
- **Descripción:** Reemplazar el campo heterogéneo `stateProvince` (con 21% de valores ausentes) por jerarquía administrativa normalizada de GADM.
- **Criterios de aceptación:**
  - Extraer `gadm.level1.name` (comunidad autónoma) con cobertura > 98%.
  - Extraer `gadm.level2.name` (provincia) cuando esté disponible.
  - Extraer `gadm.level3.name` (municipio) cuando esté disponible.
  - Validar consistencia territorial antes de exportar.

### RF5: Separación de Taxones Ambiguos
- **Descripción:** Distinguir entre *Canis lupus lupus* (lobo salvaje) y *Canis lupus familiaris* (perro doméstico), que comparten el mismo `taxonKey` en GBIF.
- **Criterios de aceptación:**
  - Filtrar por campo `specificEpithet` para separar `lupus` de `familiaris`.
  - Documentar el porcentaje de registros de cada subespecie.
  - Permitir análisis por separado.

### RF6: Extracción de Evidencias Científicas
- **Descripción:** Unificar metodologías y tipos de evidencia de observación directa, fototrampeo, ciencia ciudadana e iNaturalist en un campo analítico único.
- **Criterios de aceptación:**
  - Combinar `samplingProtocol` con `dynamicProperties.evidenceOfPresence`.
  - Mapear evidencias indirectas: `scat` (excrementos), `track` (huellas), `bone` (hueso), `organism` (organismo).
  - Crear variable `metodo_o_evidencia` sin valores nulos.

### RF7: Auditoría de Mortalidad
- **Descripción:** Identificar y analizar registros de individuos muertos para estudios de mortalidad.
- **Criterios de aceptación:**
  - Filtrar registros con `vitality == "dead"`.
  - Incluir contexto en `occurrenceRemarks`.
  - Documentar causas estimadas (ej: sarna sarcóptica, atropello).

### RF8: Exportación a CSV
- **Descripción:** Generar dataset tabulado listo para análisis BI, SQL y herramientas estadísticas.
- **Criterios de aceptación:**
  - Exportar como UTF-8 con delimitador `,`.
  - Incluir todas las variables normalizadas.
  - Mantener trazabilidad (anotación de transformaciones).

### RF9: Cartografía Interactiva
- **Descripción:** Generar mapa HTML con Folium visualizando la distribución espacial de registros.
- **Criterios de aceptación:**
  - Separar puntos por subespecie (lobo vs. perro) con colores distintos.
  - Incluir clustering de marcadores para evitar saturación visual.
  - Permitir interacción: zoom, pan, tooltips con metadatos.

---

## 2. Requisitos No Funcionales (FNF)

### FNF1: Rendimiento
- **Criterios:**
  - Descarga de 600 registros < 10 segundos.
  - Paginación automática sin intervención del usuario.
  - Sesión HTTP persistente reutilizable.

### FNF2: Confiabilidad
- **Criterios:**
  - Manejo de errores HTTP (timeouts, 429 rate limit, 404 no encontrado).
  - Validación de respuestas JSON antes de procesar.
  - Logs de diagnóstico en cada paso.

### FNF3: Escalabilidad
- **Criterios:**
  - Compatible con descarga de miles de registros.
  - Gestión eficiente de memoria (uso de paginación).
  - Parámetros configurables para ajustar tamaño de páginas.

### FNF4: Reproducibilidad
- **Criterios:**
  - Semilla de aleatoriedad fija (si aplica).
  - Snapshot JSON guardado como fuente única de verdad.
  - Transformaciones documentadas.

### FNF5: Interoperabilidad
- **Criterios:**
  - Cumplir con estándar Darwin Core (TDWG).
  - Usar estándar ISO 8601 para fechas.
  - Exportar a formatos abiertos (CSV, JSON).

### FNF6: Usabilidad
- **Criterios:**
  - Interfaz de Jupyter Notebook intuitiva.
  - Mensajes de error descriptivos.
  - Documentación integrada con ejemplos.

### FNF7: Seguridad
- **Criterios:**
  - No almacenar credenciales en el código.
  - User-Agent identificable para respetar políticas GBIF.
  - Validación de entrada (ej: taxon name, year range).

### FNF8: Mantenibilidad
- **Criterios:**
  - Código modular con funciones reutilizables.
  - Tipado estático con `typing` de Python 3.14+.
  - Docstrings detallados.

---

## 3. Casos de Uso Principales

### CU1: Exploración General de una Especie (Usuario Científico)

**Actor:** Ecólogo interesado en la distribución de *Canis lupus* en España.

**Flujo:**
1. Abrir el notebook.
2. Cambiar el nombre científico en la función `obtener_taxon_key()`.
3. Ajustar filtros (`country`, `year`, `hasCoordinate`) según necesidad.
4. Ejecutar todas las celdas en orden.
5. Revisar diagnóstico progresivo para entender qué filtro reduce más los resultados.
6. Descargar CSV exportado y abrirlo en Excel / Power BI.
7. Generar mapa interactivo HTML.

**Resultado esperado:** 
- JSON con 600 registros brutos descargados.
- CSV normalizado con 60+ campos analíticos.
- Mapa Folium con 315 puntos de lobo vs 285 de perro.

---

### CU2: Análisis de Mortalidad por Especie

**Actor:** Veterinario o biólogo estudiando causas de muerte.

**Flujo:**
1. Usar el notebook con filtro de mortalidad.
2. Buscar registros con `vitality == 'dead'`.
3. Extraer comentarios de `occurrenceRemarks`.
4. Cruzar con `dynamicProperties` para tipo de evidencia (ej: "bone found").
5. Generar tabla de mortalidad con causa, fecha, provincia.
6. Exportar a CSV para análisis estadístico.

**Resultado esperado:**
- Tabla de 7-10 casos de mortalidad documentados.
- Causas identificadas (ej: sarna, atropello).
- Distribución geográfica de puntos de muerte.

---

### CU3: Comparativa Lobo vs. Perro

**Actor:** Especialista en canis buscando distinguir registros.

**Flujo:**
1. Generar dos CSV: uno con `specificEpithet == 'lupus'`, otro con `familiaris`.
2. Comparar distribución geográfica (lobo concentrado en noroeste, perro distribuido).
3. Comparar metodologías (lobo: fototrampeo + indicios; perro: observación visual).
4. Crear mapas separados para cada subespecie.

**Resultado esperado:**
- 315 registros de lobo en Galicia, Castilla y León, Asturias.
- 285 registros de perro en ciudades y periferias.
- Tablas comparativas de evidencias.

---

### CU4: Validación de Calidad de Datos

**Actor:** Data steward responsable de auditar GBIF.

**Flujo:**
1. Revisar campos `issues` (incidencias señaladas por GBIF).
2. Validar cobertura de `coordinateUncertaintyInMeters`.
3. Verificar que no haya valores ausentes en variables críticas.
4. Documentar porcentaje de registros con `informationWithheld` (ofuscación de iNaturalist).
5. Generar reporte de calidad.

**Resultado esperado:**
- Reporte mostrando 98.8% de cobertura en datos GADM.
- 27.6 km de incertidumbre media en registros sensibles.
- Lista de incidencias detectadas por GBIF.

---

### CU5: Integración en Pipeline ETL Corporativo

**Actor:** Ingeniero de datos construyendo data warehouse de biodiversidad.

**Flujo:**
1. Usar funciones auxiliares (`obtener_taxon_key()`, `descargar_avistamientos_paginados()`) en scripts Python reutilizables.
2. Integrar en orquestador (Airflow, dbt, etc.).
3. Cargar CSV a base de datos (PostgreSQL, BigQuery).
4. Crear vistas analíticas por provincia, año, especie.
5. Generar reportes automáticos.

**Resultado esperado:**
- Pipeline reproducible que actualiza datos cada mes.
- Base de datos sincronizada con GBIF.
- Reportes automáticos de nuevos registros.

---

## 4. Diagramas UML Principales

### 4.1 Diagrama de Clases (Conceptual)

```
┌─────────────────────────────────────────┐
│          APIConsumer (Abstracto)         │
│─────────────────────────────────────────│
│ - session: requests.Session              │
│ - base_url: str                          │
│ - timeout: int                           │
├─────────────────────────────────────────┤
│ + query(): dict                          │
│ + paginate(): list                       │
└────────────────┬────────────────────────┘
                 │
        ┌────────┴────────┐
        │                 │
        ▼                 ▼
┌──────────────────┐  ┌──────────────────────┐
│  SpeciesAPI      │  │  OccurrenceAPI       │
│──────────────────│  │──────────────────────│
│+ match_taxon()   │  │+ search_occurrences()│
│  → usageKey      │  │  → results[]         │
└──────────────────┘  └──────────────────────┘

┌─────────────────────────────────────────┐
│       Record (OccurrenceRecord)          │
│─────────────────────────────────────────│
│ - key: int (occurrenceID)                │
│ - taxonKey: int                          │
│ - scientificName: str                    │
│ - specificEpithet: str (lupus|familiaris)│
│ - eventDate: datetime                    │
│ - decimalLatitude: float                 │
│ - decimalLongitude: float                │
│ - gadm: GADM (nested)                    │
│ - vitality: str (alive|dead)             │
│ - samplingProtocol: str                  │
│ - issues: list[str]                      │
│ - dynamicProperties: dict                │
├─────────────────────────────────────────┤
│ + is_valid(): bool                       │
│ + extract_evidence(): str                │
│ + normalize_territory(): GADM            │
└─────────────────────────────────────────┘

┌──────────────────────────────────────────┐
│          GADM (Territory)                 │
│──────────────────────────────────────────│
│ - level1: {name: str, id: str}           │
│ - level2: {name: str, id: str}           │
│ - level3: {name: str, id: str}           │
└──────────────────────────────────────────┘
```

---

### 4.2 Diagrama de Secuencia: Flujo de Descarga

```
Usuario
  │
  ├─→ obtener_taxon_key("Canis lupus")
  │     │
  │     └─→ Taxon API v2 (GBIF Backbone)
  │           │ HTTP GET /v2/taxon/search/{datasetKey}
  │           │ ← {taxonID: "5219173", taxonRank: "SPECIES"}
  │           └─→ Usar taxonID como taxonKey en Occurrence API
  │
  ├─→ contar_registros_gbif(params)
  │     │
  │     ├─ OccurrenceAPI.search(limit=1, offset=0)
  │     │ HTTP GET /v1/occurrence/search
  │     │ ← {count: 2390, results: [...]}
  │
  ├─→ descargar_avistamientos_paginados(params)
  │     │
  │     ├─ Offset=0: OccurrenceAPI.search(limit=200)
  │     │   ← {results: 200 records, endOfRecords: false}
  │     │
  │     ├─ Offset=200: OccurrenceAPI.search(limit=200)
  │     │   ← {results: 200 records, endOfRecords: false}
  │     │
  │     ├─ Offset=400: OccurrenceAPI.search(limit=200)
  │     │   ← {results: 200 records, endOfRecords: true}
  │     │
  │     └─→ return [600 registros], count=2390
  │
  ├─→ pd.json_normalize(registros_crudos)
  │     → DataFrame (600 filas × 180+ columnas)
  │
  ├─→ Filtrar specificEpithet == 'lupus'
  │     → 315 registros de lobo
  │
  ├─→ Exportar a CSV
  │     → registros_biodiversidad_gbif.csv
  │
  └─→ Generar mapa Folium
        → mapa_avistamientos_gbif.html
```

---

### 4.3 Diagrama de Entidad-Relación (Conceptual)

```
┌──────────────────────────────────┐
│         Occurrence               │
│  (Registro de Presencia)         │
├──────────────────────────────────┤
│ PK: occurrenceID (int)           │
│ FK: taxonKey (int)               ├──────┐
│ FK: datasetKey (uuid)            │      │
│ eventDate (datetime)             │      │
│ decimalLatitude (float)          │      │
│ decimalLongitude (float)         │      │
│ vitality (enum)                  │      │
│ samplingProtocol (str)           │      │
│ coordinateUncertaintyInMeters    │      │
│ informationWithheld (bool)       │      │
└──────────────────────────────────┘      │
         │                                 │
         │ 1:N                             │
         ▼                                 │
┌──────────────────────────────────┐      │
│    Taxon                         │      │
│ (Especie)                        │      │
├──────────────────────────────────┤      │
│ PK: usageKey (int)              │◄─────┘
│ scientificName (str)             │
│ specificEpithet (str)            │
│ kingdom (str)                    │
│ phylum (str)                     │
│ class (str)                      │
│ order (str)                      │
│ family (str)                     │
│ genus (str)                      │
└──────────────────────────────────┘

┌──────────────────────────────────┐
│    Dataset (Proveedor)           │
├──────────────────────────────────┤
│ PK: datasetKey (uuid)            │
│ datasetName (str)                │
│ organization (str)               │
│ contactEmail (str)               │
│ rights (str)                     │
└──────────────────────────────────┘

┌──────────────────────────────────┐
│    Territory (GADM)              │
├──────────────────────────────────┤
│ gid_1 (str)                      │
│ name_1 (str) ← Comunidad Aut.    │
│ gid_2 (str)                      │
│ name_2 (str) ← Provincia         │
│ gid_3 (str)                      │
│ name_3 (str) ← Municipio         │
└──────────────────────────────────┘
```

---

### 4.4 Diagrama de Flujo de Transformación de Datos

```
START
  ↓
┌─────────────────────────────────────┐
│ 1. Descargar JSON (API GBIF)        │
│    - 600 registros                  │
│    - 130 campos (Darwin Core)       │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│ 2. Guardar JSON Bruto               │
│    registros_gbif_brutos.json       │
│    (muestra del cuaderno 01)        │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│ 3. Normalizar JSON con pandas       │
│    - Aplanar campos anidados        │
│    - Crear DataFrame (600×180+)     │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│ 4. Separar Taxones                  │
│    - 315 registros: lupus           │
│    - 285 registros: familiaris      │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│ 5. Normalizar Territorio            │
│    - Reemplazar stateProvince       │
│    - Usar gadm.level1/2/3.name      │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│ 6. Extraer Evidencias               │
│    - samplingProtocol               │
│    - dynamicProperties.evidence     │
│    - Crear metodo_o_evidencia       │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│ 7. Validar Calidad                  │
│    - Revisar issues                 │
│    - Validar coordenadas            │
│    - Detectar ofuscación            │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│ 8. Exportar CSV                     │
│    registros_biodiversidad_gbif.csv │
│    - UTF-8, delimitador ','         │
│    - 600 filas × 60+ columnas       │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│ 9. Generar Mapa Interactivo         │
│    mapa_avistamientos_gbif.html     │
│    - Folium + Leaflet JS            │
│    - Clustering + PopUps            │
└──────────────┬──────────────────────┘
               ↓
        END (Resultados listos)
        ✓ JSON
        ✓ CSV
        ✓ HTML Map
```

---

## 5. Guía de Inicio Rápido

### Instalación (Windows con `uv`):
```bash
cd C:\Users\chuwi\Documents\biodiversidad

# Crear entorno virtual Python 3.14
uv venv --python 3.14 .venv

# Instala exactamente lo declarado en pyproject.toml (matplotlib, seaborn e ipykernel incluidos).
# Si no sabes si el entorno ya tiene todas las librerías, vuelve a lanzarlo.
uv sync

# Activar (PowerShell), opcional si se usa uv run
.venv\Scripts\Activate.ps1

# Registrar kernel para Jupyter
.venv\Scripts\python.exe -m ipykernel install --user --name=biodiversidad --display-name="Python (biodiversidad)"
```

El entorno virtual es la carpeta `.venv`. El kernel **Python (biodiversidad)** es el nombre con el que Jupyter muestra el intérprete `.venv\Scripts\python.exe`. Para descargar paquetes, la configuración de `uv` usa el almacén de certificados del sistema; la CA del proxy debe estar instalada.

### Ejecución:
1. Abrir `notebooks/exploracion_01_canis_lupus_espana_mortalidad.ipynb`.
2. Seleccionar el kernel **Python (biodiversidad)**.
3. Ejecutar todas las celdas en orden.
4. Revisar salidas en `datos/` y `salidas_gbif_multiespecie/`.

Interfaz de escritorio y web, desde la raíz del proyecto:

```powershell
uv run python app_tkinter.py
uv run streamlit run app_web.py
```

(`interfaz_gbif.py` se retiró en la v0.2.0; la ventana única es `app_tkinter.py`.)

**Cuadro de mando web (Streamlit).** Solo lectura: Resumen, Consultar (tabla con `offset`, enlaces a GBIF e imágenes y CSV), Mapa (`streamlit-folium` con las capas de Folium), Indicadores, Galería, Informe e Ingestas. Los filtros de la barra lateral coinciden con Indicadores y se guardan en la URL. No lanza ingestas. En local usa el mismo `.env` que la GUI. Para publicarlo (p. ej. Streamlit Community Cloud) apunta `DB_URL` a un SQLite ya poblado (`sqlite:///datos/publicacion.sqlite`); esta URL no impone permisos de solo lectura y no se deben subir credenciales de MySQL. Pasos en [GUIA_USO.md](./GUIA_USO.md#6-publicar-la-web-en-streamlit-community-cloud).

`app_tkinter.py` es la ventana completa (SQLite o MySQL según `DB_URL`). El código está en `src/gui/` (una clase por pestaña); `src/gui_tk.py` solo la arranca. En Consultar el país es un código ISO (`FR`), varios (`ES, PT`), `ES + PT` o Todos; el tiempo es un año, un intervalo de años o de fechas (`2018-03-01`); Hasta vacío llega hasta hoy. El territorio se acota por **comunidad**, **provincia** (GADM) y **localidad** (texto `locality` de GBIF, coincidencia parcial). La pestaña muestra la ficha del registro, el mapa y el CSV de lo que está en pantalla. La ficha traduce los problemas que GBIF trae en `issues` y dice si son graves, avisos o informativos. Las pestañas van en este orden: Traer datos de GBIF, Consultar, Indicadores y Galería.

**Galería.** Misma batería de filtros que Consultar (incluida domésticas, graves, duplicados, retirados y solo amenazadas). Las fotos salen de `raw_json["media"]` con `type == StillImage`. Se cargan 48 por página en un hilo de fondo; la miniatura pide primero el caché de imágenes de GBIF (`api.gbif.org/v1/image/cache/{ancho}x/occurrence/{id}/media/{md5}`) y, si falla, baja el original y lo redimensiona con Pillow. El disco usa `datos/cache_imagenes/` (nombre = hash de la URL). Al pulsar una foto aparecen autor y licencia junto a la imagen, nombre común y científico, UICN, fecha, lugar, y botones a la ficha de GBIF y al original.

**Informe exportable.** En Indicadores, *Generar informe* (o `uv run python -m herramientas.informe`) escribe un HTML en `salidas_gbif_multiespecie/` con los filtros actuales: resumen (con la nota de que la UICN no es el Catálogo Español), calidad, mapa Folium incrustado, espacial (EOO/AOO/celdas y comparación de periodos), tendencias y fenología, diversidad solo si el filtro es de grupo (clase/familia), quién publica, fotos y cita. Gráficos de `kpis/grafico.py` como PNG en base64. Solo se incrustan hasta 6 fotos con licencia CC0, CC BY o CC BY-NC (sin ND ni «todos los derechos reservados»); el resto queda enlazado. Si la ingesta tiene DOI de la Download API, la cita es `GBIF.org (fecha) GBIF Occurrence Download https://doi.org/…`. Si los datos salieron de la API de búsqueda, el informe explica el registro de un conjunto derivado en https://www.gbif.org/derived-dataset y adjunta el CSV `datasetKey,n` que pide GBIF. El CSS incluye `@media print` para imprimir a PDF desde el navegador; WeasyPrint es opcional y en Windows suele necesitar GTK.
 Indicadores calcula, al entrar, el volumen de toda la base. A la izquierda se elige territorio, cobertura de campos, evidencia y estado, taxonomía, calidad del registro, problemas de calidad o quién publica. Problemas de calidad separa los códigos, la gravedad y los datasets que acumulan más avisos. Consultar e Indicadores tienen dos casillas, desmarcadas al abrir: *Excluir problemas graves* (coordenada cero o inválida, país que no cuadra, latitud o longitud cambiadas de signo, fecha inválida) y *Excluir duplicados probables* (mismo taxón, mismo día y coordenadas a unos 100 m, publicados en datasets distintos; se queda el de menor incertidumbre o, si empatan, el que tenga foto). En el mapa, los puntos atípicos se pintan en naranja y se pueden apagar en la capa *Coordenadas atípicas*: son los que se alejan de la mediana de su especie, y también los que quedan fuera del país declarado cuando GADM viene vacío. La tabla queda arriba y el gráfico debajo. Si el tema tiene varios gráficos, los botones de la zona del gráfico eligen uno: en Volumen, por país, por año, por mes o país y año. Contraer datos oculta la tabla para que el gráfico use ese espacio; Mostrar datos la devuelve. La división entre tabla y gráfico se arrastra, y si el gráfico no cabe aparece una barra para recorrerlo. País en Todos y fechas vacías miden toda la base; el mismo valor en Desde y Hasta deja solo ese año o ese día. Familia acota las casillas de especie, que muestran el nombre canónico, sin la cita del autor. Marca varias para compararlas en la misma comunidad y provincia. Quitar selección las desmarca y entran todas las de la familia. Con dos o más, la tabla y el gráfico empiezan por esa comparación. La línea de abajo recuerda que un conteo de registros mide publicación, no abundancia. Traer datos de GBIF usa `src/servicio_ingesta.py`: Taxon API v2 (`/v2/taxon/search/{datasetKey}`) busca nombres exactos en GBIF Backbone y, si el total pasa de 100.000, parte por años y por franjas de latitud (`decimalLatitude=min,max`, inclusivo en ambos extremos; el corte superior usa el siguiente float para no duplicar el borde). Cada trozo se comprueba con `limit=0` y la suma de franjas debe coincidir con el total del año. Si hay credenciales GBIF, por encima de 100.000 se propone primero la Download API. En Opciones avanzadas (o `--forzar-particion año|latitud`) se puede forzar la partición aunque el total sea menor. Antes enseña una estimación (registros, peticiones y MB según el tamaño medio de `raw_json`) y pide confirmación si supera `DESCARGA_MAX`. El historial de ingestas permite Repetir, Repetir solo lo nuevo (`lastInterpreted=fecha,*` en ISO 8601) y reanudar una cancelada desde el primer trozo pendiente. En consola, `--interpretado-desde 2026-09-01` fija esa fecha sin esperar a la última ingesta. La Download API (`GBIF_USER`, `GBIF_PASSWORD`, `GBIF_EMAIL`; el usuario es el de la cuenta GBIF) pide un DWCA (por defecto; trae media y GADM) o SIMPLE_CSV (más ligero, sin multimedia ni GADM completo) y guarda el DOI para citar. `herramientas.comprobar_retirados --ingesta ID` marca en `retirado_en` las claves que ya no están en GBIF; Consultar e Indicadores las excluyen por defecto. Buscar país localiza el código de dos letras por el nombre en español o en inglés, o por el propio código; pulsar la fila lo añade a Países. Cargar especies disponibles lista hasta cinco especies de cada clase con coordenadas para esos países y esas fechas; pulsar una fila rellena Especie. Hay barra de progreso y se puede cancelar antes de escribir. La conexión sale de `.env` a través de `src/database.py`. Cada registro guarda la especie (`species_key`) además del taxón concreto. Al elegir *Canis lupus*, entran también el sinónimo *Canis familiaris* y la subespecie *Canis lupus familiaris*; la lista de especies no muestra esos nombres. La casilla del lobo deja fuera el perro, tanto si el epíteto `familiaris` va en el nombre específico como si va en el infraespecífico. Si la base es anterior a esas columnas, desde la raíz: `uv run python -m herramientas.migrar` y, si faltan fichas de taxón, `uv run python -m herramientas.reparar_taxones`. `uv run python -m herramientas.reparar_taxones --simular` dice cuántos NULL hay y cuántos taxones crearía, sin escribir. La categoría que se muestra es la global de la UICN, no la del Catálogo Español de Especies Amenazadas. El conejo (*Oryctolagus cuniculus*) es EN a escala global y, aun así, abundante en la península: la etiqueta no cuenta individuos. Solo se pide la categoría y los nombres de los taxones SPECIES con estado ACCEPTED, o sin estado. Un sinónimo o una subespecie no llama a GBIF y, donde sale la categoría, hereda la de su especie por `species_key`. Las listas escriben el nombre común en español (*Canis lupus — lobo*) y una etiqueta de color. Consultar e Indicadores tienen, desmarcada, *Solo amenazadas (CR, EN, VU)*. El tema Taxonomía cuenta registros y especies por categoría, y el popup del mapa incluye la categoría. Al guardar una especie se pide la categoría y los nombres; para las ya guardadas, `uv run python -m herramientas.enriquecer_taxones` (salta las de menos de 30 días; `--forzar` las repite). Una base anterior a esas columnas se actualiza con `uv run python -m herramientas.migrar`. Se puede ejecutar dos veces: la segunda no cambia nada. Al abrir la ventana, si queda alguna sin anotar, avisa y no guarda hasta ese comando. En Traer datos, Máximo de registros sale de `DESCARGA_MAX` (20.000 por defecto) y vale para toda la consulta. Si GBIF anuncia más de 100.000, la ingesta parte automáticamente por años y, si hace falta, por franjas de latitud; también se puede acotar por comunidad (`gadmGid`). También se puede traer una clase, un orden o una familia, y acotar la comunidad con el código GADM de nivel 1 (`ESP.12_1` es Galicia). El tema Diversidad muestra S, Chao1 con su intervalo del 95 % (varianza de Chao 1987 y transformación logarítmica; el límite inferior no baja de S), H', J y Simpson por comunidad, con la curva de acumulación. El gráfico de S frente a Chao1 lleva ese intervalo como bigote. Una unidad necesita al menos 50 registros y 3 especies (`DIVERSIDAD_MIN_REGISTROS` y `DIVERSIDAD_MIN_ESPECIES` en `.env`); por debajo dice «datos insuficientes» y enseña S. Los registros sin comunidad, provincia o municipio, y los que caen fuera de los países del filtro por el gid GADM de nivel 0, van en una línea aparte y no entran en la tabla. La casilla Excluir especies domésticas sale marcada en Diversidad y desmarcada en los demás temas: quita persona, gato, vaca, oveja, cabra, caballo, asno y cerdo, y el perro por el epíteto `familiaris`. El jabalí se queda. Cuando la nota dice que la riqueza es la de las especies descargadas y no la de todo el territorio, la columna de la curva muestra «—». Avisa si solo hay una especie, si alguna descarga quedó cortada, o si sale esa nota. Si más adelante se quiere el catálogo nacional, se añadirá una tabla de categorías por ámbito. La ventana actual es `app_tkinter.py`; `interfaz_gbif.py` se retiró. El detalle está en [CUADERNOS.md](./CUADERNOS.md) y en [documentacion_del_pipeline.md](./documentacion_del_pipeline.md).

Los mismos indicadores se pueden imprimir por consola, con el entorno activado y la base ya cargada. Desde la raíz del proyecto:

```powershell
.venv\Scripts\Activate.ps1
python src\kpi_volumen.py
python src\kpi_territorio.py
python src\kpi_cobertura.py
python src\kpi_evidencia.py
python src\kpi_taxonomia.py
python src\kpi_calidad.py
python src\kpi_publicadores.py
python src\kpi_diversidad.py --unidad provincia --pais ES --desde 2024 --hasta 2024
python src\kpi_espacial.py --pais ES,PT --periodo-a 2015:2019 --periodo-b 2020:2025 --especie 2435261 --geojson salidas_gbif_multiespecie\cuadricula.geojson
python src\kpi_tendencias.py --pais ES --clase Mammalia --desde 2015 --hasta 2024 --especie 2435261
uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES,PT --desde 2015 --hasta 2025
```

El tema Tendencias y fenología normaliza los registros de una especie por el esfuerzo de muestreo del grupo de referencia (la misma clase taxonómica, por ejemplo Mammalia). Sin ese denominador, la serie bruta crece con los usuarios de iNaturalist: más observadores, más registros, aunque la población no cambie. Por eso se pide el total de la clase en el mismo ámbito y se trabaja con la proporción especie / esfuerzo. El denominador preferente está en `esfuerzo_referencia` (clase, país, `gadm_gid`, `ambito`, año, mes, total): se rellena con las facetas de GBIF (`facet=month` por año, con `classKey`, `country`, `hasCoordinate=true` y, si aplica, `gadmGid`) mediante `uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES,PT --desde 2015 --hasta 2025 --solo-peninsula`. Solo cuentan registros con mes: el `count` total de GBIF (o la faceta `datasetKey`) es mayor porque incluye fichas sin mes. Las peticiones llevan `facetLimit=100` (el valor por defecto de GBIF es 10; hacen falta al menos 12 meses). En la especie, los registros sin mes entran en la serie bruta y quedan fuera de la proporción normalizada y de la fenología. Con `--solo-peninsula` (casilla activa por defecto en Tendencias) se resta el país menos las facetas GADM de Canarias, Baleares, Ceuta y Melilla, Azores y Madeira: menos llamadas que pedir cada región peninsular. El `ambito` (`completo` / `peninsula`) evita mezclar denominadores. Con `--comunidad ESP.12_1` se acota a una comunidad. Con `--excluir-dataset UUID[,UUID…]` se restan esas facetas del denominador y, en el KPI, también de la especie (simétrico). Un año-país-clase consultado hace menos de 30 días no se vuelve a pedir, salvo los dos últimos años cerrados, que GBIF sigue completando. Solo si hay una ingesta de esa clase que cubre país, comunidad y años del filtro se usa lo ya descargado; si no, la proporción no se calcula y aparece «Sin esfuerzo de referencia: ejecuta herramientas.esfuerzo». El gráfico del informe no se queda en blanco: dibuja los registros por año, con el título «Registros por año (sin esfuerzo de referencia: no es la proporción)». La proporción solo entra en un informe generado después de ese comando. El HTML explica, bajo cada sección, qué es cada variable. `--clase` es obligatorio; sin él el script no arranca. La tendencia es Theil-Sen más Mann-Kendall (con corrección por empates en la varianza de S), con `numpy` y sin `scipy`. Hacen falta al menos 6 años cerrados con datos; si no, «serie corta» sin pendiente ni p. El año en curso queda fuera del cálculo. Los dos últimos años cerrados pueden estar incompletos por el retraso de publicación en GBIF. Los años en que la especie está en `especies_truncadas` se marcan no fiables. Por defecto se excluyen domésticas, problemas graves, duplicados y atípicos (mismas casillas que en Espacial, sin la de incertidumbre). La fenología reparte por mes; con menos de 30 registros dice «datos insuficientes». Con datos suficientes enseña el mes de máxima actividad, la concentración r (0 a 1) y la prueba de Rayleigh (p ≈ exp(-n·r²)). Si r queda por debajo de `FENOLOGIA_MIN_R` (0,25 por defecto), no muestra la dirección media y escribe «Sin estacionalidad marcada (r = …)»: las barras mensuales bastan (p. ej. dos picos opuestos). Con r alto y Rayleigh significativo (p < 0,05) sí muestra la dirección media. También desglosa `life_stage` si hay y el total DEAD por mes.

El tema Espacial, en Indicadores y en `src/kpi_espacial.py`, calcula por especie la extensión de presencia y el área de ocupación. El EOO es el área de la envolvente convexa. El AOO cuenta las celdas de 2×2 km con algún registro y multiplica por 4. Las dos áreas se miden en la proyección de áreas iguales ETRS89-LAEA Europa (EPSG:3035), que cubre la península, Baleares y Canarias. Si hay un punto fuera de ese ámbito, por ejemplo en Azores, todo el conjunto se proyecta en una Lambert de áreas iguales centrada en el centroide, para no mezclar dos sistemas. La cuadrícula de 10 km usa el código de la Agencia Europea de Medio Ambiente, `10kmE{índice}N{índice}`.

Entran las especies aceptadas (`species_key`, o `taxon_key` si no viene). Al abrir el tema salen marcadas cinco casillas, y cada una dice cuántos registros quita, sin contar dos veces el mismo: especies domésticas (en el lobo, el perro por el epíteto `familiaris`), problemas graves, duplicados probables, coordenadas atípicas e incertidumbre de la coordenada. El AOO usa `ESPACIAL_MAX_INCERTIDUMBRE_M` (2.000 m). El EOO, las celdas de 10 km, el mapa de celdas, el GeoJSON y la cuadrícula de Diversidad usan `ESPACIAL_MAX_INCERTIDUMBRE_10KM_M` (5.000 m): la envolvente es mucho mayor que esa incertidumbre. La tabla escribe el umbral de cada medida. Una incertidumbre vacía se queda. Entre los que salen por incertidumbre, los que traen `informationWithheld` (en el lince, «to protect threatened taxon») se cuentan aparte: «N con coordenadas generalizadas por ser especie sensible». El resto es incertidumbre alta sin más. Las coordenadas generalizadas de iNaturalist andan por los 28 km y salen de las dos medidas. La envolvente es muy sensible a un punto suelto: por eso las coordenadas atípicas salen fuera salvo que se desmarque la casilla.

Al lado de cada especie aparece la referencia del criterio B de la UICN: por debajo de 100, 5.000 y 20.000 km² de EOO, o de 10, 500 y 2.000 km² de AOO, la fila se acerca a CR, EN o VU. La nota fija es «Aproximación con datos de presencia, no una evaluación oficial»: no es una ficha de la UICN. Si el filtro junta la península con Canarias, Baleares, Azores o Madeira, avisa de que el EOO incluye mar. Periodo A y Periodo B, con un año en cada caja, comparan EOO, AOO y celdas de 10 km y escriben la variación en porcentaje. Si la especie tiene una descarga cortada en alguno de los dos, la fila dice que el área no es fiable. El gráfico pone el EOO y el AOO de los dos periodos en dos paneles.

En Diversidad, la unidad cuadrícula agrupa por esas celdas de 10 km. Una celda necesita al menos 20 registros y 3 especies (`DIVERSIDAD_MIN_REGISTROS_CELDA` y `DIVERSIDAD_MIN_ESPECIES_CELDA`); por debajo dice «datos insuficientes».

El mapa de Consultar sigue abriendo los puntos agrupados, con el nombre común y la categoría UICN en el popup, y la capa naranja de coordenadas atípicas. En el control de capas se encienden y apagan también el mapa de calor, el polígono del EOO, las celdas de 10 km coloreadas por número de registros y, cuando hay más de una especie, la riqueza por celda. El popup de la celda enseña el código, los registros, las especies y las tres más frecuentes. La leyenda de color queda fija en el mapa. Los puntos agrupados se cortan en 2.500; el calor, el EOO y las celdas usan todas las coordenadas de la tabla.

Exportar cuadrícula, en Indicadores, y `--geojson` en la consola guardan esas celdas en GeoJSON, en coordenadas geográficas (EPSG:4326), con el código, los registros y las especies. En QGIS se abre con Capa → Añadir capa → Añadir capa vectorial, encima de un mapa base.

Sin cambios, cada script mide toda la base. País, año o intervalo se acotan con `FiltroKpi` dentro del script. El flujo está en [documentacion_del_pipeline.md](./documentacion_del_pipeline.md).

*Cargar especies disponibles*, en Traer datos de GBIF, lista cinco especies de cada clase (mamíferos, escamosos, anfibios, insectos, plantas y aves), con su familia. Pulsar una fila rellena Especie. El mismo catálogo, sin descargar ocurrencias, está en [`gbif_especies_por_clase_es_pt.ipynb`](../notebooks/gbif_especies_por_clase_es_pt.ipynb).

La base tiene que estar iniciada antes de usar Poblar o la pestaña Consultas.

- SQLite no tiene servidor. Iniciarla es pulsar Crear (o `python src\gbif_biodiversidad_sqlite.py`). El archivo que usa el proyecto es `datos/gbif_biodiversidad.sqlite`. El `gbif_biodiversidad.sqlite` de la raíz es otra copia y no recibe la carga.
- MySQL 8 tiene que estar en marcha, con la base `gbif_biodiversidad` creada, antes de Crear, Poblar o Consultas.

Copia `.env.example` a `.env`. Ese ejemplo no lleva contraseña. La ventana lee `DB_URL`. Si está vacío, usa `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` y `DB_NAME`. Dos formas válidas:

```env
DB_URL=mysql+mysqlconnector://root:clave@localhost:3306/gbif_biodiversidad?charset=utf8mb4
DB_URL=sqlite:///datos/gbif_biodiversidad.sqlite
```

`uv run python -m herramientas.crear_bd` crea las tablas en esa base; `uv run python -m herramientas.migrar` aplica las 9 migraciones. El esquema de columnas es el de `docs/schema_gbif_sqlite.sql`; no hay que copiar un archivo antiguo. La pila SQLite paralela de la 0.1 (`interfaz_gbif.py` y módulos asociados) se retiró en la v0.2.0. `uv run pytest -q` comprueba el repositorio y los indicadores sobre SQLite en memoria (169 pruebas), sin llamar a GBIF, sin MySQL y sin `.env`. El mismo comando corre en GitHub en cada push.

### Comparación de los cuadernos y mapas

| Característica | 01: mortalidad en España | 04: archivo del catálogo ES+PT |
|---|---|---|
| Cuaderno | [`exploracion_01_canis_lupus_espana_mortalidad.ipynb`](../notebooks/exploracion_01_canis_lupus_espana_mortalidad.ipynb) | [`exploracion_04_archivo_catalogo_es_pt.ipynb`](../notebooks/exploracion_04_archivo_catalogo_es_pt.ipynb) |
| Ámbito por defecto | España (`country=ES`) | España y Portugal (`country=ES` y `country=PT`) |
| Consulta principal | *Canis lupus*, 2020–2026, con coordenadas y sin incidencias geoespaciales señaladas por GBIF | Mismos filtros de especie, periodo y calidad espacial, pero para ambos países. La especie y el periodo se configuran en el cuaderno |
| Límite | Hasta 600 registros para ES | Hasta 600 registros **en total** para ES+PT, no 600 por país |
| CSV | `registros_biodiversidad_gbif.csv`: campos enriquecidos, entre ellos `acceptedScientificName`, `specificEpithet`, `vitality` y territorios GADM | `registros_<especie>_es_pt.csv`: 13 columnas seleccionadas, entre ellas `scientificName`, `countryCode` y `stateProvince` |
| Mapa | `mapa_avistamientos_gbif.html`: verde para `specificEpithet == "lupus"` y marrón para los demás valores; la ficha muestra el nombre aceptado cuando está disponible | `mapa_<especie>_es_pt.html`: verde para ES y rojo para PT; la ficha muestra el nombre oficial del taxón consultado, **no necesariamente el nombre propio del registro** |

La coincidencia de filtros para España no implica que ambas **muestras** españolas sean iguales: al pedir ES+PT, los registros portugueses ocupan parte del límite de 600 y cambia el conjunto de resultados paginados. El límite es global y no garantiza una cuota para cada país. El orden, los datos publicados en GBIF y los totales pueden cambiar entre ejecuciones.

**Ejemplo observado el 22–23 de noviembre de 2026**, con *Canis lupus* (`taxonKey=5219173`):

- GBIF indicaba 2.390 registros para ES y 296 para PT con los filtros principales; 2.686 para ES+PT. Estos son totales disponibles, no tamaños de las descargas.
- El mapa del cuaderno 01 contenía 600 registros de ES. El del cuaderno 04 contenía 534 de ES y 66 de PT. Compartían los 534 registros españoles, con las mismas coordenadas; los otros 66 registros españoles del 01 no aparecían en el 04.
- Ambas muestras eran parciales. Los agrupamientos de marcadores y el encuadre también pueden cambiar la apariencia al variar el zoom o el ámbito.
- Por ejemplo, la ficha GBIF `6131493059` aparecía en ambos mapas: el cuaderno 01 mostraba *Canis lupus familiaris* como nombre aceptado, mientras el 04 mostraba *Canis lupus* por ser el nombre consultado. El nombre registrado en ambos CSV era *Canis familiaris*. No debe interpretarse la etiqueta del 04 como identificación individual del registro.

Los nombres binomiales simples se normalizan antes de consultar GBIF y se comprueba la coincidencia del nombre canónico. Para otros formatos, como nombres con autor, revisa el taxón resuelto. El `taxonKey` puede incluir registros relacionados con perros; consulta los campos taxonómicos de cada registro antes de sacar conclusiones.

Para comparar resultados, usa los identificadores `key` y las coordenadas, mantén los mismos filtros y ámbito, y comprueba `total_disponible_gbif` y `MAX_REGISTROS`. Si el total supera el límite, las estadísticas sólo describen la muestra descargada, no todas las ocurrencias disponibles.

### Otros cuadernos

| Cuaderno | Para qué usarlo |
|---|---|
| [`exploracion_02_catalogo_especies_es_pt.ipynb`](../notebooks/exploracion_02_catalogo_especies_es_pt.ipynb) | Catálogo vigente de ES+PT y descarga de una especie. Para trabajo nuevo, usa este y no el 04. |
| [`exploracion_03_canis_lupus_es_pt_altitud.ipynb`](../notebooks/exploracion_03_canis_lupus_es_pt_altitud.ipynb) | *Canis lupus* en ES y PT, 2020–2026, solo entre 1.000 y 3.000 m, sin perro doméstico. |
| [`gbif_especies_por_clase_es_pt.ipynb`](../notebooks/gbif_especies_por_clase_es_pt.ipynb) | Ver cinco especies de cada clase (mamíferos, escamosos, anfibios, insectos, plantas y aves) antes de descargarlas. |
| [`gbif_multiespecie_es_pt.ipynb`](../notebooks/gbif_multiespecie_es_pt.ipynb) | Lobo, lince, oso y quebrantahuesos: CSV por especie, CSV maestro y mapas, sin base de datos. |
| [`gbif_multiespecie_es_pt_sqlite_mysql.ipynb`](../notebooks/gbif_multiespecie_es_pt_sqlite_mysql.ipynb) | El mismo lote multi-especie más SQLite (`biodiversidad_gbif.db`) y, en opción, MySQL. Antes se llamaba `gbif_multiespecie_es_pt (1).ipynb`. |
| [`ingesta_gbif_mysql.ipynb`](../notebooks/ingesta_gbif_mysql.ipynb) y [`analisis_offline_gbif.ipynb`](../notebooks/analisis_offline_gbif.ipynb) | Pipeline MySQL del esquema de `src/` (ingesta y análisis sin red). |
| [`consultas_orm_mysql.ipynb`](../notebooks/consultas_orm_mysql.ipynb) | Cómo se construye el ORM y consultas a MySQL: mapeo, sesión, `select()`, familia, `raw_json` y el filtro de Indicadores. No escribe ni llama a GBIF. |

Esa base multi-especie no es `datos/gbif_biodiversidad.sqlite`. La base de la aplicación la crean `uv run python -m herramientas.crear_bd` y la pestaña Traer datos de GBIF (o `herramientas.descargar`), con organizaciones y datasets del Registry.

### Modo Offline (si ya tienes `datos/registros_gbif_brutos.json`):
```python
import json
with open("datos/registros_gbif_brutos.json", encoding="utf-8") as f:
    registros_crudos = json.load(f)
# Luego ejecutar solo las celdas de análisis (Sección 3+)
```

---

## 6. Referencias y Recursos

| Recurso | URL |
|---------|-----|
| Documentación oficial GBIF | https://www.gbif.org/developer/summary |
| Occurrence API (OpenAPI 3.1) | https://techdocs.gbif.org/en/openapi/v1/occurrence |
| Taxon API v2 (OpenAPI 3.1) | https://techdocs.gbif.org/en/openapi/v2/taxon |
| Species API v1 (obsoleta) | https://techdocs.gbif.org/en/openapi/v1/species |
| Darwin Core Standard | https://dwc.tdwg.org/ |
| Diccionario de datos GBIF | docs/diccionario_datos_gbif.md |
| Mapa interactivo generado | mapa_avistamientos_gbif.html |

---

## 7. Troubleshooting

### Problema: "GBIF no ha encontrado un taxón"
**Solución:** Verificar nombre científico (ej: `Canis lupus`, no `Canis lupus lupus`).

### Problema: Timeout en descarga
**Solución:** Aumentar `timeout=30` → `timeout=60` en las funciones API.

### Problema: Rate limit (429 Too Many Requests)
**Solución:** Aumentar `pausa_segundos` de 0.2 a 1.0 en `descargar_avistamientos_paginados()`.

### Problema: "Registros descargados: 0"
**Solución:** Revisar diagnóstico progresivo. Algún filtro está dejando 0 resultados.

### Problema: `CERTIFICATE_VERIFY_FAILED` / certificado autofirmado
**Solución:** En esta red, Netskope intercepta HTTPS. `src/gbif_cliente.py` carga `truststore` antes de llamar a GBIF. Los cuadernos que usan `requests` directamente tienen que hacer lo mismo en la primera celda; comprueba también que la CA de la red esté instalada.

### Problema: Consultar no ve la base
**Solución:** Revisa `DB_URL` en `.env`. Crea las tablas con `uv run python -m herramientas.crear_bd` y aplica `uv run python -m herramientas.migrar`. El archivo vigente de SQLite es `datos/gbif_biodiversidad.sqlite`. En MySQL, el servidor tiene que estar arrancado.

### Problema: la base existe pero las tablas están a cero
**Solución:** Crear la base no descarga ocurrencias. La ingesta es la pestaña Traer datos de GBIF o `uv run python -m herramientas.descargar`.

### Problema: el gráfico de proporción sale vacío o en 0–1
**Solución:** Sin `esfuerzo_referencia` no hay proporción. El informe dibuja entonces los registros por año y lo dice en el título. Para la proporción, ejecuta antes `uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES,PT` (`--clase` es obligatorio) y vuelve a generar el informe.

---

**Versión:** 1.4  
**Última actualización:** 2026-12-03  
**Autor:** gracobjo

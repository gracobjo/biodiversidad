# Resumen Integral del Proyecto: Plataforma B2B de Cribado Ambiental con GBIF en España

Este documento resume la propuesta de producto y el estado del prototipo de
cribado ambiental para consultoría en España. El prototipo funciona en local;
**todavía no es un SaaS B2B listo para producción**. La guía funcional y técnica
está en [CRIBADO_MVP.md](./CRIBADO_MVP.md); los
[requisitos](./ESPECIFICACION_REQUISITOS.md),
[casos de uso](./CASOS_DE_USO.md) y [diagramas](./UML.md) describen el sistema.

---

## 1. ¿Qué es GBIF y cómo funciona?

**GBIF** (*Global Biodiversity Information Facility*, o **Sistema Global de Información sobre Biodiversidad**) es una red internacional e infraestructura de datos abierta y gratuita que reúne información sobre dónde y cuándo se han registrado seres vivos en la Tierra. Cuenta con una secretaría internacional y nodos nacionales (como GBIF.ES en España, coordinado por el CSIC).

### Tipo de datos que reúne
* **Registros de ocurrencia:** observaciones o colectas que indican qué especie se encontró, en qué coordenadas geográficas y en qué fecha.
* **Fuentes heterogéneas:** especímenes históricos de museos y herbarios, proyectos de ciencia ciudadana, fotografías geoetiquetadas, estudios científicos y bases de datos de administraciones públicas.
* **Cobertura taxonómica y global:** plantas, animales, hongos y microorganismos, acumulando miles de millones de registros a nivel mundial.

### Funcionamiento técnico
1. **Red distribuida y estándares:** las instituciones publican sus datos manteniendo su propiedad mediante herramientas como IPT (*Integrated Publishing Toolkit*) bajo un estándar común llamado **Darwin Core**.
2. **Indexación y consulta:** GBIF indexa todos los conjuntos de datos, asigna identificadores únicos (como `datasetKey` y DOI para descargas) y ofrece tanto un portal web como una API REST pública para búsquedas filtradas.
3. **Licencias y atribución:** el acceso es abierto, pero cada conjunto de datos tiene su propia licencia Creative Commons (`CC0`, `CC-BY`, `CC-BY-NC`), lo que exige verificar los permisos de uso comercial y citar adecuadamente las fuentes.

---

## 2. Utilidades de descargar y procesar datos de GBIF

Mientras que el portal web sirve para consultas visuales puntuales, descargar o consumir datos de GBIF mediante API permite integrarlos en flujos técnicos y productos digitales de alto valor:

### 2.1. Utilidades técnicas y científicas
* **Análisis espacial avanzado (SIG / GIS):** cruzar coordenadas de avistamientos con capas de infraestructuras, carreteras, parcelas catastrales, ríos o espacios protegidos en herramientas como QGIS, ArcGIS o motores espaciales en Python (Shapely, GeoPandas).
* **Modelos predictivos y distribución de especies:** entrenar modelos estadísticos o de inteligencia artificial para proyectar el impacto del cambio climático sobre hábitats o anticipar la expansión de especies invasoras y plagas.
* **Limpieza y control de calidad:** filtrar registros por incertidumbre espacial (por ejemplo, descartar coordenadas con error superior a 1.000 metros), antigüedad de la cita o estado taxonómico aceptado.
* **Trazabilidad y respaldo normativo:** generar informes auditables que conservan los identificadores de origen (`datasetKey`, institución publicadora, DOI o conjuntos derivados) para justificar estudios ante la administración.

### 2.2. Perfiles que demandan esta información
* **Consultoras ambientales e ingenierías:** redacción de Estudios de Impacto Ambiental (EIA), documentos iniciales de proyecto y análisis de viabilidad previa antes de construir parques solares, eólicos, líneas eléctricas, carreteras o urbanizaciones.
* **Científicos y universidades:** investigación en ecología, conservación, polinizadores y seguimiento de biodiversidad.
* **Administraciones públicas y gestores del territorio:** planificación de espacios protegidos y control de especies exóticas invasoras.
* **Sector agrícola y forestal:** vigilancia temprana de plagas, patógenos de cultivos y fauna auxiliar.
* **Salud pública y epidemiología:** seguimiento de vectores transmisores de enfermedades (mosquitos, garrapatas, etc.).

### 2.3. Aplicaciones y nichos de negocio de un visor de avistamientos

Los siguientes usos y modelos de monetización son oportunidades a estudiar,
no funcionalidades ya disponibles ni resultados comerciales demostrados.

| Nicho de negocio | Utilidad clave de la aplicación | Modelo de monetización |
| :--- | :--- | :--- |
| **Consultoría ambiental y renovables (B2B)** | Cribado rápido (*pre-screening*) de especies protegidas o amenazadas en una parcela antes de comprar terrenos o proyectar instalaciones. | Suscripción SaaS mensual o pago por informe técnico generado. |
| **Cumplimiento ESG y Sostenibilidad Corporativa (B2B)** | Cruce de ubicaciones de fábricas, fincas o proveedores con biodiversidad local y Red Natura 2000 para reportes normativos (CSRD / TNFD). | Licencias anuales para consultoras ESG, auditoras y grandes empresas. |
| **Agricultura de precisión y gestión forestal (B2B)** | Alertas tempranas de presencia de plagas o especies invasoras en comarcas cercanas para planificar tratamientos. | Suscripción para cooperativas, agrónomos o empresas de control biológico. |
| **Ecoturismo y observación de naturaleza (B2C)** | Guías dinámicas sobre qué aves, flora o setas se observan cerca de una ruta de senderismo o en una época concreta. | Modelo *freemium*, guías digitales o afiliación turística. |
| **Educación y divulgación ambiental (B2B2C)** | Mapas interactivos para centros educativos, ayuntamientos o medios de naturaleza para explorar la biodiversidad local. | Licencias institucionales, patrocinios o widgets incrustables. |

---

## 3. Estrategia de Monetización en España: Enfoque B2B para Consultoría Ambiental

### Hipótesis para validar el enfoque B2B
* **Precio:** 15–25 € por informe o 59–99 €/mes son ejemplos de hipótesis comerciales, no precios validados ni ingresos garantizados.
* **Competencia y ahorro de tiempo:** deben contrastarse con consultoras y alternativas existentes; el tiempo de respuesta y el ahorro real no se han acreditado.
* **Propuesta de valor:** facilitar el cruce espacial con Catastro y la clasificación mediante un catálogo legal revisado, sin sustituir el criterio técnico ni la evaluación ambiental.

### Fuentes oficiales de España clave para cruzar con GBIF
1. **Estatus legal de protección (el filtro crítico):**
   * **CEEA y LESRPE:** Catálogo Español de Especies Amenazadas (*En Peligro de Extinción* y *Vulnerable*) y Listado de Especies Silvestres en Régimen de Protección Especial (MITECO).
   * **Catálogo Español de Especies Exóticas Invasoras:** Real Decreto 630/2013.
   * **Catálogos autonómicos:** regulaciones específicas por comunidad autónoma; su cruce y ámbito geográfico no están implementados.
2. **Cartografía oficial:**
   * **Sede Electrónica del Catastro:** consulta WFS de la parcela a partir de los primeros 14 caracteres de la referencia. La DGC no cubre todos los territorios forales.
   * **Capas del IGN:** ortofotos PNOA y mapa topográfico en el visor. El cruce con Red Natura 2000 o zonificación para renovables es una posibilidad futura, no una función implementada.

### Reglas críticas de licencias para explotación comercial
* Incluir **únicamente** registros bajo licencias **`CC0 1.0`** y **`CC BY 4.0`**.
* Excluir sistemáticamente los registros bajo **`CC-BY-NC`** (No Comercial).
* Conservar `datasetKey`, recuentos, licencias y datos disponibles de publicación para preparar la atribución. Hay que revisar las condiciones aplicables y citar correctamente cada fuente; esos identificadores y recuentos por sí solos no garantizan su cumplimiento.
* La búsqueda del prototipo no genera DOI de descarga ni registra automáticamente un [conjunto derivado de GBIF](https://www.gbif.org/derived-dataset).

---

## 4. Flujo Mínimo Viable (MVP) del Producto

El producto se articula en un recorrido lineal de **4 pasos** orientado a resolver el **Informe Preliminar de Gabinete** de una consultora ambiental:

1. **Entrada geográfica:** introducción de Referencia Catastral o subida de archivo vectorial (`.geojson`, `.kml`, `.zip` con Shapefile) y selección de radio de estudio (`1 km`, `5 km` o `10 km`).
2. **Consulta y cruce:** búsqueda en GBIF para España con coordenadas, sin problemas geoespaciales, incertidumbre entre 0 y 1.000 m y periodo configurable (15 años por defecto). Se comprueban las licencias `CC0 1.0` y `CC BY 4.0`, se filtran los puntos por el buffer y se cruzan los taxones con el JSON legal aportado por la persona usuaria.
3. **Visualización priorizada en mapa:**
   * **Rojo:** Críticas (`EN_PELIGRO` / `VULNERABLE` - CEEA).
   * **Ámbar:** Protegidas (`LESRPE`).
   * **Morado:** Invasoras (Catálogo Español de Especies Exóticas Invasoras).
   * **Azul:** Coincidencias pendientes de revisión, sin estatus aplicado.
   * **Gris:** Sin coincidencia aplicada ni pendiente en el catálogo suministrado (activable bajo demanda; no significa ausencia de protección).
4. **Exportación directa a trabajo:**
   * **Excel (`.xlsx`):** resumen por especie con estatus aplicados y pendientes, detalle de registros y hoja de atribución de fuentes GBIF; hoja `Catalogo` si hay metadatos.
   * **PDF:** datos de parcela, coincidencias aplicadas y pendientes, aviso preliminar y atribución de conjuntos GBIF. Actualmente no incluye una imagen del mapa.
   * **TXT:** nombres científicos detectados para contrastarlos con las fuentes oficiales; no es un catálogo legal.

El objetivo de menos de 30 segundos no está garantizado: depende de Catastro,
GBIF y del volumen de registros. Una cita en el buffer puede estar fuera de la
parcela; la distancia al polígono original es cero para puntos interiores o en
el borde. Las citas no prueban presencia actual ni sustituyen trabajo de campo.

---

## 5. Estado Actual del Desarrollo y Arquitectura

### Stack implementado
* **Backend:** Python y FastAPI; Shapely y PyProj para cálculos espaciales, `requests` para Catastro y GBIF y PyShp para shapefiles. El buffer usa la zona UTM apropiada y se devuelve en EPSG:4326.
* **Frontend:** React con Vite y Leaflet; capas PNOA y topográfica del IGN, controles de consulta, tabla y mapa. No usa Next.js.
* **Exportación:** `openpyxl` para Excel, ReportLab para PDF y descarga de nombres TXT en el navegador.
* **Integración local:** desde **Inicio** en Streamlit se selecciona un catálogo JSON y se arrancan los servicios en localhost. También es posible arrancarlos manualmente.

### Uso básico
1. Instala las dependencias Python y del frontend e inicia Streamlit en
   `127.0.0.1`; selecciona el catálogo JSON y pulsa **Iniciar y abrir cribado**.
   El catálogo vacío `{"version":"prueba","especies":[]}` sirve solo para
   comprobar la aplicación, no para identificar protección.
2. Introduce una referencia de 14 o 20 caracteres o selecciona uno de los
   ejemplos; alternativamente, sube un archivo vectorial válido. Selecciona
   radio y año inicial y pulsa **Analizar parcela**.
3. Explora el mapa y la tabla. Para ver citas con un catálogo vacío, activa
   **Mostrar citas generales en el mapa**. Exporta Excel o PDF y descarga el
   TXT de nombres para revisar los taxones con las fuentes oficiales.
4. Prepara un catálogo verificado; detén el cribado en Streamlit, selecciona el
   nuevo JSON y repite el análisis. Una clasificación ausente no demuestra que
   la especie esté desprotegida.

Los pasos de instalación, el formato del catálogo, el detalle de las hojas
Excel y las advertencias de interpretación están en
[CRIBADO_MVP.md](./CRIBADO_MVP.md).

### Funcionalidad disponible
* `POST /cribados` acepta referencia catastral o geometría GeoJSON; `POST /cribados/archivo` admite GeoJSON, KML o ZIP con shapefile y sus componentes obligatorios.
* El servicio calcula buffer, consulta GBIF de forma paginada, filtra espacialmente y cruza el catálogo por `speciesKey` o nombre exacto. También detecta coincidencias por género y familia para revisión, y separa los estatus pendientes por población, ámbito o nota. Los registros sin nombre se cuentan aparte y no se exportan.
* La respuesta contiene `parcela`, `buffer`, `ocurrencias`, `especies` y metadatos en el nivel raíz. `POST /exportar/excel` y `POST /exportar/pdf` generan documentos a partir del JSON enviado por el cliente; el Excel incluye atribución por `datasetKey`.
* El panel ofrece referencias de ejemplo, filtros, conteos, la lista de nombres y una guía para contrastarlos con las fuentes oficiales.

### Pendientes y límites
1. Preparar y mantener un catálogo legal completo y revisado. No se distribuye uno oficial ni se resuelven automáticamente sinónimos, subespecies, poblaciones o ámbitos autonómicos; las coincidencias pendientes requieren revisión experta.
2. Completar la atribución y el registro de conjuntos derivados cuando proceda; el PDF no incorpora captura del mapa.
3. Para un SaaS comercial faltan autenticación, aislamiento entre clientes, observabilidad, gestión de grandes descargas y revisión legal. La consulta de GBIF falla explícitamente al alcanzar el límite de paginación en vez de presentar resultados truncados como completos.
4. Validar disponibilidad y rendimiento de los servicios externos; las pruebas automatizadas no garantizan que una consulta real termine en 30 segundos.

---

## 6. Script de Generación Automática de `catalogo.json`

**No está implementado** `scripts/generar_catalogo.py`, ni se suministran
`data/catalogo.json` o `data/revision_manual.json` generados por ese proceso.
Actualmente el JSON debe prepararse y revisarse externamente, siguiendo el
[esquema y las fuentes oficiales](./CRIBADO_MVP.md#catálogo-legal).
El siguiente flujo es una propuesta para una futura implementación, no una
descripción de capacidades disponibles:

1. **Lectura y normalización:** estudiar la importación de CSV, Excel y Darwin Core, conservando el nombre original y su procedencia.
2. **Mapeo normativo:** revisar las categorías y sus ámbitos antes de asignar `EN_PELIGRO`, `VULNERABLE`, `LESRPE` o `INVASORA`.
3. **Resolución taxonómica:** contrastar nombres e identificadores GBIF sin aceptar silenciosamente coincidencias ambiguas, sinónimos o taxones de distinto rango.
4. **Control de calidad:** producir un catálogo candidato y una lista de revisión manual, con versiones y fuentes; una persona experta debe validar el resultado antes de usarlo.

---

## 7. Estrategia de Validación Comercial Inicial

* **Público objetivo inicial:** pequeñas y medianas consultoras ambientales (2 a 50 empleados) y técnicos autónomos (biólogos, ingenieros de montes y forestales) que redactan Estudios de Impacto Ambiental en España.
* **Canales de contacto:** directorios de Colegios Profesionales (Biólogos, Montes, Forestales) y búsqueda directa en LinkedIn por cargos técnicos (*Consultor Ambiental*, *Especialista GIS*, *Técnico de Medio Ambiente*).
* **Propuesta de validación:** ofrecer acceso gratuito durante 15 días a cambio de 10 minutos de retroalimentación sobre las columnas exactas del Excel y el formato del informe PDF antes de activar el cobro por informe o suscripción mensual.

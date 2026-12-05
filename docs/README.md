# 📚 Índice de Documentación - Biodiversidad GBIF

Bienvenido a la documentación completa del proyecto de exploración de biodiversidad con la API pública de GBIF.

---

## 🗂️ Estructura de Documentación

### 0. **[GUIA_USO.md](./GUIA_USO.md)** 
**Para:** quien va a usar la aplicación ahora.

**Contenido:** instalación, ventana Tkinter (incluido *SALIR*), consola, informe, Streamlit, cribado ambiental y problemas frecuentes. Empieza por aquí. El arranque corto está en [INICIO_RAPIDO.md](./INICIO_RAPIDO.md).

### 1. **[MANUAL_USUARIO.md](./MANUAL_USUARIO.md)** 👤
**Para:** quien necesita la visión completa de la aplicación (requisitos, casos de uso, diagramas y flujo de datos).

**Contenido:**
- ✅ **Los cuatro componentes de la aplicación:** cuadernos, ventana Tkinter, cuadro de mando Streamlit y cribado ambiental, con su forma de arranque
- ✅ **Flujo de datos central:** descarga GBIF → `datos/registros_gbif_brutos.json` (fuente única de verdad, recargable sin red) → `salidas_gbif_multiespecie/registros_biodiversidad_gbif.csv`, con diagrama
- ✅ **RF resumidos** (RF-01 a RF-22 y RF-C, coherentes con la especificación) y **FNF** en tabla
- ✅ **Casos de uso principales** (explorar especie, separar lobo/perro, poblar la base, análisis offline, exportar, indicadores, mapa, cribado)
- ✅ **Diagramas UML** en Mermaid: casos de uso, clases/módulos, secuencia de la descarga y reutilización JSON→CSV, y entidad-relación
- ✅ **Arranque** y **troubleshooting**, incluido el error típico de `streamlit run`

**Lectura recomendada:** 15-20 minutos

---

### 2. **[GUIA_API_GBIF.md](./GUIA_API_GBIF.md)** 🌍
**Para:** Desarrolladores, científicos de datos, arquitectos técnicos, educadores.

**Contenido:**
- ✅ **Enlaces oficiales** que usa el proyecto, al principio del cuaderno 01 (gbif.org/developer, techdocs OpenAPI, Occurrence, Species, Registry)
- ✅ **¿Qué es GBIF?** Qué agrega, desde cuándo, con qué estándar (Darwin Core)
- ✅ **¿Para qué sirve la API?** Automatizar descargas, consultar dinámicamente, validar taxonomía, pipelines, herramientas interactivas, educación
- ✅ **Arquitectura por sub-APIs:** Occurrence (`/v1/occurrence/search`, paginación de 300 y campos de control), Species (`/v1/species/match` del cuaderno y Taxon API v2 de la GUI), Registry (datasets y organizaciones)
- ✅ **Flujo de consulta típico:** del match al JSON bruto y al CSV, paso a paso
- ✅ **Limitaciones y sesgos:** 7 advertencias (registros ≠ individuos, sesgo geográfico y taxonómico, ambigüedad de *Canis lupus*, ofuscación de coordenadas, años incompletos, calidad variable)
- ✅ **Casos de uso del mundo real:** invasoras, zoonosis, polinizadores, educación, cambio climático

**Lectura recomendada:** 25-30 minutos

---

### 3. **[diccionario_datos_gbif.md](./diccionario_datos_gbif.md)** 📖
**Para:** Analistas de datos, auditores de calidad, usuarios avanzados.

**Contenido:**
- 130 campos del JSON bruto devuelto por GBIF
- Para cada campo: nombre, tipo de dato, descripción, cobertura (%), utilidad analítica
- Ejemplos de valores reales
- Referencias a Darwin Core
- Notas sobre campos derivados/transformados

**Lectura recomendada:** Consulta según necesidad (referencia)

---

### 4. **[CUADERNOS.md](./CUADERNOS.md)**
Qué hace cada `.ipynb` de `notebooks/`, cuándo usarlo y dónde deja CSV, JSON, HTML y bases de datos. Distingue `gbif_multiespecie_es_pt.ipynb` de `gbif_multiespecie_es_pt_sqlite_mysql.ipynb`.

### 5. **[ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md)**
Requisitos funcionales RF-01 a RF-22 y RF-C01 a RF-C13, y no funcionales: persistencia, interfaces, indicadores y cribado ambiental.

### 6. **[CASOS_DE_USO.md](./CASOS_DE_USO.md)**
Veintidós casos: cuadernos, ingesta, indicadores y cribado ambiental, incluido su arranque local y contraste de especies.

### 7. **[UML.md](./UML.md)**
Casos de uso, componentes, secuencias y modelos de la ventana ORM, los indicadores y el cribado ambiental, incluido su arranque desde Streamlit.

### 8. Pipeline
- [documentacion_del_pipeline.md](./documentacion_del_pipeline.md): ingesta, KPIs, informe y publicación. Los dos documentos separados de SQLite y de MySQL de la 0.1 ya no están.
- [MAPA_MODULOS.md](./MAPA_MODULOS.md): qué hace cada `.py` del proyecto, por capas, y los órdenes de ejecución reales (puesta en marcha, ingesta, mantenimiento, consumo, publicación y cribado).

### 9. **[CRIBADO_MVP.md](./CRIBADO_MVP.md)**
Arranque, selección de parcela y catálogo legal, consultas espaciales, mapa, exportaciones y límites del cribado preliminar.

### 10. **[GUIA_CRIBADO_GBIF.md](./GUIA_CRIBADO_GBIF.md)**
Uso detallado del cribado, descarga de nombres y explicación de las consultas,
filtros, atribución y cruce de citas de GBIF con el catálogo legal.

### 11. **[Catálogos para el cribado](../datos/catalogos/README.md)**
Fuentes, instantáneas, avisos y procedimiento de generación, revisión y comparación.

### Material histórico
[VISION_GENERAL.md](./VISION_GENERAL.md) y [RESUMEN_EJECUTIVO.md](./RESUMEN_EJECUTIVO.md) describen la versión 0.1. Los documentos de [exportaciones](./exportaciones/) conservan copias de cuadernos anteriores, no procedimientos vigentes. Para la aplicación actual consulta la guía de uso y los cuadernos versionados.

---

## 🚀 Rutas de Lectura Recomendadas

### 🎯 Si eres **usuario final/investigador:**
1. Comienza con **GUIA_USO.md**
2. Si vas a los cuadernos, sigue con **MANUAL_USUARIO.md** (sección 2: flujo de datos) y **CUADERNOS.md**
3. Consulta el troubleshooting de la guía según necesites

**Tiempo:** ~20 minutos

---

### 👨‍💻 Si eres **desarrollador/ingeniero de datos:**
1. Lee **GUIA_API_GBIF.md** completo (arquitectura, sub-APIs, limitaciones)
2. Consulta **UML.md**, **ESPECIFICACION_REQUISITOS.md** y la sección 6 de **MANUAL_USUARIO.md** (diagramas UML)
3. Usa **diccionario_datos_gbif.md** como referencia mientras codificas

**Tiempo:** ~40 minutos + exploración práctica

---

### 📚 Si eres **educador/docente:**
1. Lee **GUIA_API_GBIF.md** sección "Casos de uso del mundo real" (educación ambiental)
2. Consulta **MANUAL_USUARIO.md** sección 7 (arranque)
3. Adapta ejemplos del notebook para tu audiencia

**Tiempo:** ~15 minutos + preparación de lección

---

### 🔍 Si necesitas **validación de calidad de datos:**
1. Lee **MANUAL_USUARIO.md** sección 5 (CU-13: validación de calidad) y **CASOS_DE_USO.md** CU-13
2. Consulta **diccionario_datos_gbif.md** para cada campo a auditar
3. Revisa **GUIA_API_GBIF.md** sección "Limitaciones y sesgos" para contexto

**Tiempo:** ~25 minutos

---

## 📊 Archivo de Datos Generados

| Archivo | Tipo | Descripción | Uso |
|---------|------|-------------|-----|
| `datos/registros_gbif_brutos.json` | JSON | Muestra del cuaderno 01: *Canis lupus* en España, 600 registros, 130 campos | Relectura offline de esa descarga. La base MySQL y la SQLite del pipeline guardan otras consultas |
| `salidas_gbif_multiespecie/registros_biodiversidad_gbif.csv` | CSV | Dataset normalizado y transformado (se regenera al reejecutar el cuaderno 01) | Análisis BI, SQL, herramientas estadísticas |
| `salidas_gbif_multiespecie/mapa_avistamientos_gbif.html` | HTML | Mapa interactivo Folium | Visualización web; compartir con stakeholders |
| `registros_<especie>_es_pt.csv` | CSV | Registros seleccionados de ES+PT, exportados por el cuaderno 04 | Comparación territorial |
| `mapa_<especie>_es_pt.html` | HTML | Mapa ES+PT generado por el cuaderno 04 | Visualización por país |

Los dos cuadernos aplican el límite de descarga a ámbitos distintos; sus mapas no tienen por qué contener los mismos puntos españoles. El detalle de cada cuaderno está en [CUADERNOS.md](./CUADERNOS.md).

---

## 🔗 Enlaces Externos de Referencia

| Recurso | URL | Descripción |
|---------|-----|-------------|
| **GBIF Homepage** | https://www.gbif.org | Sitio oficial |
| **Developer Portal** | https://www.gbif.org/developer/summary | Documentación técnica general |
| **Occurrence API (OpenAPI 3.1)** | https://techdocs.gbif.org/en/openapi/v1/occurrence | Spec interactiva de endpoints |
| **Taxon API v2 (OpenAPI 3.1)** | https://techdocs.gbif.org/en/openapi/v2/taxon | Búsqueda y detalle taxonómico |
| **Species API v1 (obsoleta)** | https://techdocs.gbif.org/en/openapi/v1/species | API anterior |
| **Darwin Core Standard** | https://dwc.tdwg.org | Estándar de términología usado por GBIF |
| **GBIF Data Portal** | https://www.gbif.org/occurrence/search | Interfaz web para buscar registros |
| **GBIF Dashboard** | https://www.gbif.org/en/analytics | Estadísticas globales de GBIF |

---

## 📝 Alcance de la aplicación

La aplicación no está fija en una especie ni en un país. Cada consulta elige el nombre científico, uno o varios códigos ISO y un año o un intervalo de fechas. En Traer datos el código se puede buscar por el nombre del país. En Indicadores se comparan varias especies de una misma familia. MySQL y SQLite acumulan lo descargado.

### Muestra del cuaderno 01: *Canis lupus*
- **Nombre científico:** Canis lupus Linnaeus, 1758
- **usageKey (GBIF):** 5219173
- **Ámbito de esa descarga:** España, 2020–2026, 600 registros (de 2.390 que GBIF anunciaba entonces)
- **Distribución en la muestra:** noroeste (Galicia, Asturias, Castilla y León)
- **Hallazgo:** 307 registros (51,2 %) se clasifican como perro con `familiaris` en el epíteto específico o infraespecífico; los otros 293 como lobo. Hay que revisar la identificación y los demás campos taxonómicos.
- **Territorio en la muestra:** GADM de nivel 1 cubría el 98,8 %. El año 2026 estaba en curso.

---

## ✍️ Convenciones de Documentación

- **RF = Requisito Funcional** (qué debe hacer el sistema)
- **FNF = Requisito No Funcional** (cómo debe comportarse: rendimiento, seguridad, etc.)
- **CU = Caso de Uso** (escenario de usuario con flujo)
- **Darwin Core** = Estándar internacional TDWG para términos de biodiversidad
- **usageKey / taxonKey** = Identificador único de especie en GBIF (sinónimos)
- **offset/limit** = Parámetros de paginación HTTP (offset = posición de inicio, limit = registros por página)
- **endOfRecords** = Booleano en respuesta JSON indicando si es la última página

---

## 🐛 Reporte de Errores / Sugerencias

Si encuentras:
- **Errores en documentación:** Abre un issue en GitHub
- **Bugs en código:** Revisa el notebook y proporciona stack trace
- **Sugerencias de mejora:** Contacta al equipo de desarrollo

---

## 📄 Versionado de Documentación

| Versión | Fecha | Cambios |
|---------|-------|---------|
| 1.0 | 2026-11-22 | Creación inicial: MANUAL_USUARIO.md, GUIA_API_GBIF.md, este índice |
| 1.1 | 2026-11-27 | Indicadores de MySQL: `src/kpis/`, lanzadores `src/kpi_*.py`, RF-22 y CU-15 |
| 1.2 | 2026-11-27 | Pestaña Indicadores en la ventana de MySQL |
| 1.3 | 2026-11-27 | El alcance de la aplicación deja de presentarse como solo el estudio del lobo. La muestra de 600 registros queda acotada al cuaderno 01 |
| 1.4 | 2026-11-27 | Traer datos explica la descarga y carga especies disponibles para esos países y ese periodo |
| 1.5 | 2026-11-27 | La ventana abre Traer datos, Consultar e Indicadores. El indicador se ve también en gráfico y la tabla se puede contraer |
| 1.6 | 2026-11-28 | Indicadores compara varias especies de una familia, en una comunidad y provincia. Traer datos busca el país por su nombre. Las listas usan el nombre canónico, sin la cita del autor |
| 1.7 | 2026-11-28 | El cuaderno `consultas_orm_mysql.ipynb` explica el mapeo ORM y consulta MySQL sin escribir ni llamar a GBIF |
| 1.8 | 2026-12-03 | La guía de uso es el punto de entrada. Requisitos y casos dejan de citar `interfaz_gbif.py` y los scripts de ingesta retirados. El índice ya no enlaza los pipelines SQLite/MySQL de la 0.1 |
| 1.9 | 2026-12-05 | Cribado, enlaces de Consultar, publicación SQLite y distinción del material histórico. |
| 1.10 | 2026-12-05 | `MANUAL_USUARIO.md` reescrito como manual de la aplicación (RF/FNF, casos de uso, diagramas UML, flujo JSON→CSV). `GUIA_API_GBIF.md` reescrita alineada con los enlaces del cuaderno 01. Corregidas las referencias cruzadas huérfanas |

---

## 👥 Autoría

- **Análisis técnico:** Copilot SDK
- **Validación científica:** gracobjo
- **Fuente de datos:** GBIF Global Biodiversity Information Facility

---

**Última actualización:** 2026-12-05
**Ubicación:** `docs/` (esta carpeta)

---

## 🎓 Aprende Más

¿Listo para empezar? Sigue estos pasos:

1. **Comprende la aplicación:** Lee [GUIA_USO.md](./GUIA_USO.md) y el [README de la raíz](../readme.md). El [MANUAL_USUARIO.md](./MANUAL_USUARIO.md) resume la aplicación completa; la muestra del cuaderno 01 (*Canis lupus* en España) está en su sección 2
2. **Entiende la API:** Lee [GUIA_API_GBIF.md](./GUIA_API_GBIF.md)
3. **Ejecuta el código:** Abre `notebooks/exploracion_01_canis_lupus_espana_mortalidad.ipynb`. La guía de todos los cuadernos es [CUADERNOS.md](./CUADERNOS.md).
4. **Explora los datos:** Abre `salidas_gbif_multiespecie/registros_biodiversidad_gbif.csv` en Excel/pandas (regenerado por el cuaderno 01)
5. **Visualiza:** Abre `mapa_avistamientos_gbif.html` en el navegador

¡Que disfrutes explorando la biodiversidad! 🌿🦁🌍

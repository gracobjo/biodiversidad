> **Documento de la versión 0.1; puede no reflejar la aplicación actual.**

# 📦 Resumen Ejecutivo - Documentación Creada

Este resumen describe el primer paquete documental. La aplicación, desde entonces, consulta cualquier especie, país y periodo, guarda en SQLite o MySQL y calcula indicadores en `app_tkinter.py`. Las cifras de lobo y perro son la muestra del cuaderno 01.

La documentación posterior está en [CUADERNOS.md](./CUADERNOS.md), [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md), [CASOS_DE_USO.md](./CASOS_DE_USO.md) y [UML.md](./UML.md). Los cuadernos están en `notebooks/`. El JSON de esa muestra está en `datos/registros_gbif_brutos.json`.

## ✅ Documentos Entregados

Se han creado **5 documentos completos** en la carpeta `docs/` del proyecto, con un total de **~71 KB** de documentación técnica y conceptual.

```
docs/
├── 📄 README.md (8.4 KB)
│   └─ Índice general y mapa de navegación
│
├── 🚀 INICIO_RAPIDO.md (11 KB) ⭐ COMIENZA AQUÍ
│   └─ Rutas de lectura personalizadas por rol
│
├── 📋 MANUAL_USUARIO.md (23 KB) [PRINCIPAL]
│   ├─ 9 Requisitos Funcionales (RF)
│   ├─ 8 Requisitos No Funcionales (FNF)
│   ├─ 5 Casos de Uso con flujos
│   ├─ 4 Diagramas UML
│   ├─ Guía de instalación
│   └─ Troubleshooting
│
├── 🌍 GUIA_API_GBIF.md (21 KB) [ARQUITECTURA]
│   ├─ ¿Qué es GBIF? (concepto + estándares)
│   ├─ ¿Para qué sirve? (6 usos principales)
│   ├─ Arquitectura del API con diagramas
│   ├─ 3 Sub-APIs principales explicadas
│   ├─ Flujo de consulta paso a paso
│   ├─ 7 Limitaciones y sesgos importantes
│   └─ 5 Casos de uso del mundo real
│
└── 📖 diccionario_datos_gbif.md (8 KB) [REFERENCIA]
    └─ 130 campos GBIF con tipo, descripción, cobertura
```

---

## 🎯 Contenido Principal

### 📋 MANUAL_USUARIO.md (23 KB)

**Requisitos Funcionales (RF1-RF9):**
1. ✅ Resolución taxonómica exacta mediante Taxon API v2 y GBIF Backbone
2. ✅ Consulta multicriterio con paginación
3. ✅ Gestión de sesión HTTP persistente
4. ✅ Normalización territorial GADM
5. ✅ Separación de taxones ambiguos (*lupus* vs *familiaris*)
6. ✅ Extracción de evidencias científicas
7. ✅ Auditoría de mortalidad
8. ✅ Exportación a CSV
9. ✅ Cartografía interactiva Folium

**Requisitos No Funcionales (FNF1-FNF8):**
- Rendimiento, Confiabilidad, Escalabilidad
- Reproducibilidad, Interoperabilidad, Usabilidad
- Seguridad, Mantenibilidad

**5 Casos de Uso:**
| CU | Actor | Escenario |
|----|-------|-----------|
| CU1 | Ecólogo | Exploración general de distribución |
| CU2 | Veterinario | Análisis de mortalidad |
| CU3 | Especialista Canis | Comparativa lobo vs perro |
| CU4 | Data Steward | Validación de calidad de datos |
| CU5 | Ingeniero de datos | Integración en pipeline ETL |

**4 Diagramas UML:**
1. Diagrama de Clases (APIConsumer, SpeciesAPI, OccurrenceAPI, Record, GADM)
2. Diagrama de Secuencia (flujo completo de descarga con paginación)
3. Diagrama E-R (Occurrence ↔ Taxon, Dataset, Territory)
4. Diagrama de Flujo de Transformación de Datos (9 pasos de ETL)

---

### 🌍 GUIA_API_GBIF.md (21 KB)

**Secciones Principales:**

1. **¿Qué es GBIF?** (historia, visión, estándares Darwin Core)
   - Fundado en 2001
   - 60+ países, 1000+ instituciones
   - Repositorio centralizado de biodiversidad global

2. **¿Para qué sirve la API GBIF?**
   - Automatizar descargas de registros
   - Consultas dinámicas (SQL-like)
   - Integración en pipelines ETL
   - Validación taxonómica en tiempo real
   - Herramientas interactivas (web, móvil)
   - Fines educativos

3. **Arquitectura:**
   ```
   GBIF REST API (v1 y v2)
   ├─ Occurrence API (/v1/occurrence/search)
   ├─ Taxon API v2 (/v2/taxon/search/{datasetKey})
   └─ Registry API (datasets, organizaciones)
   ```

4. **Sub-APIs Explicadas:**
   - **Occurrence API:** 20+ parámetros de filtro, paginación `offset/limit`
   - **Taxon API v2:** Buscar nombres exactos y obtener `taxonID` en el GBIF Backbone
   - **Registry API:** Metadatos de datasets y organizaciones

5. **Flujo de Consulta Típico:** Paso a paso con diagramas

6. **7 Limitaciones Críticas:**
   - Registros ≠ individuos
   - Sesgo geográfico (Galicia vs Extremadura)
   - Sesgo taxonómico (aves >> hongos)
   - Ambigüedad *Canis lupus* (293 lobos y 307 perros en la muestra con la regla del proyecto)
   - Ofuscación de coordenadas en especies sensibles (±27.6 km)
   - Datos históricos heterogéneos
   - Calidad variable

7. **5 Casos de Uso Reales:**
   - Monitoreo de especies invasoras
   - Epidemiología de zoonosis
   - Agricultura de precisión
   - Educación ambiental
   - Investigación sistemática (cambio climático)

---

### 🚀 INICIO_RAPIDO.md (11 KB)

**Rutas de Lectura Personalizadas por Rol:**

| Rol | Ruta | Tiempo |
|-----|------|--------|
| Investigador | MANUAL_USUARIO.md (RF, FNF, CU) → Notebook | 25 min |
| Desarrollador | GUIA_API_GBIF.md (todo) → MANUAL_USUARIO.md (UML) | 40 min |
| Educador | GUIA_API_GBIF.md (CU educativos) → Inicio Rápido | 30 min |
| Data Steward | MANUAL_USUARIO.md (CU4) → diccionario_datos_gbif.md | 25 min |

---

### 📖 diccionario_datos_gbif.md (8 KB)

**130 Campos del JSON de GBIF:**
- Para cada campo: nombre, tipo, descripción, cobertura (%), utilidad
- Ejemplos de valores reales
- Referencias a Darwin Core
- Notas sobre campos derivados

---

## 📊 Hallazgos Principales Documentados

### Muestra del cuaderno 01 (600 registros de *Canis lupus* en España)

Estas filas no resumen la base MySQL ni las demás especies.

| Métrica | Resultado |
|---------|-----------|
| **Distribución de lobo** | Noroeste (Galicia 161, Castilla-León 72, Asturias 40) |
| **Composición taxonómica** | 51,2 % perros (`familiaris` como epíteto específico o infraespecífico), 48,8 % lobos según la regla del proyecto |
| **Evidencias dominantes** | Indicios indirectos: heces (104), huellas (13) |
| **Fototrampeo** | 64 registros "General", 23 "Multiespecie" |
| **Incertidumbre espacial** | Media 27.6 km en registros sensibles |
| **Mortalidad documentada** | 7 registros con `vitality == 'dead'` |
| **Cobertura territorial** | 98.8% en datos GADM normalizados |
| **Período analizado** | 2020-2026 (2026 en curso) |

---

## 🎓 Conceptos Clave Explicados

### Variables Críticas
- **taxonKey / usageKey:** ID único de especie (ej: 5219173 = *Canis lupus*)
- **specificEpithet:** Distinción taxonómica (lupus, familiaris, dingo)
- **GADM:** Territorio normalizado (nivel 1=región, 2=provincia, 3=municipio)
- **Darwin Core:** Estándar TDWG para biodiversidad
- **offset/limit:** Paginación HTTP (posición/tamaño página)
- **endOfRecords:** Indicador de última página

### Transformaciones Realizadas
1. JSON bruto (130 campos) → JSON aplanado
2. Taxonomía filtrada (lupus vs familiaris)
3. Territorio normalizado (GADM con 98.8% cobertura)
4. Evidencias unificadas (protocolo + dynamicProperties)
5. Mortalidad auditada (vitality == 'dead')
6. Exportación a CSV (60+ columnas analíticas)
7. Cartografía interactiva (Folium con clustering)

---

## 🔗 Referencias Integradas

**Documentación oficial GBIF:**
- Portal general: https://www.gbif.org/developer/summary
- Occurrence API (OpenAPI 3.1): https://techdocs.gbif.org/en/openapi/v1/occurrence
- Taxon API v2 (OpenAPI 3.1): https://techdocs.gbif.org/en/openapi/v2/taxon
- Species API v1 (obsoleta): https://techdocs.gbif.org/en/openapi/v1/species
- Darwin Core Standard: https://dwc.tdwg.org

**Dentro del proyecto:**
- Notebook principal: `notebooks/exploracion_01_canis_lupus_espana_mortalidad.ipynb`
- Dataset JSON bruto: `datos/registros_gbif_brutos.json` (600 registros, 130 campos)
- Dataset CSV normalizado: `salidas_gbif_multiespecie/registros_biodiversidad_gbif.csv` (600 × 60+ columnas), cuando se vuelve a ejecutar el cuaderno
- Mapa interactivo: `salidas_gbif_multiespecie/mapa_avistamientos_gbif.html`

---

## 🎯 Cómo Usar Esta Documentación

### Paso 1: Comienza Aquí ⭐
Lee [INICIO_RAPIDO.md](./INICIO_RAPIDO.md) (10 min)
→ Elige tu ruta según tu rol

### Paso 2: Aprende Conceptos
- **Si eres usuario:** Lee MANUAL_USUARIO.md secciones 1-3
- **Si eres técnico:** Lee GUIA_API_GBIF.md completo
- **Si eres docente:** Lee GUIA_API_GBIF.md + MANUAL_USUARIO.md sección 5

### Paso 3: Implementa
- Instala entorno Python 3.14
- Ejecuta el notebook
- Adapta filtros para tu caso de uso

### Paso 4: Referencia Constante
Usa diccionario_datos_gbif.md como referencia mientras analizas datos

---

## 📈 Métricas de Documentación

| Métrica | Valor |
|---------|-------|
| **Total documentos** | 5 |
| **Tamaño total** | ~71 KB |
| **Páginas A4 equivalentes** | ~35-40 |
| **Requisitos Funcionales documentados** | 9 |
| **Requisitos No Funcionales documentados** | 8 |
| **Casos de Uso** | 5 en MANUAL + 5 en GUIA = 10 |
| **Diagramas UML** | 4 |
| **Campos GBIF documentados** | 130 |
| **Sub-APIs explicadas** | 3 |
| **Limitaciones identificadas** | 7 |
| **Ejemplos de código** | 10+ |
| **Rutas de lectura personalizadas** | 4 |

---

## ✨ Características Destacadas

✅ **Documentación multiaudiencia:** Cada rol encuentra su camino  
✅ **Diagramas UML completos:** Clases, secuencia, E-R, flujos  
✅ **Casos de uso realistas:** 10 escenarios del mundo real  
✅ **Explicación del API en lenguaje natural:** No requiere conocimiento previo  
✅ **Limitaciones explícitas:** Sesgos, trampas, cuidados necesarios  
✅ **Referencias técnicas integradas:** Enlaces a OpenAPI, Darwin Core  
✅ **Diccionario de datos completo:** 130 campos con cobertura y utilidad  
✅ **Troubleshooting incluido:** Solución de problemas comunes  
✅ **Guía de instalación paso a paso:** Para Windows con `uv`  
✅ **Reutilización de datos:** el JSON bruto relee la muestra del cuaderno 01. MySQL y SQLite guardan el resto de consultas  

---

## 🚀 Próximos Pasos Sugeridos

1. **Instalar:** Python 3.14 + dependencias (5 min)
2. **Leer:** INICIO_RAPIDO.md → tu ruta personalizada (20-30 min)
3. **Ejecutar:** `python app_tkinter.py`, o el cuaderno 01 (10-15 min)
4. **Explorar:** CSV y mapa de esa muestra, o la pestaña Indicadores (tabla y gráfico) sobre la base (5 min)
5. **Cambiar especie, país y periodo:** la ventana y los cuadernos de catálogo y multi-especie ya lo hacen

---

## 📝 Notas de Autoría

- **Análisis técnico:** Copilot SDK (Claude)
- **Validación:** gracobjo (propietario del repositorio)
- **Fuente de datos:** GBIF Global Biodiversity Information Facility
- **Estándares:** Darwin Core (TDWG), ISO 8601, OpenAPI 3.1
- **Fecha de creación:** 2026-11-22

---

## ✅ Validación

Todos los documentos han sido:
- ✅ Creados en la carpeta `docs/`
- ✅ Escritos en Markdown con tablas, diagramas ASCII, enlaces
- ✅ Incluyen ejemplos concretos del proyecto (600 registros, Galicia, etc.)
- ✅ Están interconectados mediante hipervínculos
- ✅ Incluyen referencias externas a documentación oficial GBIF

---

**Estado:** ✅ COMPLETADO  
**Versión:** 1.0  
**Ubicación:** `C:\Users\chuwi\Documents\biodiversidad\docs\`  
**Archivos:** 5 documentos Markdown (~71 KB)

---

## 🎉 Resumen Final

Has recibido una **suite de documentación profesional** que cubre:

📋 **Manual de Usuario** con RF, FNF, Casos de Uso, Diagramas UML  
🌍 **Guía del API GBIF** con arquitectura, limitaciones, casos reales  
🚀 **Inicio Rápido** con rutas personalizadas por rol  
📖 **Diccionario de Datos** con 130 campos documentados  
📄 **README Índice** con navegación centralizada  

**El primer paquete para entender la muestra de *Canis lupus* y el API de GBIF.** La aplicación actual, con cualquier especie, las bases y los indicadores, está en el [README](./README.md) de esta carpeta y en el de la raíz del proyecto.

¡Que disfrutes! 🚀

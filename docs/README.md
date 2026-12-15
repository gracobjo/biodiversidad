# Documentación del proyecto

Este índice sirve para dos cosas: entender el proyecto en una primera visita
y encontrar después la documentación de uso, diseño y datos. **No hace falta
leer todos los documentos**: empieza por la ruta breve y sigue solo las ramas
que necesites.

La aplicación tiene dos recorridos principales:

1. **Exploración y análisis de ocurrencias GBIF:** descargar datos, guardarlos
   en SQLite o MySQL, consultarlos sin conexión y calcular indicadores.
2. **Cribado ambiental preliminar:** consultar citas cercanas a una parcela y
   contrastarlas con un catálogo legal suministrado y revisado por la persona
   usuaria.

El cribado es orientativo: no acredita presencia ni ausencia, no sustituye una
evaluación ambiental y requiere contrastar los resultados con fuentes oficiales
y criterio experto.

## Por dónde empezar

### Primera aproximación al proyecto

Sigue este orden para entender qué es, ponerlo en marcha y ver cómo se usa:

1. **[README de la raíz](../readme.md)** — resumen del problema, capacidades,
   tecnologías y estructura del repositorio.
2. **[Inicio rápido](./INICIO_RAPIDO.md)** — instalación y arranque de la
   aplicación actual.
3. **[Guía de uso](./GUIA_USO.md)** — recorrido práctico por Tkinter,
   herramientas de consola, Streamlit, cribado y avisos. Es la guía operativa
   vigente.
4. **[Pipeline GBIF → base → análisis](./documentacion_del_pipeline.md)** —
   cómo pasan los datos de GBIF a la base y de ahí a los indicadores y la web.
5. Si vas a mostrar el cribado, continúa con
   **[Cribado ambiental](./CRIBADO_MVP.md)** y después con la
   **[guía detallada del cribado](./GUIA_CRIBADO_GBIF.md)**.

### Guion breve para presentar el proyecto

1. Explica el objetivo y el alcance con el [README de la raíz](../readme.md).
2. Muestra cómo se arranca, siguiendo el [Inicio rápido](./INICIO_RAPIDO.md).
3. Recorre las funciones disponibles con la [Guía de uso](./GUIA_USO.md) y la
   aplicación abierta.
4. Cuenta el flujo de los datos con el
   [documento del pipeline](./documentacion_del_pipeline.md).
5. Presenta el cribado solo si es relevante, dejando claros sus
   [límites](./CRIBADO_MVP.md#catalogo-legal).

Para una presentación inicial, **no empieces** por el diccionario de campos,
los esquemas SQL, los diagramas completos ni los cuadernos archivados. Son
material de consulta, no una introducción al proyecto.

## Mapa de documentos

### Uso y visión funcional

| Documento | Qué muestra y cuándo abrirlo |
|---|---|
| [INICIO_RAPIDO.md](./INICIO_RAPIDO.md) | Preparación del entorno, comandos de arranque y rutas según lo que quieras hacer. |
| [GUIA_USO.md](./GUIA_USO.md) | Uso cotidiano de la versión actual: escritorio, consola, web, cribado, publicación y problemas frecuentes. |
| [MANUAL_USUARIO.md](./MANUAL_USUARIO.md) | Visión general de la aplicación, flujo de datos, requisitos resumidos, casos representativos y diagramas introductorios. Es más amplio que la guía práctica. |
| [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md) | Alcance, requisitos funcionales y no funcionales, interfaces, restricciones y criterios de aceptación. |
| [CASOS_DE_USO.md](./CASOS_DE_USO.md) | Escenarios paso a paso de los flujos principales, desde consultar GBIF hasta exportar un cribado. |

### Datos, arquitectura y desarrollo

| Documento | Qué muestra y cuándo abrirlo |
|---|---|
| [documentacion_del_pipeline.md](./documentacion_del_pipeline.md) | Recorrido actual de ingesta, persistencia, lectura, KPIs e informe/publicación. Buen puente entre uso y código. |
| [documentacion/15_flujo_peticion_a_fila.md](./documentacion/15_flujo_peticion_a_fila.md) | Una ingesta, paso a paso: de la petición a GBIF a la fila, con fichero, función y el `commit` de cada `with`. |
| [documentacion/16_ventana_tkinter.md](./documentacion/16_ventana_tkinter.md) | Mapa de la ventana de escritorio: hilo principal, pestañas y qué módulo de `src/` llama cada una. |
| [MAPA_MODULOS.md](./MAPA_MODULOS.md) | Responsabilidad de los módulos Python y orden real de ejecución de los flujos. Para orientarse en el código. |
| [PRUEBAS.md](./PRUEBAS.md) | Qué hace cada módulo de pruebas, cuántos casos contiene y cuál es el orden exacto de ejecución. |
| [UML.md](./UML.md) | Diagramas de casos de uso, componentes, entidades y secuencias; incluye el cribado. |
| [GUION_CUADERNOS.md](./GUION_CUADERNOS.md) | Orden para explicar los cuadernos antes de Tkinter: API, memoria, base y ORM. |
| [CUADERNOS.md](./CUADERNOS.md) | Qué hace cada notebook vigente, cuál elegir y qué resultados produce. |
| [GUIA_API_GBIF.md](./GUIA_API_GBIF.md) | Conceptos, endpoints y límites de las APIs de GBIF usadas por el proyecto. |
| [diccionario_datos_gbif.md](./diccionario_datos_gbif.md) | Significado y uso de los campos GBIF, campos del ORM y métricas derivadas; es una referencia, no lectura inicial. |
| [schema_gbif.sql](./schema_gbif.sql) | Esquema relacional para MySQL. |
| [schema_gbif_sqlite.sql](./schema_gbif_sqlite.sql) | Esquema equivalente para SQLite. |

### Cribado ambiental

| Documento | Qué muestra y cuándo abrirlo |
|---|---|
| [CRIBADO_MVP.md](./CRIBADO_MVP.md) | Arquitectura, ejecución, catálogo, formatos y límites del cribado preliminar. |
| [GUIA_CRIBADO_GBIF.md](./GUIA_CRIBADO_GBIF.md) | Uso detallado: entrada espacial, consulta a GBIF, filtros, cruce, interpretación y exportaciones. |
| [Guía de catálogos](../datos/catalogos/README.md) | Fuentes, instantáneas y proceso de construcción/revisión del catálogo usado por el cribado. |
| [proyecto_gbif_cribado_ambiental.md](./proyecto_gbif_cribado_ambiental.md) | Contexto y visión de producto. Separa el prototipo local de las hipótesis comerciales y las funciones futuras. No lo uses como especificación operativa. |

### Análisis y material de presentación

| Documento | Qué muestra y cómo interpretarlo |
|---|---|
| [analisis_exploratorio_del_dataset_canis_lupus_2020_2026.md](./analisis_exploratorio_del_dataset_canis_lupus_2020_2026.md) | Análisis de una muestra concreta de *Canis lupus* en España y Portugal. Es un resultado fechado, no una descripción general de la aplicación ni una cifra actual de GBIF. |
| [exploracion_biodiversidad_gbif-v6-es-pt.pdf](./exploracion_biodiversidad_gbif-v6-es-pt.pdf) | Informe PDF de exploración de biodiversidad GBIF para España y Portugal. |
| [informe_colecciones_2026.pdf](./informe_colecciones_2026.pdf) | Informe sobre colecciones de 2026. Úsalo como material de resultados, no como guía técnica. |
| [2026_del_mar_al_mapa.pptx](./2026_del_mar_al_mapa.pptx) | Presentación visual «Del mar al mapa» para mostrar el proyecto. |
| [RELEASE_v0.2.0.md](./RELEASE_v0.2.0.md) | Lista local de materiales preparados como adjuntos de la release v0.2.0; es una nota de distribución, no una guía de uso. |

## Documentos históricos y copias archivadas

Estos archivos pueden servir para reconstruir decisiones o resultados anteriores,
pero no son el punto de partida para ejecutar la aplicación actual:

| Documento | Estado |
|---|---|
| [VISION_GENERAL.md](./VISION_GENERAL.md) | Paquete documental inicial de la versión 0.1. Está marcado como histórico; algunas cifras, tamaños y rutas ya no representan la entrega actual. |
| [RESUMEN_EJECUTIVO.md](./RESUMEN_EJECUTIVO.md) | Resumen del primer paquete documental de la versión 0.1. No usar como resumen vigente del sistema. |
| [exportaciones/analisis_offline_gbif.md](./exportaciones/analisis_offline_gbif.md) | Copia antigua de un cuaderno de análisis; para ejecutar, usa el notebook versionado indicado al inicio del archivo. |
| [exportaciones/gbif_especies_por_clase_es_pt.md](./exportaciones/gbif_especies_por_clase_es_pt.md) | Copia de un cuaderno con código obsoleto; no seguir sus instrucciones de ejecución. Usa `notebooks/` y `CUADERNOS.md`. |
| [exportaciones/ingesta_gbif_mysql.md](./exportaciones/ingesta_gbif_mysql.md) | Traza de una ingesta antigua basada en un módulo retirado. No es el procedimiento vigente. |

## Rutas según lo que necesites

- **Solo quiero abrir la aplicación:** [INICIO_RAPIDO.md](./INICIO_RAPIDO.md)
  → [GUIA_USO.md](./GUIA_USO.md).
- **Quiero entender los datos y sus sesgos:** [GUIA_API_GBIF.md](./GUIA_API_GBIF.md)
  → [diccionario_datos_gbif.md](./diccionario_datos_gbif.md).
- **Quiero reproducir un análisis con notebooks:** [CUADERNOS.md](./CUADERNOS.md)
  → el notebook indicado para ese flujo.
- **Quiero modificar el código:** [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md)
  → [CASOS_DE_USO.md](./CASOS_DE_USO.md)
  → [documentacion_del_pipeline.md](./documentacion_del_pipeline.md)
  → [MAPA_MODULOS.md](./MAPA_MODULOS.md) y [UML.md](./UML.md).
- **Quiero evaluar el cribado:** [CRIBADO_MVP.md](./CRIBADO_MVP.md)
  → [GUIA_CRIBADO_GBIF.md](./GUIA_CRIBADO_GBIF.md)
  → [guía de catálogos](../datos/catalogos/README.md).

## Convenciones para leer los resultados

- Una ocurrencia de GBIF es una cita publicada, no necesariamente un individuo
  distinto ni una confirmación actual de presencia.
- El número de registros depende también del esfuerzo, las fuentes y los
  sesgos de muestreo.
- Una consulta vacía o una coincidencia ausente en el catálogo no demuestra
  ausencia de una especie ni ausencia de protección legal.
- Los resultados y cifras de los informes corresponden a muestras y fechas
  concretas; no deben presentarse como totales actuales sin volver a comprobar
  su origen.

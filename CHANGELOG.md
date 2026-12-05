# Changelog

## Sin publicar — Manual y guía del API reescritos
`docs/MANUAL_USUARIO.md` pasa a describir la aplicación completa (RF/FNF,
casos de uso, diagramas UML y el flujo `registros_gbif_brutos.json` →
`registros_biodiversidad_gbif.csv` del cuaderno 01). `docs/GUIA_API_GBIF.md`
se alinea con los enlaces del cuaderno (Occurrence v1, Species, Registry,
Techdocs OpenAPI). Se corrigen referencias cruzadas huérfanas del índice,
la guía de uso, el inicio rápido y el CU-01 (variable `ESPECIE_OBJETIVO`
que no existe en el cuaderno 01).
## Sin publicar — Documentación del catálogo de cribado

Las guías describen el generador, las instantáneas con y sin resolución GBIF,
el cruce territorial, la revisión de avisos y la comparación entre versiones.
Se explicitan los límites: sin Directivas Hábitats/Aves, CITES ni catálogos
autonómicos en las instantáneas; subespecies omitidas por defecto, categorías
sin confirmar y ámbitos no normalizables pendientes de revisión. La ausencia
en el catálogo no implica ausencia de protección; el resultado es preliminar.

## Sin publicar — Curación taxonómica y categorías pendientes

El conversor aplica correcciones GBIF trazables y admite categorías curadas
para filas sin categoría, sin asignar ninguna por defecto. Los casos curados
conservan nota y aviso de revisión; la caché se guarda también si falla GBIF.

## Sin publicar — Comparación de catálogos

El conversor admite `--comparar` para imprimir y guardar altas, bajas y
cambios de categoría o ámbito, incluidas poblaciones y taxones superiores.
La comparación no sustituye la revisión de fuentes, notas y excepciones.

## Sin publicar — Trazabilidad de exportaciones

El resumen de Excel incorpora vías del catálogo, regiones y estatus fuera de
ámbito; la hoja `Catalogo` conserva la versión también para catálogos antiguos.
El pie del PDF identifica el catálogo y su fecha disponible, y advierte de las
normativas no incluidas. La tabla identifica los taxones superiores consultados.

## Sin publicar — Cruce territorial preliminar

Se normalizan expresiones territoriales reconocidas por población y ámbito
invasor, con avisos para las desconocidas. Cada cita incluye una región
aproximada por caja geográfica. Los catálogos generados activan un cruce
territorial preliminar y reglas curadas de taxones superiores; los catálogos
anteriores conservan su comportamiento. Las notas y condiciones no resueltas
quedan pendientes. Las cajas no son límites administrativos y todo resultado
requiere revisión experta.

## Sin publicar — Preparación del catálogo

Se incorpora el conversor de tablas LESRPE/CEEA y CEEEI, junto con una
instantánea derivada y sus avisos. Las observaciones, discrepancias y
coincidencias GBIF dudosas conservan notas de revisión. No sustituye el
contraste de fuentes ni la revisión experta.

## Sin publicar — Consulta web

En Streamlit, Consultar muestra como enlaces las URL de las fichas de GBIF y
de las imágenes disponibles, sin modificar los CSV exportados. La documentación
aclara el arranque y los permisos del SQLite de publicación.

## Sin publicar — Catálogo legal del cribado

El cribado admite catálogos ampliados con poblaciones, ámbitos y taxones
superiores, y separa las coincidencias pendientes de revisión de los estatus
aplicados. La API, el panel, el Excel y el PDF conservan los detalles y avisos
disponibles; el mapa distingue las coincidencias pendientes. Los catálogos
mínimos existentes siguen siendo compatibles.
La [guía de cribado y GBIF](./docs/GUIA_CRIBADO_GBIF.md) explica el flujo y
sus limitaciones. El resultado es preliminar y requiere revisión experta; no
se distribuye un catálogo oficial.

## Fase 11a — Uso comercial

Cada ocurrencia guarda un código corto de licencia (`CC0`, `CC-BY`, `CC-BY-NC`, `OTRA`, `DESCONOCIDA`) en la columna `licencia`. La migración 010 lo rellena desde `raw_json`, sin volver a pedir los registros a GBIF. El filtro `uso=comercial` deja solo CC0 y CC BY. La versión del paquete sigue en 0.2.0.

## 0.2.0 — Limpieza final

Retira el stack SQLite manual y `interfaz_gbif.py`. Unifica la ingesta en `servicio_ingesta`, el catálogo de especies en `gbif_cliente` y documenta la app hasta la Fase 10. Índices GADM; material pesado fuera de git (release).

## Fase 10 — Streamlit

Cuadro de mando de solo lectura (`app_web.py`, `pages/`), caché, `query_params`, exportación SQLite de publicación y despliegue en Community Cloud.

## Fase 9 — Galería e informe

Miniaturas StillImage, informe HTML/PDF compartido entre GUI y web, campos de medios en DWCA y `publishingOrgKey`.

## Fase 8 — Ingesta avanzada

Download API, trozos, DOI, `retirado_en` y CLI `herramientas.ingestar` / `comprobar_retirados`.

## Fase 7 — Tendencias y esfuerzo

Series normalizadas, Theil-Sen, fenología y tabla `esfuerzo_referencia` (GADM y ámbito).

## Fase 6 — Espacial y diversidad

EOO/AOO, celdas 10 km, índices de diversidad y exportación GeoJSON.

## Fase 5 — KPIs y GUI unificada

Pestañas Traer datos / Consultar / Indicadores sobre el repositorio ORM; lanzadores `kpi_*.py`.

## Fase 4 — ORM SQLAlchemy 2

`models.py`, `database.py`, `BiodiversidadRepository`; MySQL 8 como destino principal.

## Fase 3 — Persistencia híbrida

Esquema relacional + `raw_json`; SQLite y MySQL como caché local de GBIF.

## Fase 2 — Notebooks

Exploración *Canis lupus*, catálogo ibérico, multi-especie y mapas Folium.

## Fase 1b — Multi-especie y Registry

Organizaciones/datasets del Registry y carga multi-especie ES+PT.

## Fase 1 — API GBIF

Match taxonómico, búsqueda de ocurrencias paginada y sesión HTTP con reintentos.

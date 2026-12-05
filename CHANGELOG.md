# Changelog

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

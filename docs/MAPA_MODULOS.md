# Mapa de módulos Python: qué hace cada `.py` y en qué orden se ejecutan

El código está en capas: ninguno de los módulos de capa alta se ejecuta sin pasar por los de abajo. Este mapa describe cada archivo y los flujos de ejecución reales.

## Capa 0 · Configuración e infraestructura

| Archivo | Qué hace |
|---|---|
| `src/db_config.py` | Lee `.env` y resuelve `DB_URL` (SQLite o MySQL). Todo lo demás le pregunta aquí a qué base conectarse. |
| `src/database.py` | Motor SQLAlchemy perezoso y `get_session()`. Importarlo no abre la base. |
| `src/models.py` | El ORM: tablas `taxones`, `vernaculos`, `organizaciones`, `datasets`, `ocurrencias`, `ingestas`, `esfuerzo_referencia`, `migraciones`. |
| `migraciones/001…010_*.py` | Migraciones idempotentes (columnas, tablas, índices). **No se ejecutan a mano**: las aplica `herramientas.migrar` en orden numérico. |
| `src/licencias.py` | Normaliza la licencia de cada ocurrencia (CC0, CC BY…) a un código corto. |
| `src/paises_gbif.py` | Catálogo de países ISO con nombre en español; alimenta el buscador de países de la GUI. |
| `src/mapa_enlaces.py` | Abre fichas de GBIF desde un mapa Folium en un cuaderno. |

## Capa 1 · Habla con GBIF

| Archivo | Qué hace |
|---|---|
| `src/gbif_cliente.py` | Todas las llamadas HTTP a la API: `/v1/species/match`, `/v2/taxon/search`, `/v1/occurrence/search` paginado, facetas, Download API con DOI. Sesión con reintentos (429/5xx) y `truststore` para el proxy corporativo. |
| `src/descarga.py` | Descarga de ocurrencias con tope configurable y el techo de 300/petición de GBIF. Usa `gbif_cliente`. |

## Capa 2 · Persistencia y consultas

| Archivo | Qué hace |
|---|---|
| `src/repository.py` | `BiodiversidadRepository`: el único que escribe. Upserts de taxón/organización/dataset/ocurrencia (sintaxis MySQL o SQLite según dialecto) y las consultas de análisis. |
| `src/servicio_ingesta.py` | Orquesta la ingesta completa: resolver taxón → paginar → pedir metadatos de datasets/organizaciones → escribir por `repository`, con partición por año/latitud, incremental y Download API. Deja historial en `ingestas`. |
| `src/consulta_gbif.py` | Fachada pandas para leer ocurrencias (usada por cuadernos). |
| `src/espacial.py` | EOO, AOO y cuadrícula EEA de 10 km. Puro cálculo, sin base. |
| `src/exportacion_gbif.py` | Exporta a CSV/JSON y construye el mapa Folium (calor, EOO, celdas). |
| `src/galeria_imagenes.py` | Miniaturas del servicio de imágenes de GBIF con caché en disco. |

## Capa 3 · Indicadores (`src/kpis/`)

| Archivo | Qué hace |
|---|---|
| `kpis/filtros.py` | El filtro común (`FiltroKPI`) que acota país, fechas, comunidad, especie… Todas las consultas de KPI lo usan. |
| `kpis/catalogo_issues.py`, `catalogo_domesticas.py` | Catálogos: gravedad de los issues de GBIF; especies domésticas a excluir. |
| `kpis/volumen.py`, `territorio.py`, `cobertura.py`, `evidencia.py`, `calidad.py`, `issues.py`, `duplicados.py`, `atipicos.py`, `taxonomia.py`, `publicadores.py` | Un tema por módulo: cuántos registros y por año, dónde (GADM), qué campos traen rellenos, evidencia/vitalidad, foto/hábitat/incertidumbre, problemas de calidad, duplicados, coordenadas atípicas, lobo frente a perro, quién publica. |
| `kpis/diversidad.py` | Riqueza, Shannon, Pielou, Simpson, Chao1 con intervalo y curvas de acumulación. |
| `kpis/espacial.py` | EOO/AOO/celdas por especie, aplicando exclusiones (generalizadas, duplicados). |
| `kpis/tendencias.py` | Serie anual, proporción respecto al esfuerzo de la clase, Theil-Sen, Mann-Kendall, fenología. |
| `kpis/grafico.py` | Las figuras matplotlib de cada tema. |
| `kpis/vista.py` | Une cada tema con su gráfico en filas/paneles listos para la GUI y la web. |
| `kpis/salida.py`, `json_sql.py` | Texto de consola compartido. `json_sql` reexporta `longitud_de_lista` de `repository`: `json_array_length` en SQLite y `JSON_LENGTH` en MySQL. |
| `src/kpi_*.py` (10 lanzadores) | Versión de consola (sin gráfico) de cada tema: `uv run python src/kpi_volumen.py …`. |

## Capa 4 · Informes (`src/informes/`)

| Archivo | Qué hace |
|---|---|
| `informes/citas.py` | Cita con DOI de la descarga o CSV de conjunto derivado. |
| `informes/figuras.py` | Figuras matplotlib → PNG en base64. |
| `informes/generar.py` | Genera el HTML del informe (y el CSV derivado); es el mismo generador de la GUI y de la web. |
| `informes/pdf.py` | PDF opcional con WeasyPrint; si falta GTK en Windows, no falla. |

## Capa 5 · Ventana de escritorio (`src/gui/`)

| Archivo | Qué hace |
|---|---|
| `gui/app.py` | La ventana: cuaderno de pestañas, cola de eventos, pestañas registradas. |
| `gui/comun.py` | Fechas, países y textos compartidos; sin controles. |
| `gui/uicn.py` | Nombre y color de la categoría UICN. |
| `gui/hilos.py` | Trabajo largo fuera del hilo de Tk. |
| `gui/filtros.py` | Filtros de la pestaña Indicadores. |
| `gui/pestana_descarga.py` | *Traer datos de GBIF*: catálogo, país, descarga y cancelación. Llama a `servicio_ingesta`. |
| `gui/pestana_consultar.py` | *Consultar*: tabla, ficha, CSV/JSON, mapa y resumen territorial. Lee por `repository` y exporta con `exportacion_gbif`. |
| `gui/pestana_indicadores.py` | *Indicadores*: temas, filtros, gráficos, informe. Usa `kpis/vista` y `kpis/grafico`. |
| `gui/pestana_galeria.py` | *Galería*: miniaturas con los filtros de Consultar. |
| `src/gui_tk.py`, `app_tkinter.py` | Fachada y lanzador: `uv run python app_tkinter.py` → `gui_tk.lanzar_gui` → `gui/app`. El mapa (hilo, pestañas y llamadas a `src/`) está en [documentacion/16_ventana_tkinter.md](./documentacion/16_ventana_tkinter.md). |

## Capa 6 · Cuadro de mando web (`src/web/` + `pages/` + `app_web.py`)

| Archivo | Qué hace |
|---|---|
| `web/arranque.py` | Resuelve la URL (secrets → `.env`) y detiene la app si hay migraciones pendientes. |
| `web/sesion.py` | Motor en caché (`@st.cache_resource`) y sesión. |
| `web/datos.py` | Consultas cacheadas por filtro. |
| `web/filtros.py` | Barra lateral y `st.query_params` para compartir vistas. |
| `web/cribado_local.py` | Gestor que arranca/para FastAPI y Vite del cribado en puertos locales. |
| `pages/0…7_*.py` | Inicio (métricas y arranque del cribado), Resumen, Consultar, Mapa, Indicadores, Galería, Informe, Ingestas. Todas pasan por `web/sesion` → `web/arranque`. |
| `app_web.py` | Punto de entrada: `st.navigation` con las ocho páginas. Solo lectura. |

## Cribado ambiental (`src/cribado/`, independiente del ORM)

| Archivo | Qué hace |
|---|---|
| `cribado/reglas.py` | Validación compartida de reglas de taxones superiores. |
| `cribado/ambito.py` | Normalización territorial orientativa del catálogo. |
| `cribado/servicio.py` | El núcleo: parcela del WFS de Catastro, buffer UTM, consulta paginada a GBIF por licencia, cruce con el catálogo legal, clasificación de especies. Usa `gbif_cliente`. |
| `cribado/archivos.py` | Lectura validada de GeoJSON/KML/SHP subidos. |
| `cribado/api.py` | FastAPI: `POST /cribados`, `/cribados/archivo`, `/exportar/*`. |
| `cribado/exportacion.py` | Excel y PDF a partir del JSON del cliente; no vuelve a llamar a GBIF. |
| `herramientas/construir_catalogo.py` | Convierte las tablas MITECO (LESRPE/CEEA, invasoras) en el catálogo legal JSON. Versión vigente. |
| `files/construir_catalogo.py` | Copia anterior del conversor, conservada junto a las tablas de origen. |

## Herramientas de consola (`herramientas/`)

| Comando | Qué usa | Qué hace |
|---|---|---|
| `crear_bd` | `database`, `models` | Crea las tablas en una base vacía. |
| `migrar` | `database`, `migraciones/` | Aplica en orden las migraciones no anotadas. |
| `descargar` | `servicio_ingesta` | Descarga una especie o grupo y anota la ingesta. |
| `ingestar` | `servicio_ingesta` | Masiva: partición, incremental, Download API. |
| `enriquecer_taxones` | `gbif_cliente`, `repository` | Categoría UICN y nombres comunes de las especies guardadas. |
| `reparar_taxones` | `models`, `repository` | Crea taxones que faltan y rellena `taxon_key`/`species_key`. |
| `comprobar_retirados` | `gbif_cliente`, `servicio_ingesta` | Marca ocurrencias que GBIF ya retiró. |
| `eliminar_ocurrencia` | `repository` | Borra una ocurrencia local por su clave. |
| `esfuerzo` | `descarga`, `gbif_cliente`, `kpis.tendencias` | Rellena `esfuerzo_referencia` (denominador de la proporción del informe). |
| `informe` | `informes.generar` | Informe HTML por consola. |
| `exportar_sqlite` | `repository`, `migrar` | Recorte SQLite para publicar la web. |

## Otros

- `tarea2/` — aplicación didáctica aparte (mini GUI + repositorio propio). No la usa la aplicación principal.
- `tests/` — suite pytest: normalmente usa SQLite temporal y HTTP simulado. Una prueba de Streamlit consulta la base configurada localmente y se omite si no encuentra el total esperado; `.env` puede aportar configuración de conexión, no datos de prueba.

## Órdenes de ejecución reales

### 1. Puesta en marcha (una vez, o tras un cambio de esquema)

```text
herramientas.crear_bd  →  db_config → database → models
herramientas.migrar    →  migraciones/001…010 en orden
```

### 2. Llenar la base (ingesta)

```text
GUI pestaña Traer datos  (o herramientas.descargar / herramientas.ingestar)
  → servicio_ingesta.ejecutar_ingesta
      → gbif_cliente.match_especie
      → descarga.planificar / paginar_ocurrencias / _catalogos
      → repository.anotar_ingesta y upsert_*  (el commit es get_session al salir de cada with)
  → GUI pestaña Consultar/Indicadores  (lee repository, no vuelve a GBIF)
```

### 3. Mantenimiento (después de ingestas)

```text
herramientas.enriquecer_taxones  →  gbif_cliente + repository
herramientas.reparar_taxones     →  repository
herramientas.comprobar_retirados →  gbif_cliente + repository
herramientas.esfuerzo            →  gbif_cliente (facetas) + descarga  [antes del informe si se quiere la proporción]
```

### 4. Consumir

```text
app_tkinter.py  → gui_tk → gui/app → pestañas
  Traer datos     → servicio_ingesta (escribe) + gbif_cliente + descarga
  Consultar       → repository + exportacion_gbif + kpis
  Indicadores     → kpis + informes
  Galería         → repository + galeria_imagenes
app_web.py      → web/sesion → web/arranque (frena si faltan migraciones) → pages/ → web/datos + kpis + informes
herramientas.informe / src/kpi_*.py   (consola)
```

### 5. Publicar

```text
herramientas.exportar_sqlite → recorte datos/publicacion.sqlite
app_web.py con DB_URL apuntando al recorte (Streamlit Cloud)
```

### 6. Cribado (flujo independiente)

```text
herramientas.construir_catalogo        → tablas MITECO → catálogo JSON legal
app_web.py (Inicio) → web/cribado_local → arranca cribado/api (FastAPI) y el frontend Vite
frontend → cribado/api → cribado/archivos → cribado/servicio → gbif_cliente + Catastro + catálogo
cribado/exportacion (Excel/PDF desde el resultado)
```

## Dependencias entre capas (resumen)

```mermaid
flowchart TB
    subgraph Capa0 [Capa 0 · infra]
        db_config[db_config] --> database[(database/models)]
    end
    subgraph Capa12 [Capas 1-2 · GBIF y base]
        gbifc[gbif_cliente] --> descarga[descarga]
        descarga --> si[servicio_ingesta]
        si --> repo[repository] --> database
    end
    subgraph Capa3 [Capa 3 · indicadores]
        kpis[kpis/*] --> repo
        kpis --> espacial[espacial]
    end
    subgraph Capa45 [Capas 4-5 · informes y GUI]
        inf[informes/*] --> kpis
        gui[gui/*] --> si
        gui --> kpis
        gui --> inf
        gui --> exp[exportacion_gbif]
    end
    subgraph Capa6 [Capa 6 · web]
        pages[pages/* + web/*] --> repo
        pages --> kpis
        pages --> inf
    end
    app1[app_tkinter.py] --> gui
    app2[app_web.py] --> pages
    subgraph crib [Cribado]
        cserv[cribado/servicio] --> gbifc
        capi[cribado/api] --> cserv
        cexp[cribado/exportacion]
    end
    pages -. arranca .-> capi
```

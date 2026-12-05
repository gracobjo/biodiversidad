# Diagramas UML

Los diagramas 1–5 describen el sistema **v0.2**: `app_tkinter.py`, `app_web.py`, `servicio_ingesta`, `BiodiversidadRepository` y cuadernos. Los diagramas 6–9 describen el cribado ambiental web incorporado después. Véanse [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md), [CASOS_DE_USO.md](./CASOS_DE_USO.md) y [CRIBADO_MVP.md](./CRIBADO_MVP.md).

## 1. Casos de uso (resumen actual)

```mermaid
flowchart LR
  inv[Investigador]
  ana[Analista]
  gbif[API GBIF]
  bd[(MySQL / SQLite)]

  inv --> CU_ing[Ingestar especie]
  inv --> CU_web[Explorar en Streamlit]
  ana --> CU_kpi[Calcular indicadores]
  ana --> CU_inf[Generar informe]
  CU_ing --> gbif
  CU_ing --> bd
  CU_web --> bd
  CU_kpi --> bd
  CU_inf --> bd
```

## 2. Componentes

```mermaid
flowchart TB
  subgraph clientes
    tk[app_tkinter.py]
    web[app_web.py + pages/]
    cli[herramientas.*]
    nb[notebooks]
  end

  subgraph nucleo [src]
    si[servicio_ingesta]
    gc[gbif_cliente]
    repo[repository]
    models[models]
    kpis[kpis]
    consulta[consulta_gbif]
    informes[informes]
    exporta[exportacion_gbif]
  end

  bd[(DB_URL)]

  tk --> si
  tk --> repo
  tk --> kpis
  tk --> informes
  web --> repo
  web --> kpis
  web --> informes
  cli --> si
  cli --> repo
  nb --> si
  nb --> consulta
  nb --> repo
  si --> gc
  si --> repo
  repo --> models
  repo --> bd
  consulta --> repo
  exporta --> tk
  exporta --> web
```

## 3. Entidades principales

`Taxon` (con `iucn_categoria`, `nombre_comun_es`), `NombreVernaculo`, `Organizacion`, `Dataset`, `Ocurrencia` (`species_key`, `issues`, `retirado_en`), `Ingesta`, `EsfuerzoReferencia`, `MigracionAplicada`.

## 4. De la API al ORM y las consultas locales

```mermaid
sequenceDiagram
  actor Usuario
  participant Ingesta as app_tkinter / herramientas.descargar / ingestar
  participant Consulta as cuaderno ORM / consultas locales
  participant SI as servicio_ingesta.ejecutar_ingesta
  participant Cliente as ClienteGbif + descarga.py
  participant GBIF as API REST GBIF
  participant R as BiodiversidadRepository
  participant S as SQLAlchemy Session
  participant M as Modelos ORM (models.py)
  participant E as Engine / dialecto
  participant DB as MySQL o SQLite

  Usuario->>Ingesta: especie, países y periodo
  Ingesta->>SI: ejecutar_ingesta(..., sesion_bd=get_session)
  SI->>Cliente: match_especie(nombre)
  Cliente->>GBIF: Taxon API v2 search/{datasetKey} (EXACT)
  GBIF-->>Cliente: ficha taxonómica
  Cliente-->>SI: taxón resuelto

  alt Búsqueda paginada
    loop Páginas de ocurrencias
      SI->>Cliente: paginar_ocurrencias(usageKey, filtros)
      Cliente->>GBIF: GET /occurrence/search
      GBIF-->>Cliente: resultados JSON + endOfRecords
      Cliente-->>SI: página de registros
    end
  else Download API
    SI->>GBIF: solicitar y descargar ocurrencias
    GBIF-->>SI: archivo de resultados
  end

  opt Completar metadatos de los registros
    SI->>Cliente: buscar datasets y organizaciones
    Cliente->>GBIF: GET /dataset/{key}
    GBIF-->>Cliente: ficha del dataset
    Cliente->>GBIF: GET /organization/{key}
    GBIF-->>Cliente: ficha de la organización
    Cliente-->>SI: catálogos JSON
  end

  SI->>S: abrir get_session()
  SI->>R: upsert taxón, organizaciones, datasets y ocurrencias
  R->>M: convertir campos y asociar tablas mapeadas
  R->>S: session.execute(insert(Modelo) ...)
  S->>E: compilar SQL según el dialecto
  E->>DB: INSERT / UPSERT
  DB-->>E: filas escritas
  E-->>S: resultado
  Note over S,DB: Al salir de get_session se confirma la transacción.
  Note over S,DB: Si hay una excepción se revierte la transacción.
  Note over S,DB: La sesión se cierra en ambos casos.
  S-->>SI: transacción completada
  SI-->>Ingesta: ResumenIngesta (DOI, trozos, conteos)
  Ingesta-->>Usuario: resultado de la ingesta

  opt Consulta local sin volver a GBIF
    Usuario->>Consulta: consulta ORM (por ejemplo, el cuaderno MySQL)
    Consulta->>S: get_session() + select(Ocurrencia...)
    S->>E: ejecutar SELECT
    E->>DB: SELECT sobre ocurrencias y tablas relacionadas
    DB-->>E: filas
    E-->>S: resultados
    S->>M: mapear filas a entidades o valores escalares
    M-->>Consulta: objetos ORM / resultados de la consulta
    Consulta-->>Usuario: tabla, resumen o análisis
  end
```

### Cómo leer el proceso ORM

- `models.py` define las clases mapeadas (`Taxon`, `Organizacion`, `Dataset` y `Ocurrencia`) y sus columnas y relaciones con las tablas.
- `BiodiversidadRepository` adapta los diccionarios JSON de GBIF a esas columnas. Para la ingesta masiva ejecuta sentencias SQLAlchemy con `Session.execute`; el *upsert* usa la sintaxis propia de MySQL o SQLite para no duplicar claves.
- `get_session()` delimita la transacción: confirma los cambios al terminar correctamente, revierte ante una excepción y cierra la sesión.
- Al consultar, `select(Ocurrencia...)` se traduce a SQL y SQLAlchemy devuelve entidades ORM o valores escalares, según las columnas seleccionadas. La consulta del cuaderno puede leer MySQL sin llamar de nuevo a GBIF.

Pipeline narrado: [documentacion_del_pipeline.md](./documentacion_del_pipeline.md). Los casos CU-08 a CU-15 de [CASOS_DE_USO.md](./CASOS_DE_USO.md) describen esta ventana, no la de la 0.1.

## 5. Proporción del informe

La proporción no sale de las ocurrencias ya guardadas. Hace falta el denominador de la clase.

```mermaid
sequenceDiagram
  participant U as Usuario
  participant E as herramientas.esfuerzo
  participant GBIF as API GBIF
  participant DB as esfuerzo_referencia
  participant I as Informe

  U->>E: --clase Mammalia --paises ES,PT
  E->>GBIF: facetas month por año
  E->>DB: totales de la clase
  U->>I: Generar informe
  I->>DB: lee el denominador
  I-->>U: gráfico de proporción
```

Si esa tabla está vacía para el filtro, el informe dibuja los registros por año y el título dice que no es la proporción.

## 6. Cribado ambiental: casos de uso y componentes

```mermaid
flowchart LR
  consultora[Persona consultora ambiental]
  responsable[Responsable del catálogo legal]
  subgraph casos [Casos de uso del cribado]
    cu16[CU-16 Preparar catálogo]
    cu17[CU-17 Cribar referencia]
    cu18[CU-18 Cribar archivo]
    cu19[CU-19 Explorar mapa y especies]
    cu20[CU-20 Exportar resultado]
    cu21[CU-21 Arrancar desde Streamlit]
    cu22[CU-22 Contrastar especies]
  end
  catastro[WFS Catastro DGC]
  gbif[API GBIF]
  ign[WMS IGN]

  responsable --> cu16
  consultora --> cu17
  consultora --> cu18
  consultora --> cu19
  consultora --> cu20
  consultora --> cu21
  consultora --> cu22
  responsable --> cu22
  cu17 --> catastro
  cu17 --> gbif
  cu18 --> gbif
  cu19 --> ign
```

```mermaid
flowchart TB
  usuario[Persona consultora]
  streamlit[Streamlit Inicio]
  gestor[Gestor local de procesos]
  subgraph navegador [Navegador]
    react[React / Vite]
    mapa[Leaflet]
    resultado[Resultado JSON en memoria]
  end
  subgraph api [FastAPI - src/cribado]
    rutas[api.py]
    archivos[archivos.py]
    servicio[servicio.py]
    exportacion[exportacion.py]
  end
  catalogo[(JSON legal externo)]
  catastro[WFS Catastro DGC]
  gbif[Occurrence API GBIF]
  ign[WMS PNOA y topográfico IGN]
  documentos[Excel / PDF]
  nombres[TXT de nombres]

  usuario -->|seleccionar JSON e iniciar| streamlit
  streamlit --> gestor
  gestor -->|arranca en localhost| react
  gestor -->|arranca en localhost| rutas
  streamlit -->|copia temporal seleccionada| catalogo
  usuario --> react
  react --> mapa
  react -->|solicitudes de cribado| rutas
  rutas --> archivos
  rutas --> servicio
  archivos -->|geometría validada| servicio
  servicio --> catalogo
  servicio --> catastro
  servicio --> gbif
  rutas -->|respuesta| react
  react --> resultado
  resultado -->|JSON para exportar| rutas
  rutas --> exportacion
  exportacion --> documentos
  documentos --> usuario
  resultado -->|generación en navegador| nombres
  nombres --> usuario
  mapa --> ign
```

El cribado no utiliza las tablas ORM ni persiste los resultados. El JSON legal lo aporta y revisa una persona responsable; los documentos reflejan el resultado enviado por el cliente.

## 7. Cribado y exportación: secuencia

```mermaid
sequenceDiagram
  actor U as Consultora
  participant UI as React / Leaflet
  participant API as FastAPI
  participant A as archivos.py
  participant S as servicio.py
  participant C as Catálogo JSON
  participant DGC as WFS Catastro
  participant GBIF as Occurrence API
  participant IGN as WMS IGN
  participant E as exportacion.py

  U->>UI: Referencia o archivo, radio y año desde
  alt Referencia catastral
    UI->>API: POST /cribados
    API->>S: Obtener parcela
    S->>DGC: GetParcel (primeros 14 caracteres)
    DGC-->>S: Geometría GML
  else Archivo vectorial
    UI->>API: POST /cribados/archivo (multipart)
    API->>A: Validar y convertir GeoJSON, KML o SHP
    A-->>API: Parcela en EPSG:4326
  end
  API->>S: Cribar parcela y radio
  S->>C: Cargar clasificación y versión
  S->>S: Proyectar, calcular buffer y envolvente
  loop CC0 1.0 y CC BY 4.0, páginas de hasta 300
    S->>GBIF: Buscar ocurrencias con filtros y envolvente
    GBIF-->>S: Página de citas
  end
  S->>S: Filtrar puntos y cruzar especie, género y familia
  S->>S: Separar coincidencias aplicadas y pendientes; agrupar
  S-->>API: Parcela, buffer, ocurrencias, especies y metadatos
  API-->>UI: Resultado JSON
  UI->>IGN: Solicitar teselas WMS
  IGN-->>UI: Ortofoto o mapa topográfico
  UI-->>U: Mapa, contadores y tabla

  opt Exportar resultado
    U->>UI: Excel o PDF
    UI->>API: POST /exportar/excel o /exportar/pdf con resultado JSON
    API->>E: Generar documento y atribución
    E-->>API: Archivo binario
    API-->>UI: Descarga
    UI-->>U: Excel o PDF
  end
  opt Descargar y contrastar nombres
    U->>UI: Descargar nombres TXT
    UI->>UI: Ordenar y deduplicar todas las especies
    UI-->>U: Lista TXT de nombres
    U->>U: Contrastar con fuentes oficiales y preparar JSON
  end
```

Los errores de entrada o de servicios externos se comunican al cliente. El objetivo de 30 segundos no está garantizado y la consulta de búsqueda de GBIF no genera un DOI.

## 8. Cribado: modelo lógico del intercambio

El diagrama representa la forma conceptual de los datos intercambiados, no entidades ORM ni tablas persistentes. Los campos completos y los endpoints se describen en [CRIBADO_MVP.md](./CRIBADO_MVP.md).

```mermaid
classDiagram
  class Solicitud {
    referencia_catastral o geojson o archivo
    radio_m
    periodo_anios
  }
  class Resultado {
    parcela: GeoJSON
    buffer: GeoJSON
    centroide: GeoJSON
    superficie_m2
    radio_m
    periodo_anios
    catalogo_version
    catalogo_metadata
    registros_sin_nombre
    registros_taxonomia_incompleta
  }
  class Ocurrencia {
    geometry: Point
    properties: datos GBIF
    estatus_legal
    estatus_pendiente
    coincidencias_legales
    taxonomia_incompleta
    prioridad
    distancia_m
    url_gbif
  }
  class Especie {
    nombre_cientifico
    speciesKey
    estatus_legal
    estatus_pendiente
    coincidencias_legales
    taxonomia_incompleta
    prioridad
    registros
    distancia_minima_m
    ultima_observacion
    incertidumbre_media_m
    incertidumbre_minima_m
  }
  class EntradaCatalogo {
    speciesKey o nombre_cientifico
    estatus
    poblaciones, ambito_invasora, nota
  }
  class TaxonSuperior {
    rango, nombre, estatus
    ambito, texto_original, nota
  }
  Solicitud --> Resultado : genera
  Resultado "1" *-- "0..*" Ocurrencia : ocurrencias.features
  Resultado "1" *-- "0..*" Especie : especies
  Ocurrencia ..> EntradaCatalogo : cruce opcional
  Ocurrencia ..> TaxonSuperior : coincidencia pendiente
```

Una prioridad agrupa cada especie o cita para visualizarla; no elimina estatus legales adicionales. Las coincidencias pendientes se conservan separadas de los estatus aplicados; cuando no hay estatus aplicado se visualizan como revisión. Una ausencia de coincidencia con el catálogo no demuestra ausencia de protección. Todo resultado requiere revisión experta.

## 9. Arranque local desde Streamlit

```mermaid
sequenceDiagram
  actor U as Consultora
  participant ST as Streamlit Inicio
  participant G as Gestor local
  participant C as Catálogo temporal
  participant API as FastAPI
  participant UI as Vite / React
  U->>ST: Seleccionar JSON e iniciar
  ST->>G: Contenido del catálogo
  G->>C: Guardar copia y validar
  G->>API: Iniciar con CRIBADO_CATALOGO
  G->>UI: Iniciar con proxy hacia API
  G->>API: Comprobar disponibilidad
  G->>UI: Comprobar frontend y proxy
  ST-->>U: Abrir navegador o mostrar enlace
  U->>ST: Detener cribado
  ST->>G: Detener procesos propios
  G->>C: Eliminar copia temporal
```

Sin archivo seleccionado, el gestor puede utilizar la ruta configurada en
`CRIBADO_CATALOGO`; en ese caso no crea ni elimina una copia temporal. La
selección de un nuevo catálogo exige detener primero el cribado activo.

# Diagramas UML

Los diagramas describen el sistema en **v0.2**: `app_tkinter.py`, `app_web.py`, `servicio_ingesta`, `BiodiversidadRepository` y cuadernos. Requisitos y casos de uso históricos: [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md) y [CASOS_DE_USO.md](./CASOS_DE_USO.md) (aviso 0.1).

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

Pipeline narrado: [documentacion_del_pipeline.md](./documentacion_del_pipeline.md). Los casos CU-08 a CU-15 de [CASOS_DE_USO.md](./CASOS_DE_USO.md) y los RF de [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md) describen esta ventana, no la de la 0.1.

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

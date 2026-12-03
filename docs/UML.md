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

## 4. Secuencia de ingesta

```mermaid
sequenceDiagram
  participant UI as GUI / CLI / cuaderno
  participant SI as servicio_ingesta
  participant GBIF as API GBIF
  participant R as BiodiversidadRepository
  participant DB as MySQL/SQLite

  UI->>SI: ejecutar_ingesta(nombre, países, …)
  SI->>GBIF: Taxon API v2 search/{datasetKey} (EXACT)
  SI->>GBIF: occurrence/search o Download API
  SI->>R: upsert taxón, orgs, datasets, ocurrencias
  R->>DB: commit
  SI-->>UI: ResumenIngesta (DOI, trozos, conteos)
```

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

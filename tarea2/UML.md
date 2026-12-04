# Diagramas — aplicación de consola de Tarea 2

Estos diagramas describen solo esta carpeta, no la aplicación web de cribado.
El funcionamiento detallado está en [DESARROLLO.md](DESARROLLO.md) y los
escenarios en [CASOS_DE_USO.md](CASOS_DE_USO.md).

## Componentes

```mermaid
flowchart LR
    U[Persona usuaria] --> APP[app.py: menú de consola]
    APP --> CLI[gbif_client.py]
    CLI --> TAX[GBIF Taxon API v2]
    CLI --> OCC[GBIF Occurrence API v1]
    APP --> REP[repository.py: CRUD]
    REP --> MOD[models.py: Occurrence]
    REP --> DB[(SQLite: occurrences)]
    INIT[database.py: motor y esquema] --> DB
    APP --> INIT
```

## Importación

```mermaid
sequenceDiagram
    actor U as Persona usuaria
    participant APP as Menú
    participant GBIF as Cliente GBIF
    participant API as API GBIF
    participant REP as Repositorio
    participant DB as Base local
    APP->>REP: Consultar nombres científicos distintos
    REP->>DB: Leer nombres de ocurrencias
    DB-->>REP: Nombres
    REP-->>APP: Nombres ordenados
    U->>APP: Elegir nombre local o escribir otro
    APP->>GBIF: Buscar taxones
    GBIF->>API: Búsqueda taxonómica exacta
    API-->>GBIF: Candidatos
    GBIF-->>APP: Candidatos con taxonID
    U->>APP: Elegir taxón, alcance, país y año
    loop Páginas de 20, máximo 60 ocurrencias
        APP->>GBIF: Buscar ocurrencias
        GBIF->>API: Solicitar página con coordenadas
        API-->>GBIF: Total y resultados
        GBIF-->>APP: Página
    end
    opt Solo taxón aceptado exacto
        APP->>APP: Filtrar claves aceptadas en registros recuperados
    end
    U->>APP: Seleccionar números, todos o cancelar
    APP->>REP: Guardar seleccionadas en transacción
    REP->>DB: Omitir duplicadas e insertar copias
    DB-->>APP: Resultado de la transacción
    APP-->>U: Claves guardadas y duplicadas
```

## Modelo local

```mermaid
classDiagram
    class Occurrence {
        occurrence_key: int (clave primaria GBIF)
        taxon_key: int opcional
        scientific_name: texto
        country_code: texto opcional
        event_date: texto opcional
        year: int opcional
        decimal_latitude: float opcional
        decimal_longitude: float opcional
        dataset_key: texto opcional
        gbif_url: texto
        notes: texto
        review_status: texto
        raw_json: JSON
        created_at: fecha y hora
    }
```

El estado y la nota son locales; `raw_json` conserva el registro recibido.
No se crean tablas de taxones ni datasets en esta aplicación.

# Pipeline GBIF → base local → análisis

Flujo actual de la aplicación (v0.2). Sustituye los documentos separados SQLite/MySQL de la v0.1.

## Visión

1. **Ingesta (online):** `servicio_ingesta.ejecutar_ingesta` resuelve el taxón, pagina o descarga DWCA, y escribe con `BiodiversidadRepository`.
2. **Análisis (offline):** la misma base (MySQL 8 o SQLite vía `DB_URL`) alimenta KPIs, GUI Tkinter, cuadro Streamlit e informe HTML.

```text
GBIF API
   │
   ▼
servicio_ingesta  ──►  BiodiversidadRepository  ──►  MySQL / SQLite
                              │
          ┌───────────────────┼───────────────────┐
          ▼                   ▼                   ▼
     src/kpis/           app_tkinter.py        app_web.py
     kpi_*.py            (Traer / Consultar     (Resumen…Ingestas)
                          Indicadores /          informes /
                          Galería / Informe)     exportar_sqlite
```

## Conexión

`DB_URL` en `.env` (o piezas `DB_HOST`…`DB_NAME`). En Streamlit Cloud, `DB_URL` en secrets. Crear tablas: `uv run python -m herramientas.crear_bd`. Migraciones: `uv run python -m herramientas.migrar`.

## Ingesta

El paso a paso (ficheros, funciones y en qué `with` hace `commit` `get_session`) está en [documentacion/15_flujo_peticion_a_fila.md](./documentacion/15_flujo_peticion_a_fila.md). El diagrama de secuencia es el apartado 4 de [UML.md](./UML.md).

- GUI: pestaña *Traer datos de GBIF*.
- CLI: `uv run python -m herramientas.ingestar --especie "…" --paises ES,PT …`
- Cuaderno: `notebooks/ingesta_gbif_mysql.ipynb` (llama a `ejecutar_ingesta`).
- Catálogo por clases: `gbif_cliente.listar_especies_con_coordenadas`.

## Lectura y KPIs

- Repositorio: `buscar_ocurrencias` / `contar_ocurrencias` (filtra `species_key` o `taxon_key`, respeta `retirado_en`).
- Fachada pandas para cuadernos: `consulta_gbif.cargar_ocurrencias`.
- Indicadores: `src/kpis/` y lanzadores `src/kpi_*.py`.
- Proporción del informe: antes, `uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES,PT`. Sin esa tabla, el gráfico es la serie de registros por año.
- Informe: `src/informes/generar.py` (GUI y web). El HTML explica cada variable. En Windows el PDF se imprime desde el navegador.

## Publicación web

`herramientas.exportar_sqlite` genera un recorte SQLite para el panel, que no
modifica sus datos. La exportación no establece permisos de solo lectura sobre
el archivo: si hacen falta, deben configurarse en el sistema de archivos.
Arranca con `uv run streamlit run app_web.py` y `DB_URL` apuntando al recorte
(o a MySQL en local). Consulta [GUIA_USO.md](./GUIA_USO.md#6-publicar-la-web-en-streamlit-community-cloud).

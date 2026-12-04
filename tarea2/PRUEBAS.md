# Pruebas de Tarea 2

Este documento describe qué comprueba la suite de `tests/test_crud.py` y cómo ejecutarla. Las pruebas están escritas con `unittest`, que viene incluido en Python; no hace falta instalar `pytest`.

## Qué comprueba la suite

Actualmente hay 28 pruebas agrupadas en cinco clases. Se centran en los comportamientos importantes para la entrega: CRUD local, llamadas a GBIF, paginación limitada, selección del usuario y actualización segura del esquema.

### `OccurrenceRepositoryTests` — 19 pruebas

Cada prueba prepara su propia base SQLite en memoria y la elimina al terminar.

1. **`test_create_read_update_delete`** — crea una ocurrencia, la lee, comprueba el estado inicial `pending`, modifica la nota y el estado, y finalmente la borra.
2. **`test_list_filters_by_scientific_name_country_and_year`** — guarda registros de ejemplo y comprueba que los filtros combinados devuelven solo los coincidentes.
3. **`test_invalid_review_status_is_rejected`** — verifica que no se puedan guardar estados fuera de `pending`, `reviewed` y `discarded`.
4. **`test_invalid_gbif_record_does_not_create_a_row`** — envía una latitud no numérica y comprueba que no quede ninguna fila guardada.
5. **`test_api_failure_during_import_does_not_create_a_row`** — simula un error de GBIF durante la importación y comprueba que no se persista nada.
6. **`test_import_flow_saves_multiple_selected_occurrences`** — simula la respuesta de GBIF y las entradas de consola para verificar que se puedan importar varios resultados.
7. **`test_create_rejects_duplicate_occurrence_key`** — comprueba que una clave GBIF ya guardada no se pueda insertar por segunda vez.
8. **`test_update_and_delete_report_missing_record`** — confirma que actualizar o borrar una clave inexistente produce un error explícito.
9. **`test_scientific_names_are_distinct_sorted_and_not_limited_to_50`** — comprueba el orden, la ausencia de duplicados y la consulta de más de 50 nombres.
10. **`test_choose_taxon_uses_numbered_local_name_in_gbif_search`** — comprueba la lista numerada y que el nombre elegido se consulte en GBIF.
11. **`test_choose_taxon_allows_manual_name_and_taxon_cancellation`** — verifica la entrada de otro nombre y la cancelación en los candidatos.
12. **`test_choose_taxon_requests_manual_name_when_database_empty`** — comprueba la entrada manual cuando no hay ocurrencias guardadas.
13. **`test_choose_taxon_rejects_invalid_local_selection`** — verifica que las opciones inválidas no inicien una consulta a GBIF.
14. **`test_import_flow_accepts_existing_local_name`** — importa una ocurrencia usando un nombre seleccionado de la base local.
15. **`test_exact_taxon_import_excludes_descendants_and_unverifiable_records`** — filtra subespecies y claves no comprobables, conservando claves aceptadas exactas.
16. **`test_related_taxon_import_shows_accepted_name_and_keeps_descendants`** — conserva taxones relacionados y muestra el nombre aceptado.
17. **`test_exact_taxon_import_resolves_selected_synonym`** — consulta y filtra usando la clave aceptada de un sinónimo.
18. **`test_exact_taxon_import_requires_resolvable_accepted_key`** — rechaza el filtro exacto si falta la clave aceptada del sinónimo.
19. **`test_taxonomic_scope_cancellation_does_not_query_occurrences`** — comprueba que cancelar el alcance no consulte ocurrencias.

### `GBIFClientTests` — 6 pruebas

Estas pruebas sustituyen `requests.Session` por un `Mock`; no realizan conexiones reales.

1. **`test_taxon_search_uses_exact_scientific_name`** — comprueba que la búsqueda envíe el nombre y los parámetros `EXACT` y `SCIENTIFIC`.
2. **`test_occurrence_search_applies_country_year_and_coordinate_filters`** — verifica `taxonKey`, país, año, coordenadas y offset inicial.
3. **`test_occurrence_search_sends_requested_offset`** — comprueba que el cliente transmita el offset solicitado.
4. **`test_http_errors_are_reported_as_gbif_errors`** — verifica que un error HTTP se convierta en `GBIFAPIError`.
5. **`test_unexpected_json_shape_is_reported`** — comprueba el error cuando la respuesta JSON no tiene el formato de objeto esperado.
6. **`test_occurrence_response_requires_a_valid_count`** — comprueba que la respuesta de ocurrencias incluya un recuento válido.

### Otras pruebas — 3

- **`PaginationTests.test_fetch_respects_page_size_and_total_import_cap`** — simula 100 resultados y verifica que se soliciten páginas con offsets `0`, `20` y `40`, sin superar el máximo configurado.
- **`CLISelectionTests.test_multiple_selection_accepts_indexes_all_and_cancel`** — comprueba la selección de varios índices, `todos` y `0` para cancelar; también verifica que los índices repetidos no dupliquen una selección.
- **`DatabaseMigrationTests.test_existing_database_gets_review_status_without_losing_rows`** — construye una tabla con el esquema anterior y confirma que la aplicación añada `review_status` con valor `pending` sin perder la fila existente.

## Ejecutar todas las pruebas en Windows

Abre PowerShell en la raíz del repositorio y ejecuta:

```powershell
cd tarea2
.\.venv\Scripts\Activate.ps1
python -m unittest discover -s tests -v
```

Si todavía no has creado el entorno virtual o instalado los paquetes, consulta la sección de instalación del [README](README.md):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Al finalizar correctamente, `unittest` muestra `Ran 28 tests` y `OK`. Algunas pruebas de importación imprimen en la consola los mensajes que produciría la aplicación; esos mensajes son parte de la simulación.

## Ejecutar una prueba concreta

Puedes filtrar por parte del nombre de la prueba con `-k`. Por ejemplo, para probar solo la paginación:

```powershell
python -m unittest discover -s tests -k fetch_respects -v
```

Y para probar la migración del estado de revisión:

```powershell
python -m unittest discover -s tests -k existing_database -v
```

## Qué no hacen estas pruebas

- No consultan GBIF en Internet: las respuestas y los errores se simulan.
- No leen ni modifican `data/tarea2.sqlite`: las bases de datos de prueba viven en memoria.
- No prueban manualmente cada interacción del menú; simulan las entradas necesarias para verificar el flujo de importación múltiple.

La prueba manual de la consulta real a GBIF se hace ejecutando la aplicación, opción 1, con conexión a Internet. Para probar únicamente la base y la lógica local, basta con ejecutar la suite automatizada.

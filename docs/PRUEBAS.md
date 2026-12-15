# Guia de pruebas

Esta guia explica la suite automatizada y el orden recomendado para ejecutarla.
En este repositorio hay 330 casos recogidos por pytest: 25 modulos con pruebas
ordinarias y casos generados por parametrizacion.

La mayoría de las pruebas usan fixtures independientes: SQLite en memoria,
motores temporales y HTTP simulado. Hay una excepción:
`test_url_especie_lince_472_mysql_y_exportado`, en `test_web_streamlit.py`,
consulta la base indicada por la configuración local (`DB_URL` o las variables
de conexión, que pueden venir de `.env`). `.env` contiene configuración, no
registros de prueba; los datos consultados residen en la base de datos. La
prueba no altera esa base: exporta el resultado a un SQLite temporal.

Esta excepción espera exactamente 472 ocurrencias de *Lynx pardinus* para
España y Portugal entre 2015 y 2025. Si la base configurada contiene otro
número —por ejemplo, 473—, pytest marca el caso como omitido (`SKIPPED`), no
como fallido. Si no puede conectarse a MySQL o no encuentra el esquema, también
lo omite. Por ello, la suite no es completamente independiente de la
configuración de base de datos local.

## Secuencia para ejecutar

No hay que ejecutar los modulos en varias fases ni repetir pruebas. La suite
completa es el punto de partida y la reproduccion exacta del proyecto en CI:

```powershell
uv sync --all-groups
uv run pytest -q
```

Si el entorno ya esta sincronizado:

```powershell
uv run pytest -q
```

El orden de recogida en pytest es el siguiente. Aunque la cantidad concreta
puede variar si se añaden parametros, hoy son 330 casos:

| Paso | Modulo | Casos | Comprueba |
|---:|---|---:|---|
| 1 | `test_calidad.py` | 8 | Calidad, issues, duplicados, GADM y filtros de gravedad |
| 2 | `test_construir_catalogo.py` | 21 | Construccion, conversion, cache, datos curados y CLI de catalogos |
| 3 | `test_consulta_gbif.py` | 2 | Fachada pandas y consultas sobre JSON crudo |
| 4 | `test_consultas.py` | 16 | Filtros, paginacion, conteos y listados |
| 5 | `test_cribado.py` | 12 | Proyecciones, catalogo, buffer, GBIF y cruce espacial |
| 6 | `test_cribado_ambito.py` | 39 | Ambitos normalizados y reglas territoriales |
| 7 | `test_cribado_cruce_territorial.py` | 23 | Prevalencia taxonomica y excepciones por territorio |
| 8 | `test_cribado_entrega2.py` | 9 | Shapefile, KML, GeoJSON, Excel, PDF y trazabilidad |
| 9 | `test_cribado_local.py` | 7 | Arranque, detencion y gestion de archivos locales |
| 10 | `test_diversidad.py` | 21 | Shannon, Simpson, Chao1, rarefaccion, cuadricula y diversidad |
| 11 | `test_enriquecimiento.py` | 15 | IUCN, nombres vernaculos, idiomas y recálculo |
| 12 | `test_espacial.py` | 4 | Celda ETRS-LAEA, cuadricula y extension EOO |
| 13 | `test_gbif_cliente_catalogo.py` | 4 | Resolucion taxonomica y coincidencias de catalogo |
| 14 | `test_gui_logica.py` | 12 | Filtros de GUI, tablas, cola y tareas |
| 15 | `test_informe_galeria.py` | 5 | Licencias de imagen, cache, citas e informes |
| 16 | `test_ingesta_avanzada.py` | 12 | DWCA/CSV, predicados, particion, pausas y retirados |
| 17 | `test_kpi_espacial.py` | 8 | Umbrales espaciales, generalizacion y mapas |
| 18 | `test_kpis.py` | 8 | Indicadores de volumen, territorio, evidencia y publicadores |
| 19 | `test_licencias.py` | 35 | Normalizacion, migracion, filtros comerciales y exportacion |
| 20 | `test_migraciones.py` | 3 | Aplicacion, simulacion y deteccion de migraciones |
| 21 | `test_motor.py` | 8 | Configuracion de motor, URLs y transacciones |
| 22 | `test_taxones_especie.py` | 8 | Species key, sinonimos, subespecies y reparacion taxonomica |
| 23 | `test_tendencias.py` | 16 | Theil-Sen, Mann-Kendall, esfuerzo y fenologia |
| 24 | `test_upsert.py` | 13 | Insercion idempotente, integridad y eliminacion |
| 25 | `test_web_streamlit.py` | 21 | Paginas Streamlit, filtros, cribado, migraciones, exportacion y una comprobacion de datos local |

El orden anterior refleja la recogida alfabética. Dentro de un mismo archivo se
ejecutan primero las funciones en el orden en que estan definidas. La suite
puede continuar aunque falle una prueba; pytest puede indicar varios fallos en
el mismo ejecutor.

## Qué hace cada módulo

### 1. Calidad

`test_el_upsert_guarda_los_codigos_separados_por_comas`;
`test_la_muestra_real_tambien_rellena_issues`;
`test_issues_por_codigo_gravedad_y_dataset`;
`test_duplicado_conserva_el_de_menos_incertidumbre_o_el_que_tiene_foto`;
`test_punto_lejano_y_punto_fuera_del_pais_sin_gadm`;
`test_el_mapa_pinta_los_atipicos_en_una_capa`;
`test_la_migracion_crea_la_columna_y_rellena_desde_el_json`;
`test_excluir_graves_entra_en_el_filtro_kpi`.

Estas pruebas comprueban que los datos crudos se normalizan, que los duplicados
conservan la evidencia adecuada y que GADM, mapas y filtros reconocen los
problemas de calidad.

### 2. Construcción de catálogos

`test_conversion_y_avisos_llegan_al_cribado`;
`test_inclusion_de_subespecies_no_incluye_las_invasoras`;
`test_conversion_normaliza_ambitos_y_advierte_desconocidos`;
`test_conversor_cli_directo_sin_pythonpath`;
`test_reglas_curadas_y_cambio_en_fila_del_excel`;
`test_gbif_y_cache_incluyen_invasoras_y_claves_compartidas`;
`test_error_de_red_no_se_guarda_en_cache`;
`test_error_antiguo_en_cache_se_consulta_de_nuevo`;
`test_correccion_y_categoria_curadas_conservan_trazabilidad`;
`test_categoria_curada_no_sobrescribe_categoria_existente`;
`test_correccion_por_nombre_exige_coincidencia_exacta`;
`test_datos_curados_invalidos_se_rechazan`;
`test_datos_curados_duplicados_se_rechazan`;
`test_conversor_conserva_cache_si_gbif_falla`;
`test_comparacion_incluye_especies_superiores_y_poblaciones`;
`test_comparacion_ignora_orden_y_detecta_ambito_presente`;
`test_cli_comparar_guarda_e_imprime_informe`;
`test_cli_comparar_catalogo_antiguo_sin_campos_opcionales`;
`test_cli_comparar_rechaza_entrada_invalida_y_rutas_solapadas`;
y casos adicionales de conversión, comparación y cache del módulo.

### 3. Consulta GBIF

Comprueba `test_cargar_ocurrencias_filtra_por_species_key_y_excluye_retirados`
y `test_consultar_campos_raw_json_usa_json_array_length_en_sqlite`: que la
fachada pandas filtre taxones y retirados y que JSON crudo se consulte usando
el dialecto SQLite correcto.

### 4. Consultas de base

Comprueba buscar por filtros, desplazamiento, conteo, listados, país, año,
fechas, comunidad, provincia, diferenciación lobo/perro, límites y filtros
combinados. Las funciones concretas son `test_buscar_por_cada_filtro`,
`test_buscar_con_offset`, `test_contar_coincide_con_la_busqueda`,
`test_listados`, `test_filtro_especie`, `test_filtro_un_pais`,
`test_filtro_varios_paises`, `test_filtro_un_anio`,
`test_filtro_intervalo_de_anios`, `test_filtro_intervalo_de_fechas`,
`test_filtro_comunidad`, `test_filtro_provincia`,
`test_filtro_lobo_frente_a_perro`, `test_filtro_limite`,
`test_filtro_combinado` y `test_resumenes_y_publicadores`.

### 5. Cribado principal

Las pruebas de `test_cribado.py` verifican buffers métricos en Canarias y
península, validación de catálogos, interpretación de geometrías y agujeros,
paginación y licencia de GBIF, distancias e incertidumbre, catálogos antiguos,
catálogos ampliados y resolución de género/familia. Sus funciones están
enumeradas por su nombre entre `test_buffer_es_metrico_en_canarias_y_peninsula`
y `test_consultar_gbif_conserva_genero_y_familia`.

### 6. Ámbito del cribado

Las pruebas de `test_cribado_ambito.py` cubren los nueve casos de
`test_normalizar_ambitos_reconocidos` a
`test_modelo_exportacion_conserva_ambitos_estructurados`. Comprueban que no se
inventen ambitos, que las regiones invalidas se rechacen y que los ambitos
estructurados no se apliquen automáticamente salvo cuando hay base suficiente.

### 7. Cruce territorial

Las 13 pruebas de `test_cribado_cruce_territorial.py` verifican coincidencia
por clave o nombre, invasoras por región, prevalencia de especie frente a
género/familia, excepciones, poblaciones, incertidumbre, inclusiones explicitas
y reglas superiores invalidas.

### 8. Exportaciones y entrega

Las pruebas de `test_cribado_entrega2.py` comprueban Shapefile con reproyección
segura, KML sin red, colecciones GeoJSON y CRS heredado, endpoints y atribucion
de Excel/PDF, trazabilidad, pendientes y conversion del cribado a exportaciones.

### 9. Ejecución local del cribado

Las pruebas de `test_cribado_local.py` verifican reutilizacion de procesos,
detencion aislada, conservación y limpieza de archivos, rechazo de archivos
invalidos y ausencia de inicio cuando falta el catalogo.

### 10. Diversidad

Las pruebas de `test_diversidad.py` validan Shannon/Pielou/Simpson, Chao1,
intervalos, semillas reproducibles, limites, migraciones, wolf/dog, unidades
espaciales, umbrales, graficos, incertidumbre e incidencias en celda de 4 y
10 km.

### 11. Enriquecimiento taxonómico

Las pruebas de `test_enriquecimiento.py` verifican categorias IUCN vacias o
desconocidas, preferencia de nombres, vernaculos, tildes, sinonimos, respuestas
IUCN vacias o 404, idiomas, recálculo cada 30 dias y migracion idempotente.

### 12. Operaciones espaciales

Las pruebas de `test_espacial.py` comprueban area de celdas de 10 km, coincidencia
con PyProj, conteo unico por celda y condicion minima de tres puntos no
colineales para calcular EOO.

### 13. Cliente GBIF y catálogo

Las pruebas de `test_gbif_cliente_catalogo.py` verifican la resolución de
especies por coordenadas, Taxon API v2, preservation of usageKey y rechazo de
claves o coincidencias ambiguas.

### 14. Logica de GUI

Las pruebas de `test_gui_logica.py` cubren lectura de cotas temporales,
exclusion mutua entre años y fechas, construccion de filtros GBIF, paises,
tope de tabla, indicadores, catalogo, orden/filtrado de tablas, advertencias,
etiquetas de conexion y cola de tareas cancelable.

### 15. Informes y galería

Las pruebas de `test_informe_galeria.py` verifican licencias incrustables,
cache sin segunda llamada de red, citas DOI/CSV, secciones sin diversidad y
informes de grupo con/exportacion sin DOI.

### 16. Ingesta avanzada

Las pruebas de `test_ingesta_avanzada.py` cubren predicado Download API,
lectura CSV/DWCA, species key, issues, GADM, organizaciones y publishers,
reimportacion sin perder campos, particion por meses y latitud, reanudacion,
limites globales y ocultacion de registros retirados.

### 17. KPI espacial

Las pruebas de `test_kpi_espacial.py` verifican el conteo unico de celdas y
exclusiones, umbrales propios de cada medida, peninsula/islas, recortes,
GeoJSON, capas conmutables, incertidumbre extrema y presencia del tema en la
tabla.

### 18. KPI generales

Las pruebas de `test_kpis.py` comparan volumen, territorio, evidencia,
publicadores y taxonomia con la muestra, y verifican una fila de indicador
para cada tema.

### 19. Licencias

Las pruebas de `test_licencias.py` comprueban normalizacion de licencias,
tratamiento de valores raros, migraciones, persistencia desde CSV/DWCA,
filtros comerciales, combinacion con otros filtros, publicadores, citas,
SQLite publicado y exclusion de fotos CC-BY-NC.

### 20. Migraciones

Las pruebas de `test_migraciones.py` verifican:

- una base nueva aplica todas las migraciones pendientes y la segunda pasada no
  modifica nada;
- el modo simulacion no anota cambios;
- el arranque detecta una base que necesita la migracion 001.

### 21. Motor de base de datos

Las pruebas de `test_motor.py` verifican inyeccion del motor, resolucion de
SQLite, construccion MySQL, URLs en memoria, escape de contraseñas y rollback
al cambiar de destino.

### 22. Taxones y species key

Las pruebas de `test_taxones_especie.py` cubren filtros por especie que incluyen
sinonimos/subespecies, exclusion de sinonimos en listados, upsert sin duplicar,
ficha minima, reparacion canonical, ranking lobo/perro y migracion 002
idempotente.

### 23. Tendencias y fenologia

Las pruebas de `test_tendencias.py` verifican Theil-Sen, Mann-Kendall con y sin
empates, estadistica circular, migraciones 005-007, peninsula frente a islas,
coordenadas faltantes, esfuerzo, series cortas, consulta con facets, cache,
registros sin mes y inclusion del tema en indicadores.

### 24. Upsert y borrado

Las pruebas de `test_upsert.py` verifican claves foraneas activas, no duplicacion,
columnas protegidas en taxones/organizaciones/datasets/ocurrencias, actualización
idempotente, claves externas desconocidas y eliminacion existente/inexistente.

### 25. Aplicación web Streamlit

Las pruebas de `test_web_streamlit.py` cargan y parametrizan las nueve paginas,
comprueban enlaces GBIF/fotografias, filtros por query params, inicio local del
cribado, faltantes de catálogo, bloqueo por migraciones pendientes, exportación
SQLite y propagacion de filtros entre bloques. También cubren especies, modo
comercial y URLs publicadas.

La prueba `test_url_especie_lince_472_mysql_y_exportado` es una excepción al
aislamiento: primero consulta la base configurada para la ejecución local y
espera exactamente 472 ocurrencias. Si encuentra 473 (u otro total), se omite;
no busca datos dentro de `.env`, que solo puede proporcionar la configuración
para conectarse a la base.

## Ejecución de una parte

Para empezar por una sola zona:

```powershell
uv run pytest -q tests/test_consulta_gbif.py
```

Para una prueba concreta:

```powershell
uv run pytest -q tests/test_consulta_gbif.py::test_cargar_ocurrencias_filtra_por_species_key_y_excluye_retirados
```

Para ver el orden exacto sin ejecutar las pruebas:

```powershell
uv run pytest --collect-only -q
```

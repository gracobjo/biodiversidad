> **v0.2.** CU-01 a CU-07 siguen siendo los cuadernos. CU-08 en adelante describen la aplicación actual (`app_tkinter.py`, `herramientas.*`). Ya no existen `interfaz_gbif.py`, `ingesta_gbif_sqlite.py`, `volcarEndpoints.py` ni `prueba_lectura_sqlite.py`.

# Casos de uso

Cada caso indica el requisito que cubre y el artefacto con el que se ejecuta. El detalle de requisitos está en [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md). Los diagramas están en [UML.md](./UML.md).

Actores: persona investigadora, persona analista, persona ingeniera de datos. La API de GBIF y MySQL son sistemas externos.

## Catálogo

| ID | Nombre | Actor | Requisito | Dónde |
|---|---|---|---|---|
| CU-01 | Explorar una especie en España | Investigadora | RF-01, RF-02, RF-06, RF-08 | cuaderno 01, mortalidad |
| CU-02 | Revisar mortalidad y evidencia | Analista | RF-08 | cuaderno 01, secciones de vitalidad y `dynamicProperties` |
| CU-03 | Separar lobo y perro | Investigadora | RF-06 | cuaderno 01, consultas de `src/`, filtro de la interfaz |
| CU-04 | Explorar el catálogo ibérico | Investigadora | RF-01, RF-04 | cuaderno 02; el 04 es el archivo |
| CU-05 | Acotar por altitud | Investigadora | RF-04 | cuaderno 03 |
| CU-06 | Comparar varias especies | Investigadora | RF-11 | `gbif_multiespecie_es_pt.ipynb` |
| CU-07 | Guardar el lote multi-especie | Ingeniera | RF-16 | `gbif_multiespecie_es_pt_sqlite_mysql.ipynb` |
| CU-08 | Crear y poblar la base local | Ingeniera | RF-12, RF-14 | `herramientas.crear_bd`, `migrar`, Traer datos o `herramientas.descargar` |
| CU-09 | Poblar MySQL | Ingeniera | RF-13, RF-14 | el mismo flujo, con `DB_URL` de MySQL |
| CU-10 | Analizar sin red | Analista | RF-15 | Consultar, Indicadores, `consultas_orm_mysql.ipynb` o `analisis_offline_gbif.ipynb` |
| CU-11 | Filtrar ocurrencias ya guardadas | Analista | RF-20 | pestaña Consultar |
| CU-12 | Exportar tabla y mapa | Investigadora | RF-09, RF-10, RF-19 | Consultar, o el informe de Indicadores |
| CU-13 | Validar calidad de la muestra | Analista | RF-05, RF-07 | cuadernos de exploración y diccionario de datos |
| CU-14 | Ver especies de varias clases | Investigadora | RF-21 | Traer datos de `app_tkinter.py` o `gbif_especies_por_clase_es_pt.ipynb` |
| CU-15 | Medir indicadores y la proporción | Analista | RF-22 | Indicadores, `herramientas.esfuerzo`, `src/kpi_*.py` |

## CU-01 Explorar una especie en España

**Disparador.** Hay que describir los registros recientes de una especie en España.

**Precondición.** Hay red y el entorno Python está activo.

**Flujo.**

1. Abre `notebooks/exploracion_01_canis_lupus_espana_mortalidad.ipynb`.
2. Revisa `ESPECIE_OBJETIVO`, el país y el rango de años.
3. Ejecuta las celdas. El cuaderno llama a `/v1/species/match` y pagina `/v1/occurrence/search`.
4. Lee el diagnóstico de filtros, la tabla normalizada y el mapa.

**Postcondición.** Existen `datos/registros_gbif_brutos.json`, el CSV y `salidas_gbif_multiespecie/mapa_avistamientos_gbif.html`.

**Alternativa.** Si GBIF no devuelve `usageKey`, se corrige el nombre científico y se repite el match.

## CU-03 Separar lobo y perro

**Disparador.** El taxón resuelto es *Canis lupus* y el análisis no puede mezclar perro doméstico.

**Flujo.**

1. Se parte del listado de CU-01, de CU-10 o de la interfaz.
2. Se filtra `specificEpithet = lupus` y se excluye `infraspecificEpithet = familiaris`.
3. En la interfaz, con las ocurrencias ya cargadas, se escribe `lupus` en `specific_epithet` y se pulsa Filtrar.
4. Los conteos y el mapa se leen sobre ese subconjunto.

**Postcondición.** El listado completo sigue disponible. Quitar filtro lo restaura.

## CU-06 Comparar varias especies

**Disparador.** Hay que ver en el mismo ámbito lince, lobo, oso y quebrantahuesos.

**Flujo.**

1. Abre `notebooks/gbif_multiespecie_es_pt.ipynb`.
2. Ajusta `ESPECIES_OBJETIVO`, `PAISES` y `MAX_REGISTROS_POR_ESPECIE_PAIS` si hace falta.
3. Ejecuta todas las celdas.
4. Abre el CSV maestro y `mapa_comparativo_multiespecie_es_pt.html`. Activa o desactiva la capa de cada especie.

**Postcondición.** En `salidas_gbif_multiespecie/` hay un CSV y un mapa por especie, el CSV maestro y el mapa comparativo. No hay base de datos nueva.

## CU-07 Guardar el lote multi-especie

**Disparador.** El mismo lote de CU-06 tiene que poder consultarse después en SQL.

**Flujo.**

1. Abre `notebooks/gbif_multiespecie_es_pt_sqlite_mysql.ipynb`.
2. Ejecuta hasta la sección 5. SQLite se crea solo en `salidas_gbif_multiespecie/biodiversidad_gbif.db`.
3. Para MySQL, rellena `.env` y pon `ACTIVAR_MYSQL = True` antes de esa sección.

**Postcondición.** La vista `vw_ocurrencias_completas` devuelve el lote. Esta base no sustituye a `datos/gbif_biodiversidad.sqlite`.

**Excepción.** Si MySQL no responde, el cuaderno deja SQLite escrito y registra el fallo de MySQL.

## CU-08 Crear y poblar la base local

**Disparador.** Hace falta la base que usan la ventana, los indicadores y el informe.

**Flujo.**

1. Copia `.env.example` a `.env` y deja `DB_URL` (por ejemplo `sqlite:///datos/gbif_biodiversidad.sqlite`, o una URL de MySQL).
2. `uv run python -m herramientas.crear_bd` crea las tablas. `uv run python -m herramientas.migrar` aplica las migraciones.
3. En Traer datos de GBIF (`uv run python app_tkinter.py`) o con `uv run python -m herramientas.descargar` se bajan especie, países y periodo. La ingesta escribe taxón, organizaciones, datasets y ocurrencias.

**Excepción.** Certificado autofirmado: `src/gbif_cliente.py` activa `truststore` antes de llamar a GBIF. Si el error vuelve, instala con `uv sync --system-certs`.

## CU-09 Poblar MySQL

**Precondición.** El servidor MySQL 8 está en marcha y `DB_URL` (o `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` y `DB_NAME`) apunta a esa base.

**Flujo.** El de CU-08. No hay una segunda ventana ni un botón Crear y Poblar aparte de Traer datos. `notebooks/ingesta_gbif_mysql.ipynb` llama al mismo servicio de ingesta.

**Excepción.** Si la conexión es rechazada, no se escribe nada.

## CU-10 Analizar sin red

**Precondición.** CU-08 ya cargó datos.

**Flujo.**

1. Abre Consultar o Indicadores, o `notebooks/consultas_orm_mysql.ipynb` / `notebooks/analisis_offline_gbif.ipynb`.
2. Pide el listado, el territorio, los indicadores o los campos de `raw_json`.
3. Esas lecturas no llaman a `api.gbif.org`. Generar el mapa o la galería sí puede pedir teselas o fotos.

## CU-11 Filtrar ocurrencias ya guardadas

**Precondición.** Hay ocurrencias en la base.

**Flujo.**

1. En Consultar rellena especie, país, Desde, Hasta, comunidad, provincia o localidad, y las casillas que interesen.
2. Pulsa Consultar. La tabla sale del año más reciente al más antiguo.
3. *Buscar en la tabla* recorta el texto ya cargado. Cambiar los filtros y pulsar Consultar vuelve a leer la base.

## CU-12 Exportar tabla y mapa

**Precondición.** Consultar ha mostrado filas. Para el mapa, esas filas tienen latitud y longitud.

**Flujo.**

1. *Exportar CSV* o *Exportar JSON* guarda el filtro visible.
2. *Ver mapa* abre un HTML de Folium.
3. En Indicadores, *Generar informe* escribe un HTML en `salidas_gbif_multiespecie/`. En Windows, el PDF se obtiene imprimiendo ese HTML desde el navegador (WeasyPrint suele faltar por GTK).

## CU-13 Validar calidad de la muestra

**Flujo.**

1. Compara filas descargadas con el `count` que anuncia GBIF.
2. Mide nulos de `stateProvince` frente a `comunidad_gadm`.
3. Cruza el epíteto con el nombre aceptado.
4. Revisa `coordinateUncertaintyInMeters` antes de interpretar un punto como localidad fina.
5. Consulta [diccionario_datos_gbif.md](./diccionario_datos_gbif.md) para el significado de cada campo.

## CU-14 Ver especies de varias clases

**Disparador.** El ranking global de GBIF solo muestra aves y hace falta ver también mamíferos, escamosos, anfibios, insectos y plantas.

**Precondición.** Hay red. El entorno virtual es la carpeta `.venv`. El cuaderno se ejecuta con el kernel **Python (biodiversidad)**, que usa ese intérprete. Si después se va a poblar o consultar la base, tiene que estar iniciada.

**Flujo.**

1. En Traer datos de GBIF pulsa *Cargar especies disponibles*, o abre `notebooks/gbif_especies_por_clase_es_pt.ipynb` y ejecuta las celdas. En Traer datos el listado usa los países y el periodo ya escritos.
2. La tabla muestra cinco especies por clase, con clase, familia y ocurrencias con coordenadas. Si una clase no responde, se omite y el listado sigue.
3. Pulsar una fila rellena el campo Especie de esa pestaña.
4. Descargar de GBIF, Consultar y el informe usan esa especie.

**Postcondición.** El cuaderno, al terminar, guarda `salidas_gbif_multiespecie/especies_por_clase_es_pt.csv`. No descarga ocurrencias.

## CU-15 Medir indicadores y la proporción

**Disparador.** Hay que saber cómo está repartida la base ya cargada, o si la proporción de una especie respecto a su clase cambia con los años.

**Precondición.** CU-08 ya cargó datos. Sirve SQLite y MySQL: manda `DB_URL`.

**Flujo.**

1. Abre `uv run python app_tkinter.py`. Las pestañas son Traer datos de GBIF, Consultar, Indicadores y Galería. *SALIR* cierra la ventana.
2. En Indicadores elige el tema, acota país, fechas, comunidad, provincia y familia, marca especies y pulsa Calcular. Si hay dos o más, la comparación abre la tabla y el gráfico. Contraer datos oculta la tabla.
3. Esas lecturas no llaman a `api.gbif.org`.

**Proporción en el informe.** El gráfico «Proporción especie / grupo de referencia» necesita el denominador de la clase. Sin él, el informe dibuja los registros por año y el título lo dice. Para la proporción, antes de *Generar informe*:

```powershell
uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES,PT
```

`--clase` es obligatorio. Sin `--desde` y `--hasta` se consultan los últimos 20 años. Luego hay que generar el informe otra vez: el HTML ya escrito no se actualiza solo. El informe explica bajo cada apartado qué significa cada variable.

**Alternativa.** `uv run python src/kpi_volumen.py` (y el mismo patrón para el resto de `src/kpi_*.py`) imprime el tema en la consola, sin gráfico. El flujo está en [documentacion_del_pipeline.md](./documentacion_del_pipeline.md).

**Lectura.** Un conteo de ocurrencias es esfuerzo de publicación. La suma de `individual_count` no es un censo. «Sin dato» entra en los porcentajes de vitalidad, sexo y fase vital.

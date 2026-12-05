> **v0.2.** CU-01 a CU-07 describen cuadernos; CU-08 a CU-15, la aplicación de escritorio y el pipeline. CU-16 a CU-22 documentan el cribado web. Ya no existen `interfaz_gbif.py`, `ingesta_gbif_sqlite.py`, `volcarEndpoints.py` ni `prueba_lectura_sqlite.py`.

# Casos de uso

Cada caso indica el requisito que cubre y el artefacto con el que se ejecuta. El detalle de requisitos está en [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md). Los diagramas están en [UML.md](./UML.md).

Actores: persona investigadora, persona analista, persona ingeniera de datos, persona consultora ambiental y responsable del catálogo legal. GBIF, Catastro, IGN y MySQL son sistemas externos.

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
| CU-16 | Preparar el catálogo legal | Responsable del catálogo | RF-C05, RNF-C04 | JSON externo, selección o `CRIBADO_CATALOGO` |
| CU-17 | Cribar una referencia catastral | Consultora | RF-C01, RF-C03 a RF-C06 | React, `POST /cribados`, Catastro y GBIF |
| CU-18 | Cribar un archivo vectorial | Consultora | RF-C01 a RF-C06 | React, `POST /cribados/archivo`, GBIF |
| CU-19 | Explorar el mapa y las especies | Consultora | RF-C07, RF-C08 | React y Leaflet |
| CU-20 | Exportar el cribado | Consultora | RF-C09, RF-C10 | `POST /exportar/excel`, `POST /exportar/pdf` |
| CU-21 | Arrancar el cribado desde Streamlit | Consultora | RF-C11, RNF-C06 | Selector JSON, procesos locales |
| CU-22 | Contrastar especies y actualizar el catálogo | Consultora y responsable del catálogo | RF-C13, RNF-C04 | TXT de nombres, fuentes oficiales, JSON revisado |

## CU-01 Explorar una especie en España

**Disparador.** Hay que describir los registros recientes de una especie en España.

**Precondición.** Hay red y el entorno Python está activo.

**Flujo.**

1. Abre `notebooks/exploracion_01_canis_lupus_espana_mortalidad.ipynb`.
2. Revisa la especie en la llamada a `obtener_taxon_key(...)` y los filtros de `filtros_combinados` (país, periodo, coordenadas).
3. Ejecuta las celdas. El cuaderno llama a `/v1/species/match` y pagina `/v1/occurrence/search`.
4. Lee el diagnóstico de filtros, la tabla normalizada y el mapa.

**Postcondición.** Existen `datos/registros_gbif_brutos.json`, `salidas_gbif_multiespecie/registros_biodiversidad_gbif.csv` y `salidas_gbif_multiespecie/mapa_avistamientos_gbif.html`.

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

**Excepción.** Certificado autofirmado: `src/gbif_cliente.py` activa `truststore` antes de llamar a GBIF. Si el error vuelve, comprueba que la CA de la red esté instalada y que se use el entorno del proyecto.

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

## CU-16 Preparar el catálogo legal

**Disparador.** Se va a poner en marcha el cribado ambiental.

**Precondición.** La persona responsable dispone de las fuentes y puede revisar la clasificación y los identificadores o nombres adecuados para el cruce.

**Flujo.**

1. Prepara un JSON UTF-8 con `version` y una lista `especies`, usa una de las instantáneas derivadas o genera una nueva con las tablas MITECO siguiendo la [guía de actualización](../datos/catalogos/README.md). Cada especie necesita `speciesKey` o `nombre_cientifico` y uno o varios `estatus`.
2. Usa los valores `EN_PELIGRO`, `VULNERABLE`, `LESRPE` o `INVASORA`.
3. Si utiliza el formato ampliado, revisa poblaciones, ámbitos, notas, taxones superiores y excepciones; comprueba las fuentes y los avisos antes de utilizarlo.
4. Selecciona el JSON al arrancar desde Streamlit (CU-21) o configura la ruta en `CRIBADO_CATALOGO` antes de iniciar la API. El esquema y el arranque están en [CRIBADO_MVP.md](./CRIBADO_MVP.md).

**Postcondición.** El cribado puede cargar ese catálogo y devuelve su versión.

**Excepciones y límites.** Si falta el archivo, la API responde 503; un catálogo inválido produce un error de validación. El proyecto no proporciona un catálogo oficial ni resuelve automáticamente sinónimos, subespecies o legislación autonómica. Las instantáneas no incluyen Directivas Hábitats o Aves ni CITES; los ámbitos desconocidos y categorías pendientes requieren revisión.

## CU-17 Cribar una referencia catastral

**Disparador.** Una consultora quiere revisar registros próximos a una parcela.

**Precondición.** CU-16 está completado; frontend y API están en marcha y hay acceso a Catastro y GBIF.

**Flujo.**

1. En el formulario selecciona **Referencia catastral** e introduce 14 o 20 caracteres, o rellena el campo con uno de los ejemplos. Elegir un ejemplo no ejecuta la consulta.
2. Elige radio de 1, 5 o 10 km y año desde; por defecto se incluyen el año actual y los 14 anteriores.
3. Pulsa **Analizar parcela**. El cliente envía `POST /cribados`; la API obtiene la parcela de Catastro, calcula el buffer y consulta GBIF.
4. El servicio filtra las citas por posición, incertidumbre, licencia y periodo, las cruza con el catálogo y devuelve la parcela, el buffer, las ocurrencias y `especies`.
5. El cliente presenta el resultado de CU-19.

**Postcondición.** El resultado queda en el cliente durante la sesión; no se guarda en la base de datos.

**Excepciones.** Una referencia inválida, una parcela no encontrada, fallos externos o una búsqueda que alcance el límite de paginación se notifican en lugar de presentar un cribado completo. Para territorios no cubiertos por la DGC puede utilizarse CU-18.

## CU-18 Cribar un archivo vectorial

**Disparador.** La consultora dispone de la geometría en un archivo o no puede usar el WFS de Catastro.

**Precondición.** CU-16 está completado; frontend y API están en marcha y hay acceso a GBIF.

**Flujo.**

1. Selecciona **Subir archivo** y elige `.geojson`, `.kml` o un `.zip` con un único shapefile y sus archivos `.shp`, `.shx`, `.dbf` y `.prj`.
2. Indica radio y año desde, y pulsa **Analizar parcela**. El cliente envía el archivo y los parámetros mediante `POST /cribados/archivo`.
3. La API valida y une las geometrías poligonales; para shapefile usa el CRS del `.prj` y reproyecta a EPSG:4326.
4. La API continúa con el cálculo y la consulta de CU-17, sin consultar Catastro.

**Postcondición.** El resultado queda en el cliente y puede explorarse y exportarse.

**Excepciones.** Se rechazan archivos vacíos o mayores de 20 MiB, ZIP no válidos o con rutas inseguras, shapefiles incompletos o sin CRS válido y geometrías incompatibles. Los límites completos están en RF-C02 y RNF-C02.

## CU-19 Explorar el mapa y las especies

**Precondición.** CU-17 o CU-18 ha devuelto un resultado.

**Flujo.**

1. Consulta los contadores de especies críticas, protegidas, invasoras, pendientes de revisión y generales.
2. Observa parcela y buffer en el mapa y selecciona la ortofoto PNOA o el mapa topográfico. Las citas se colorean por prioridad legal.
3. Si lo necesita, activa **Mostrar citas generales en el mapa**; están ocultas inicialmente.
4. Busca un nombre científico y ordena la tabla por distancia mínima. Abre **Detalles del catálogo** para revisar las coincidencias y sus condiciones. Cada punto visible permite abrir su registro GBIF.

**Postcondición.** Los filtros de visualización no modifican el resultado recibido ni limitan las exportaciones.

**Interpretación.** Los contadores son mutuamente excluyentes por prioridad; una especie puede tener estatus aplicados y pendientes a la vez. Sin estatus aplicado pero con coincidencias pendientes se muestra como «Pendientes de revisión»; «General» indica que no se ha encontrado ninguna coincidencia aplicada ni pendiente, no ausencia demostrada de protección. El resultado requiere revisión experta.

## CU-20 Exportar el cribado

**Precondición.** CU-17 o CU-18 ha devuelto un resultado.

**Flujo.**

1. Pulsa **Exportar Excel** o **Exportar PDF**; el cliente envía el resultado a la API.
2. El Excel incluye resumen por especie, detalle de citas, recuentos por `datasetKey` y hoja `Catalogo` con la versión y los metadatos disponibles. El PDF incluye los datos de parcela, las coincidencias aplicadas y pendientes, sus detalles disponibles, el aviso preliminar y la atribución.
3. Revisa las licencias y los datos de publicación antes de utilizar o publicar los resultados.

**Postcondición.** El navegador descarga el archivo; no se registra automáticamente ningún DOI ni conjunto derivado en GBIF.

**Excepciones y límites.** Los errores de exportación se muestran en el cliente. Las exportaciones reflejan el JSON enviado por el cliente, no una certificación. El PDF actual no incorpora el mapa; las citas sin nombre se contabilizan aparte y no figuran en las exportaciones.

## CU-21 Arrancar el cribado desde Streamlit

**Precondición.** Streamlit funciona en localhost con su base disponible y migrada; están instaladas las dependencias Python, Node.js y las dependencias del frontend.

**Flujo.**

1. En **Inicio**, selecciona un catálogo JSON revisado con **Browse files** y pulsa **Iniciar y abrir cribado**.
2. El gestor valida el archivo, guarda una copia temporal e inicia API y frontend en puertos libres. Abre el navegador o muestra un enlace alternativo.
3. La persona realiza el análisis y pulsa **Detener cribado** en Streamlit al terminar. Para cambiar el catálogo debe detenerlo y seleccionar el nuevo archivo.

**Alternativa.** Si no se selecciona un archivo y está configurada `CRIBADO_CATALOGO`, se usa esa ruta.

**Excepciones y límites.** Se informa de catálogo ausente o inválido y de fallos de arranque. El control está deshabilitado si Streamlit no escucha en localhost. Un cierre abrupto puede dejar procesos o archivos temporales.

## CU-22 Contrastar especies y actualizar el catálogo

**Precondición.** CU-17 o CU-18 ha devuelto especies con nombre. Puede emplearse un catálogo vacío solo para una prueba inicial.

**Flujo.**

1. En resultados, exporta el Excel y consulta los nombres en `Resumen_Especies` y la tabla del panel.
2. Pulsa **Descargar nombres (.txt)** para obtener los nombres únicos de todas las especies del resultado, también los ocultos por el filtro de la tabla.
3. Contrasta los taxones con las fuentes LESRPE/CEEA y de invasoras enlazadas, y revisa nombres aceptados, sinónimos, subespecies y ámbito legal.
4. La persona responsable prepara o actualiza el JSON conforme a CU-16. Detiene el cribado, selecciona el catálogo revisado y repite el análisis.

**Postcondición.** El TXT sirve de lista de trabajo, no es un catálogo legal ni una demostración de ausencia de protección.

**Alternativa.** Si no hay especies detectadas, se muestra un aviso y la descarga de nombres queda deshabilitada.

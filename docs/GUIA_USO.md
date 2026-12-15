# Guía de uso — biodiversidad v0.2.0

30 nov 2026 · @josea

Guía práctica de la aplicación. El detalle técnico (cuadernos, diccionario, UML, pipeline) sigue en el resto de `docs/`. El [MANUAL_USUARIO.md](./MANUAL_USUARIO.md) es el manual general (requisitos, casos de uso, diagramas y flujo JSON→CSV de los cuadernos); **para el manejo del día a día de la app, usa este documento**.

## 1. Qué es la v0.2.0 y qué se ha hecho

La versión 0.1 era un script que descargaba unos cientos de registros de GBIF, los guardaba en MySQL y sacaba unos gráficos. La 0.2.0 convierte eso en una pequeña plataforma: una base de datos portátil, ingesta masiva desde GBIF, indicadores de calidad, ecología, territorio y tendencias, y dos interfaces (una ventana de escritorio en Tkinter y una web en Streamlit). Incluye pruebas automáticas y migraciones de base de datos.

| Área | Fase | Qué se añadió |
| --- | --- | --- |
| Base de datos | 1 y 1b | ORM con SQLAlchemy 2 y repositorio único. Funciona con SQLite (por defecto) o MySQL cambiando `DB_URL`. Se corrigió la pérdida de registros que no tenían `taxon_key` y se separan bien lobo y perro. |
| Pruebas y estructura | 2 | Suite de pruebas, configuración en `.env`, migraciones idempotentes con `herramientas/migrar.py`. |
| Calidad del dato | 3 | Issues de GBIF, duplicados entre datasets, valores atípicos, especies domésticas y registros retirados. |
| Taxonomía | 4 | Nombres comunes, categoría UICN (lince VU, conejo EN…) y enriquecimiento de taxones. |
| Ecología | 5 | Riqueza, Shannon, Pielou, Simpson y Chao1 con intervalo del 95 %, curvas de acumulación y umbrales mínimos. |
| Territorio | 6 | Cuadrícula EEA de 10 km (EPSG:3035), EOO y AOO, filtros de incertidumbre por medida y aviso de coordenadas generalizadas. |
| Tendencias | 7 | Corrección por esfuerzo de muestreo, Theil-Sen y Mann-Kendall, solo península, exclusión de datasets y fenología circular. |
| Ingesta masiva | 8 | Partición por año y franjas de latitud para superar el tope de 100 000, ingesta incremental, historial y Download API con DOI. |
| Multimedia e informes | 9 | Galería de fotos (miniaturas Thumbor de GBIF), informe HTML con cita y publicadores. |
| Web | 10 | Aplicación Streamlit de solo lectura, filtros en la URL y exportación a SQLite para publicarla. |
| Limpieza | final | README y auditoría corregidos (293 lobos y 307 perros), CHANGELOG, versión 0.2.0 y release con los materiales. |

## 2. Antes de empezar

Todo se hace desde la carpeta del proyecto (`C:\Users\chuwi\Documents\biodiversidad`) en PowerShell.

1. Instala las dependencias (la primera vez o cuando cambie `pyproject.toml`).
   `uv sync` crea `.venv` si aún no existe; activarlo es opcional al usar
   `uv run`:

   ```powershell
   uv sync
   # Opcional:
   .venv\Scripts\Activate.ps1
   ```

   Sin uv, el equivalente es `pip install -e .` con el entorno activado. En los comandos de esta guía, si no usas uv, quita `uv run` y deja el resto (`python app_tkinter.py`).

2. Revisa el `.env`. Copia `.env.example` a `.env` si no lo tienes. Lo importante es `DB_URL`, que dice qué base de datos se usa:

   ```env
   # SQLite (un archivo, no hace falta servidor)
   DB_URL=sqlite:///datos/gbif_biodiversidad.sqlite

   # o MySQL
   DB_URL=mysql+mysqlconnector://root:CONTRASEÑA@localhost:3306/gbif_biodiversidad?charset=utf8mb4
   ```

   Para descargas grandes con la Download API hacen falta `GBIF_USER`, `GBIF_PASSWORD` y `GBIF_EMAIL` (el usuario es el **nombre de usuario** de GBIF, no el correo). Las credenciales van solo en `.env`, que está en `.gitignore`; nunca en `.env.example` ni en el código. El zip se lee en memoria y no se guarda en el disco: los registros quedan en la base y el DOI, en la fila de esa ingesta.

3. Prepara la base de datos. Si es nueva, crea las tablas; en cualquier caso aplica las migraciones pendientes (se puede repetir sin riesgo, la segunda vez no hace nada):

   ```powershell
   uv run python -m herramientas.crear_bd   # solo con una base vacía
   uv run python -m herramientas.migrar
   ```

4. Comprueba que todo está bien (opcional): ejecuta `uv run pytest -q`. Casi
   todas las pruebas usan servicios simulados y bases temporales. Una prueba
   de Streamlit consulta la base configurada localmente y se omite si no
   contiene exactamente 472 registros de lince; `.env` puede configurar la
   conexión, pero no contiene los datos de prueba. Consulta [la guía de
   pruebas](./PRUEBAS.md) para más detalles.

Si la ventana o la web te dicen que hay migraciones pendientes, la solución es siempre el paso 3.

## 3. La ventana Tkinter (escritorio)

Es la aplicación completa: la única que descarga datos de GBIF y escribe en la base.

```powershell
uv run python app_tkinter.py
```

Arriba se ve a qué base está conectada (sin la contraseña) y cuántas ocurrencias y datasets tiene. *Actualizar conteos* vuelve a consultar los totales de taxones, organizaciones, datasets y ocurrencias, y recarga los catálogos de especies, países y territorios usados por los filtros; no descarga ni modifica ocurrencias. *SALIR*, justo a su derecha, cierra la ventana. Mientras *Actualizar conteos* trabaja, muestra el estado de actualización y, al terminar, la hora del último refresco. Si falla, avisa del error. Las descargas corren en segundo plano, así que la ventana no se congela y se pueden cancelar. Hay cuatro pestañas.

### Traer datos de GBIF

Para llenar la base.

- **Especie o grupo:** un nombre científico (`Lynx pardinus`) o un grupo entero: clase (`Mammalia`), orden o familia (`Corvidae`).
- **Países:** códigos de dos letras separados por comas (`ES,PT`). *Buscar país* encuentra el código escribiendo el nombre.
- **Fechas o años** y, si quieres, comunidad (GADM, por ejemplo Galicia).
- *Cargar especies disponibles* lista especies de cada clase para esos países y fechas; pulsar una fila rellena la especie.
- *Descargar de GBIF:* antes de bajar nada te enseña el total que anuncia GBIF y cuántos se van a traer (el máximo es `DESCARGA_MAX`, 20 000 por defecto).
- *Historial de ingestas* muestra cada descarga; desde ahí *Repetir* la vuelve a lanzar y *Repetir solo lo nuevo* trae solo lo que GBIF ha cambiado desde la última vez.

### Consultar

Para ver los registros uno a uno.

- Filtros: especie, país, fechas (**Desde** / **Hasta**), **comunidad**, **provincia** (GADM, cascada al elegir comunidad) y **localidad** (campo `locality` de GBIF: eliges de la lista o escribes un trozo del nombre).
- Casillas: *Excluir perro doméstico*, *Solo amenazadas*, *Excluir problemas graves*, *Excluir duplicados probables*, domésticas, retirados y *Solo uso comercial (CC0 y CC BY)*. Esa última viene desmarcada. Si se marca, desaparecen los registros CC BY-NC, con otra licencia o sin licencia conocida, y el contador dice cuántos ha quitado.
- *Máximo en tabla* limita cuántas filas se muestran (por defecto 200); el total del filtro aparece aunque no quepan todas.
- Pulsa *Consultar*. La tabla sale ordenada del año más reciente al más antiguo; pulsar una cabecera cambia el orden. *Buscar en la tabla* filtra el texto ya cargado sin volver a la base.
- Al elegir una fila aparece su ficha a la derecha, con los problemas de calidad traducidos y su gravedad. *Abrir ficha en GBIF* abre el navegador.
- *Ver mapa* genera un mapa HTML y lo abre: puntos agrupados, y capas que se encienden y apagan (mapa de calor, polígono del EOO, celdas de 10 km, riqueza, coordenadas atípicas en naranja).
- *Exportar CSV* / *Exportar JSON* guardan lo filtrado visible.
- *Resumen por comunidad* abre el desglose territorial rápido.

### Indicadores

Para los números y gráficos. Eliges un tema a la izquierda, los filtros (territorio con comunidad y provincia, taxonomía, exclusiones…), y se dibuja una tabla con su gráfico. Los temas son:

| Tema | Qué responde |
| --- | --- |
| Volumen | Cuántos registros hay y cómo crecen por año. |
| Territorio | Dónde: por comunidad, provincia y municipio. |
| Cobertura de campos | Qué campos vienen rellenos (incertidumbre, fecha, sexo…). |
| Evidencia y estado | Observación humana, espécimen, foto, animales muertos. |
| Taxonomía | Especies y categoría UICN global. |
| Calidad del registro / Problemas de calidad | Issues de GBIF por código, gravedad y dataset. |
| Quién publica | Datasets y organizaciones que aportan los datos. |
| Diversidad | Riqueza, Chao1 con intervalo, Shannon, Pielou y Simpson por comunidad o celda. |
| Espacial | EOO, AOO y celdas de 10 km, con referencia al criterio B de la UICN. |
| Tendencias y fenología | Serie anual. Si ya corriste `herramientas.esfuerzo`, también la proporción respecto a la clase; si no, el gráfico muestra los registros por año. Theil-Sen, Mann-Kendall y meses de actividad. |

En Diversidad, el gráfico muestra la riqueza observada de hasta ocho comunidades incluso cuando no se cumplen los mínimos para calcular Chao1; en ese caso indica «Chao1 no calculado». Si tampoco se pueden calcular curvas de acumulación, el panel lo indica como datos insuficientes.

En **Riqueza y Chao1**, el eje horizontal cuenta especies: las barras verdes (*S observada*) son las especies distintas registradas y las doradas (*Chao1*) estiman cuántas podría haber, incluidas las no detectadas. Los bigotes de Chao1 muestran su intervalo de confianza del 95 %. El estimador usa cuántas localidades distintas (día y coordenadas redondeadas) aportan las especies raras; por eso no equivale a contar individuos. Si no se alcanza el mínimo de 50 registros y 3 especies, se conserva la riqueza observada, pero Chao1 no se calcula.

En **Curvas de acumulación**, el eje horizontal es el número de registros y el vertical, las especies distintas acumuladas. La línea es la media de 50 órdenes aleatorios de los registros y la banda sombreada, su intervalo del 95 %. Una curva que se aplana indica que, en esos datos, añadir registros aporta pocas especies nuevas; no demuestra que estén registradas todas las especies del territorio.

En los filtros, los campos quedan agrupados por territorio, familia y fechas. En la lista de especies puedes usar *Seleccionar todas* para comparar toda la familia o *Limpiar selección* para volver a incluirla completa automáticamente; el contador indica cuántas están marcadas. Para comparar solo algunas, marca sus casillas.

Casillas útiles: *Separar lobo y perro* (parte *Canis lupus* por el epíteto), *Excluir especies domésticas* (marcada por defecto en Diversidad), periodos A y B para comparar. *Contraer datos* esconde la tabla para ver solo el gráfico. Abajo hay dos botones:

- *Exportar cuadrícula:* un GeoJSON de las celdas de 10 km para abrir en QGIS.
- *Generar informe:* un HTML único con resumen, calidad, mapa, espacial, tendencias, publicadores, fotos y la cita de los datos. Bajo cada sección hay una nota de qué significa cada variable. Para PDF, ábrelo en el navegador e imprime a PDF. La proporción del informe solo sale si antes ejecutaste `herramientas.esfuerzo` para esa clase y esos países; si no, ese gráfico es la serie de registros por año.

### Galería

Miniaturas de las fotos de los registros, con los mismos filtros de calidad que Consultar (especie, país, comunidad, fechas y casillas). Pulsa *Cargar fotos*; las imágenes se guardan en `datos/cache_imagenes/`, así que la segunda vez van más rápido. Cada foto muestra su licencia y autor.

## 4. Herramientas de consola

Todo lo que hace la ventana se puede hacer también desde PowerShell, útil para descargas largas o para repetirlas. Todas se lanzan con `uv run python -m herramientas.<nombre>` y aceptan `--help`.

| Herramienta | Para qué | Ejemplo |
| --- | --- | --- |
| `crear_bd` | Crea las tablas en una base vacía. | `uv run python -m herramientas.crear_bd` |
| `migrar` | Aplica las migraciones pendientes. | `uv run python -m herramientas.migrar` |
| `descargar` | Descarga normal (hasta `DESCARGA_MAX`). | `…descargar --especie "Lynx pardinus" --paises ES,PT --desde 2015 --hasta 2025` |
| `ingestar` | Descarga masiva: parte por año o latitud, incremental o Download API. | `…ingestar --especie Mammalia --paises ES --desde 2024 --hasta 2024 --solo-estimar` |
| `eliminar_ocurrencia` | Elimina una ocurrencia de la base local por su clave GBIF. | `…eliminar_ocurrencia --clave 123456789 --si` |
| `esfuerzo` | Guarda el esfuerzo de muestreo de una clase. Hace falta **antes** de generar un informe si quieres la proporción, no la serie bruta. `--clase` es obligatorio. | `…esfuerzo --clase Mammalia --paises ES,PT --desde 2015 --hasta 2025` |
| `informe` | Genera el informe HTML. | `…informe --especie "Lynx pardinus" --paises ES,PT --desde 2015 --hasta 2025 --comparar 2015-2019,2020-2025` |
| `enriquecer_taxones` | Pide a GBIF nombres comunes y categoría UICN de las especies guardadas. | `…enriquecer_taxones` |
| `reparar_taxones` | Rellena fichas de taxón que falten (`--simular` para ver sin escribir). | `…reparar_taxones --simular` |
| `comprobar_retirados` | Marca registros que GBIF ya ha retirado. | `…comprobar_retirados --ingesta 12 --simular` |
| `exportar_sqlite` | Saca un recorte en SQLite para publicar la web. | ver la sección 6 |

`eliminar_ocurrencia` solo borra la copia local, nunca el registro de GBIF. Sin `--si`, solicita confirmación interactiva antes de borrar.

Opciones de `ingestar` que conviene conocer:

- `--solo-estimar` dice cuántas peticiones hará y no descarga nada. Úsalo siempre antes de una descarga grande.
- `--incremental` o `--interpretado-desde 2026-09-01` traen solo lo nuevo o modificado.
- `--download-api` pide a GBIF un archivo completo con DOI (necesita `GBIF_USER` y `GBIF_PASSWORD`). Es la opción buena para más de 100 000 registros, y el DOI sirve para citar los datos.
- `--forzar-particion latitud` parte por franjas de latitud cuando un solo año pasa de 100 000.
- `--reanudar <id>` continúa una ingesta cancelada.

Los indicadores también tienen versión de consola, sin gráfico, en `src/kpi_*.py` (por ejemplo `uv run python src/kpi_espacial.py --help`, que con `--geojson` guarda la cuadrícula).

## 5. La versión web en Streamlit

El cuadro de mando consulta la misma base que la ventana Tkinter y no modifica sus datos. Desde Inicio también puede arrancarse, opcionalmente, el cribado ambiental independiente, que consulta servicios externos.

### Arrancarla en tu ordenador

```powershell
.venv\Scripts\Activate.ps1
uv run streamlit run app_web.py --server.address 127.0.0.1
```

Se abre sola en el navegador, en `http://localhost:8501`. Si no se abre, copia esa dirección. Para pararla, vuelve a PowerShell y pulsa Ctrl+C.

Usa la base que diga `DB_URL` en tu `.env` (la misma que la ventana). Si existe `.streamlit/secrets.toml` con un `DB_URL`, ese manda sobre el `.env`. Si faltan migraciones, la página lo dice y se detiene: ejecuta `uv run python -m herramientas.migrar` y recarga.

Para iniciar el cribado desde **Inicio**, instala primero sus dependencias
(`uv sync` y `npm ci` dentro de `frontend/`), selecciona un catálogo legal
JSON con **Browse files** y pulsa **Iniciar y abrir cribado**. Si el navegador no se abre,
usa el enlace mostrado. **Detener cribado** cierra los procesos iniciados
por Streamlit. Esta opción solo está disponible con Streamlit en localhost.
El catálogo vacío solo sirve para pruebas y no identifica especies protegidas.
El detalle técnico está en [CRIBADO_MVP.md](./CRIBADO_MVP.md) y la guía
paso a paso, con la integración con GBIF, en
[GUIA_CRIBADO_GBIF.md](./GUIA_CRIBADO_GBIF.md).

### Usar el cribado ambiental

1. Prepara un catálogo JSON revisado o selecciona una de las
   [instantáneas derivadas de tablas MITECO](../datos/catalogos/README.md),
   después de revisar sus avisos. Para comprobar la aplicación sin una
   clasificación legal, puedes guardar en un archivo UTF-8 de prueba
   `{"version":"prueba","especies":[]}` y seleccionarlo en **Inicio**. No lo
   uses como catálogo normativo.
2. En la aplicación de cribado, introduce una referencia catastral de 14 o 20
   caracteres o pulsa una de las referencias de ejemplo. También puedes
   seleccionar un GeoJSON, KML o ZIP de shapefile con SHP, SHX, DBF y PRJ.
3. Elige radio de 1, 5 o 10 km y año desde, y pulsa **Analizar parcela**.
   Las citas proceden de una consulta nueva a GBIF, no de la base del cuadro
   de mando; la referencia se usa para obtener la geometría del Catastro.
4. Explora la parcela, su buffer y los puntos; cambia entre ortofoto y mapa
   topográfico desde las capas del mapa. Los contadores son de especies y la
   tabla muestra el número de citas y la distancia mínima. Activa **Mostrar
   citas generales en el mapa** para ver citas sin coincidencia en el catálogo;
   con un catálogo vacío todas aparecerán como generales. Consulta
   **Detalles del catálogo** y las coincidencias pendientes de revisión:
   estas no se incorporan al estatus aplicado.
5. Pulsa **Exportar Excel** para guardar especies, detalle y atribución GBIF,
   o **Exportar PDF** para el informe preliminar. **Descargar nombres (.txt)**
   genera una lista de todos los nombres científicos detectados, incluso si
   la tabla está filtrada. Si no hay especies, el botón está deshabilitado.
6. Contrasta los nombres con las fuentes oficiales enlazadas en el panel y
   prepara el JSON con los estatus verificados. En Streamlit, detén el cribado,
   selecciona el nuevo catálogo, inícialo otra vez y repite el análisis.

El catálogo clasifica especies, no referencias catastrales. Una cita dentro del
radio puede estar fuera de la parcela: la distancia es cero cuando el punto
está en su interior o borde. Las coordenadas tienen incertidumbre y las citas
no prueban presencia actual. La ausencia de coincidencias legales no prueba
ausencia de protección; el resultado requiere revisión experta.
Las instantáneas no incluyen Directivas Hábitats o Aves, CITES ni catálogos
autonómicos; omiten subespecies por defecto y dejan sin incorporar las
categorías pendientes de curación. Los ámbitos no reconocidos requieren
revisión y no se filtran automáticamente.

### Las páginas

En la barra lateral izquierda están los filtros y la lista de páginas. **Desde** y **Hasta** aceptan un año (`2015`) o una fecha (`2015-03-01`). La provincia se elige después de la comunidad. **Excluir retirados** viene marcada. **Solo uso comercial (CC0 y CC BY)** viene desmarcada; si se marca, el enlace lleva `comercial=1`. En un móvil la barra empieza cerrada.

| Página | Qué enseña |
| --- | --- |
| Inicio | Cifras del filtro y de la base; arranque local del cribado ambiental. |
| Resumen | Cifras principales del filtro: registros, especies, años, comunidades. |
| Consultar | Tabla de registros paginada, con enlaces a las fichas de GBIF y a las imágenes disponibles, y descarga en CSV. |
| Mapa | El mismo mapa de la ventana: puntos, calor, EOO y celdas. |
| Indicadores | Los temas de la pestaña Indicadores, con tabla y gráfico. |
| Galería | Fotos de los registros con licencia y autor. |
| Informe | Genera y descarga el informe HTML. |
| Ingestas | Historial de descargas, con su DOI y la cita cuando la hay. |

### Compartir una vista concreta

Los filtros se guardan en la dirección de la página. Si filtras por lince en España y Portugal de 2015 a 2025, la URL queda parecida a `http://localhost:8501/Mapa?especie=Lynx+pardinus&pais=ES,PT&desde=2015&hasta=2025`. Copiando esa URL se vuelve exactamente a esa vista (en local solo te sirve a ti; para otras personas hay que publicarla, sección 6).

La primera carga tarda unos segundos porque calcula el catálogo; después queda en caché y va rápida.

## 6. Publicar la web en Streamlit Community Cloud

Community Cloud no puede ver tu MySQL local, así que se publica un recorte en SQLite con solo los datos que quieras enseñar.

1. Genera el recorte. Cada bloque de `--especie` o `--grupo` lleva sus propios países, comunidad y fechas, por orden:

   ```powershell
   uv run python -m herramientas.exportar_sqlite `
     --especie "Lynx pardinus" --paises ES,PT --desde 2015 --hasta 2025 `
     --grupo Mammalia --paises ES --comunidad Galicia --desde 2024 --hasta 2024 `
     --salida datos/publicacion.sqlite
   ```

   Al terminar dice cuántos registros y taxones lleva y cuánto pesa.

2. Pruébalo en local antes de subirlo: pon `DB_URL=sqlite:///datos/publicacion.sqlite` en `.streamlit/secrets.toml` y arranca `uv run streamlit run app_web.py`. Al acabar, borra o comenta esa línea para volver a tu base normal.

3. El archivo está ignorado por Git. Si decides publicar el recorte en el
   repositorio y pesa unos 50 MB o menos, revisa antes que sus datos se puedan
   compartir y añádelo explícitamente con `git add -f datos/publicacion.sqlite`.
   Si pesa más, usa Git LFS o un adjunto de una release; en este último caso
   debes preparar su descarga antes del arranque, pues la app no lo hace sola.

4. En [share.streamlit.io](https://share.streamlit.io): New app → repositorio `gracobjo/biodiversidad`, rama `main`, archivo `app_web.py`.

5. En Settings → Secrets escribe:

   ```toml
   DB_URL = "sqlite:///datos/publicacion.sqlite"
   ```

6. Deploy. Obtendrás una dirección `…streamlit.app` que puedes compartir, con los filtros en la URL igual que en local. El panel no modifica los datos, pero esa URL no impone permisos de solo lectura en SQLite; si los necesitas, configúralos en el sistema de archivos. No uses `?mode=ro` como garantía.

Nunca subas `.env` ni `.streamlit/secrets.toml`: los dos están en `.gitignore` y así deben seguir.

## 7. Recorrido de ejemplo: el lince ibérico

Unos veinte minutos para ver casi todo de principio a fin.

1. **Descarga.** En Tkinter, pestaña *Traer datos de GBIF*: especie `Lynx pardinus`, países `ES,PT`, de 2015 a 2025. Pulsa *Descargar de GBIF*, mira el total anunciado y confirma.
2. **Esfuerzo** (para que las tendencias tengan con qué compararse), en PowerShell:

   ```powershell
   uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES,PT --desde 2015 --hasta 2025
   ```

3. **Mira los registros.** Pestaña *Consultar*, mismo filtro; opcionalmente acota provincia o localidad. Marca *Excluir problemas graves* y *Excluir duplicados probables*. Elige una fila y lee su ficha; luego *Ver mapa* y enciende las capas de calor y de celdas.
4. **Indicadores.** Tema *Espacial*: verás el EOO y el AOO y cuántos registros se han quitado por coordenadas generalizadas (iNaturalist difumina el lince a unos 28 km por ser especie sensible). Tema *Tendencias y fenología*: si el paso 2 terminó bien, la serie es la proporción respecto a Mammalia; si no, verás los registros por año. Prueba los periodos A 2015–2019 y B 2020–2025.
5. **Fotos.** Pestaña *Galería* → *Cargar fotos*.
6. **Informe.** En Indicadores, *Generar informe*; se abre un HTML con todo lo anterior y la forma de citar los datos.
7. **Web.** `uv run streamlit run app_web.py`, elige el lince en la barra lateral y recorre Resumen, Mapa e Indicadores. Copia la URL: lleva el filtro dentro.

## 8. Cómo leer los resultados y sus avisos

Los datos de GBIF son registros de presencia, no censos. La aplicación lo recuerda con avisos; conviene saber qué significan.

- **«No fiable» / descarga cortada:** la última descarga de esa especie trajo menos registros de los que anunciaba GBIF (por el tope de `DESCARGA_MAX`). Repítela con `ingestar` o con la Download API.
- **«Datos insuficientes»:** la comunidad o celda no llega al mínimo (50 registros y 3 especies por defecto; 20 y 3 por celda). Se enseña su riqueza, pero no los índices.
- **«Riqueza sobre las especies descargadas»:** si solo has bajado unas especies sueltas, la diversidad cuenta esas, no todas las del territorio. Para riqueza real, descarga la clase o la familia entera.
- **Categoría UICN:** es la global, no la del Catálogo Español de Especies Amenazadas. El conejo sale EN a escala mundial aunque aquí sea abundante.
- **EOO y AOO:** son una aproximación con datos de presencia, no una evaluación oficial. Si el filtro mezcla península e islas, el EOO incluye mar.
- **Coordenadas generalizadas:** registros que el publicador difumina a propósito por ser especie sensible. Se quitan de las medidas espaciales y la tabla dice cuántos.
- **Tendencias:** hacen falta al menos 6 años cerrados. El año en curso queda fuera y los dos últimos pueden estar incompletos por el retraso con que llegan los datos a GBIF. Sin esfuerzo de referencia, el gráfico es la serie bruta (registros por año) y el título lo dice. La proporción especie / grupo de referencia aparece en el informe generado **después** de `herramientas.esfuerzo --clase …`. Un informe ya escrito no cambia solo.
- **Lobo y perro:** *Canis lupus* incluye al perro en GBIF. Usa *Separar lobo y perro* / *Excluir perro doméstico*; en la muestra inicial de 600 registros, 307 eran perros (51,2 %).
- **Domésticas:** en Diversidad se excluyen por defecto (persona, gato, vaca, oveja, cabra, caballo, asno, cerdo y perro). El jabalí se queda.

Si usas los datos fuera de la aplicación, cítalos: la página Ingestas y el informe dan el texto con el DOI cuando lo hay.

## 9. Problemas frecuentes

| Síntoma | Solución |
| --- | --- |
| La ventana o la web avisan de migraciones pendientes | `uv run python -m herramientas.migrar` y vuelve a abrir. |
| «Sin conexión» arriba en la ventana | Revisa `DB_URL` en `.env`; si es MySQL, que el servidor esté arrancado. |
| `streamlit` no se reconoce | Activa antes el entorno (`.venv\Scripts\Activate.ps1`) o usa `uv run streamlit run app_web.py`. |
| El puerto 8501 está ocupado | Ya hay otra web abierta: ciérrala con Ctrl+C o arranca con `--server.port 8502`. |
| 401 en la Download API | `GBIF_USER` debe ser el nombre de usuario, no el correo. Pruébalo con `curl.exe -i --user usuario:contraseña https://api.gbif.org/v1/user/login`. |
| GBIF anuncia más de 100 000 registros | Usa `ingestar` con `--solo-estimar` para ver el plan y después `--download-api`. |
| Error de certificados al llamar a GBIF | `src/gbif_cliente.py` usa `truststore`; comprueba que la CA de la red esté instalada y que se use el entorno del proyecto. |
| El informe no sale en PDF | Es normal en Windows (falta GTK para WeasyPrint): abre el HTML en el navegador e imprime a PDF. |
| El gráfico de proporción está vacío o entre 0 y 1 | Falta el esfuerzo, o el informe es anterior al arreglo. Ejecuta `uv run python -m herramientas.esfuerzo --clase Mammalia --paises ES,PT` y genera el informe otra vez. Sin `--clase` el script no arranca. |
| `herramientas.esfuerzo` pide `--clase` | Indica la clase del grupo, por ejemplo `--clase Mammalia`. El país por defecto es solo `ES`; para el mismo ámbito del informe añade `--paises ES,PT`. |
| Las fotos tardan | La primera vez se descargan; después salen de `datos/cache_imagenes/`. |
| Faltan nombres comunes o categoría UICN | `uv run python -m herramientas.enriquecer_taxones`. |
| La ventana Tkinter no responde al abrir | Espera a que termine el refresco en segundo plano, o comprueba que no falten migraciones. |

Para más detalle: [readme.md](../README.md), [MANUAL_USUARIO.md](./MANUAL_USUARIO.md), [INICIO_RAPIDO.md](./INICIO_RAPIDO.md) y [CHANGELOG.md](../CHANGELOG.md). Algunas etiquetas de la interfaz pueden variar ligeramente respecto a esta guía.

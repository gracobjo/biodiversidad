# Cribado ambiental preliminar

Para una explicación paso a paso y detallada de la integración con GBIF,
consulta [GUIA_CRIBADO_GBIF.md](./GUIA_CRIBADO_GBIF.md).

## Arquitectura propuesta

FastAPI expone el núcleo GIS y las exportaciones; el cliente React/Vite usa
Leaflet y las capas PNOA y topográfica del IGN. Shapely y PyProj realizan las
operaciones espaciales, PyShp lee shapefiles, openpyxl genera Excel y ReportLab
genera PDF. PyShp evita depender de una instalación local de GDAL.

```text
src/cribado/
  api.py           API HTTP
  archivos.py      Carga de GeoJSON, KML y shapefile
  servicio.py      Catastro, proyección, GBIF y cruce
  exportacion.py   Excel y PDF
frontend/          Aplicación React/Vite y Leaflet
tests/
  test_cribado.py, test_cribado_entrega2.py
```

## Catálogo legal

El usuario debe crear y revisar un JSON UTF-8 y seleccionarlo en Streamlit o
configurar su ruta en `CRIBADO_CATALOGO`. Puede utilizarse el JSON generado a
partir de las tablas MITECO, si está disponible y ha sido revisado; su presencia
no acredita vigencia ni carácter oficial. No se infiere el estatus de IUCN.
Esquema mínimo retrocompatible, con entradas ilustrativas **no normativas**:

```json
{
  "version": "2026-01-01",
  "especies": [
    {
      "speciesKey": 123,
      "nombre_cientifico": "Ejemplo especie",
      "estatus": ["EN_PELIGRO", "LESRPE"]
    }
  ]
}
```

Los valores admisibles son `EN_PELIGRO`, `VULNERABLE`, `LESRPE`, `INVASORA`.
Se busca primero `speciesKey` y después el nombre exacto de especie, sin
autoría. Son necesarios identificadores GBIF aceptados y nombres y sinónimos
verificados. Una coincidencia ausente **no demuestra ausencia de protección**.
El catálogo ampliado puede añadir `poblaciones`, `ambito_invasora`, `nota`,
`origen` y `taxon_id_mite` a cada especie y una lista `taxones_superiores`
con rango `genero` o `familia`, nombre, estatus, ámbito, texto original y nota.
También puede incluir fuente, fecha, normas y aviso en la raíz.

Las categorías de especies con poblaciones indicadas y las invasoras con
ámbito indicado se muestran como **pendientes de revisión** para la categoría
correspondiente; una nota de especie deja todas sus categorías pendientes.
El servicio no interpreta automáticamente esas condiciones ni determina la
provincia o el municipio de la parcela. Las coincidencias por género o familia
GBIF son siempre pendientes, incluso sin excepción explícita: hay que
comprobar taxonomía, ámbito y excepciones. El campo `estatus_pendiente` no se
incorpora a `estatus_legal`; si no hay estatus aplicado, la prioridad visual es
`revision`. Cuando hay ambos, la prioridad corresponde al estatus aplicado y
se muestran también los pendientes. Un mismo estatus puede figurar en ambas
listas si procede de coincidencias distintas. Si faltan género o familia en
GBIF, se avisa de que no se han podido comprobar todos los taxones superiores.

Las coincidencias, sus motivos y los datos disponibles del catálogo se
devuelven en `coincidencias_legales`, por cita y en el resumen de especie;
para un catálogo ampliado, este último reúne las coincidencias de todas sus citas.
Los metadatos de fuente se devuelven en `catalogo_metadata`. El catálogo mínimo
anterior conserva su clasificación original, basada en la primera cita de cada
especie. No se han resuelto automáticamente subespecies,
diferencias autonómicas, sinónimos ni vigencia de las normas; todo el resultado
es preliminar y requiere revisión experta.

### Cómo preparar el catálogo para los avistamientos

El catálogo clasifica **taxones**, no parcelas ni observaciones. Para prepararlo:

1. Consulta la [relación oficial LESRPE/CEEA del MITECO](https://www.miteco.gob.es/es/biodiversidad/temas/conservacion-de-especies/especies-proteccion-especial/ce-proteccion-listado-situacion.html),
   que ofrece un Excel de taxones, y el [Catálogo Español de Especies Exóticas Invasoras](https://www.miteco.gob.es/es/biodiversidad/temas/conservacion-de-especies/especies-exoticas-invasoras/ce-eei-catalogo.html).
   Comprueba siempre los anexos y las modificaciones vigentes del BOE y la
   normativa autonómica aplicable.
2. Normaliza los nombres con las [listas patrón del MITECO](https://www.miteco.gob.es/es/biodiversidad/servicios/banco-datos-naturaleza/informacion-disponible/bdn_listas_patron.html)
   y contrástalos con el [buscador de especies de GBIF](https://www.gbif.org/species/search).
   Revisa sinónimos, subespecies, poblaciones y ámbito territorial; no asignes
   automáticamente una categoría a todos los registros de un taxón superior.
3. Crea el JSON con el nombre aceptado y, si está verificado, `speciesKey` de
   GBIF, y añade los valores de `estatus` correspondientes. Documenta por
   separado las fuentes, fecha de consulta y revisión experta. El ejemplo de
   arriba ilustra el formato, no es una clasificación real.

Como punto de partida práctico, analiza una parcela con el catálogo de prueba
y exporta Excel: la hoja de especies indica nombres y citas a contrastar con
esas fuentes oficiales. También puedes descargar una lista de nombres en TXT,
independiente del filtro de la tabla. Un catálogo limitado a esas especies **no es completo**
para otras parcelas. Un catálogo vacío clasifica todas las citas como generales,
pero no significa que estén desprotegidas.

### Relación entre parcela y citas

La referencia catastral identifica una parcela, no una especie. El servicio
obtiene su polígono del Catastro, calcula el radio solicitado y consulta GBIF.
Conserva las coordenadas dentro del área de estudio y calcula la distancia de
cada punto al polígono original (cero si está dentro o en el borde). Después
cruza el taxón por `speciesKey` o nombre con el JSON legal. La relación es
espacial: un registro en el radio no implica que esté dentro de la parcela ni
prueba presencia actual. La incertidumbre de coordenadas y las limitaciones
del catálogo requieren revisión experta.

## Ejecución

### Desde Streamlit

El botón de inicio está en la página **Inicio** del cuadro de mando. Primero
instala las dependencias Python (`uv sync`) y del frontend (`npm ci` dentro de
`frontend/`). Después inicia Streamlit en la misma máquina y solo en localhost:

```powershell
uv run streamlit run app_web.py --server.address 127.0.0.1
```

En **Inicio**, pulsa **Browse files** y selecciona el catálogo JSON de tu equipo;
después pulsa **Iniciar y abrir cribado**. Si no seleccionas un archivo, se
utiliza el catálogo configurado en `CRIBADO_CATALOGO`, si existe. El archivo
seleccionado se copia temporalmente y se elimina al detener el cribado; para
usar una versión modificada, detén el cribado y vuelve a seleccionarla.
Se iniciarán FastAPI y Vite en puertos locales libres; el navegador
se abrirá automáticamente, o podrás usar el enlace que aparece en la página.
La base de datos configurada para Streamlit debe existir y estar migrada.

El botón **Detener cribado** detiene únicamente los servicios iniciados desde
esa instancia de Streamlit. Al cerrar Streamlit normalmente también se
detienen; si se cierra de forma abrupta, los procesos podrían permanecer
activos. El arranque está deshabilitado cuando Streamlit escucha en otras
direcciones: está pensado para uso local, no para despliegues compartidos.
El catálogo vacío de prueba no identifica especies protegidas ni invasoras.
En la pantalla de cribado hay referencias catastrales de ejemplo seleccionables.
Para ver sus citas con un catálogo vacío, ejecuta el análisis y activa
**Mostrar citas generales en el mapa**. Los resultados dependen de GBIF y Catastro
y pueden cambiar o no estar disponibles.

### Uso y exportaciones

1. Selecciona una referencia o archivo, el radio y el año inicial; pulsa
   **Analizar parcela**. Elegir un ejemplo solo rellena el formulario.
2. Revisa el mapa y la tabla, incluidos los detalles del catálogo y los casos
   pendientes. Los contadores agrupan **especies** por prioridad;
   el número de citas se indica por separado. Busca por nombre u ordena por
   distancia sin cambiar el resultado ni las exportaciones.
3. **Exportar Excel** descarga `cribado.xlsx`: `Resumen_Especies` contiene
   nombre, estatus aplicado y pendiente, coincidencias, citas, distancia, último
   año e incertidumbre mínima;
   `Registros_Detalle`, coordenadas, fecha, licencia y datos de trazabilidad
   disponibles; `Atribucion_GBIF`, recuentos por dataset. Si el catálogo incluye
   metadatos, la hoja `Catalogo` conserva fuente, normas, aviso y versión.
4. **Descargar nombres (.txt)** genera en el navegador
   `especies_detectadas.txt`, con un nombre científico único por línea,
   ordenados alfabéticamente e independientes del filtro de la tabla. No se
   ofrece la descarga si no hay especies. La lista no es un catálogo legal.
5. **Exportar PDF** descarga `cribado.pdf` con datos de parcela, coincidencias
   legales y pendientes, sus ámbitos y notas disponibles, aviso preliminar y
   atribución. No incluye mapa.
   Contrasta los nombres con las fuentes oficiales indicadas arriba, prepara
   el catálogo revisado y repite el análisis con él.

### Arranque manual

```powershell
uv sync
$env:CRIBADO_CATALOGO = 'C:\ruta\catalogo.json'
uv run uvicorn cribado.api:app --app-dir src --host 127.0.0.1 --port 8000
```

En otra terminal, desde la raíz:

```powershell
cd frontend
npm ci
npm run dev
```

Abrir la URL que muestra Vite. El proxy de desarrollo envía `/api` a
`http://127.0.0.1:8000`; puede modificarse con `API_PROXY_TARGET`. Para
producción debe configurarse un proxy inverso de mismo origen que elimine
el prefijo `/api` antes de enviar peticiones a FastAPI.

Enviar un `POST /cribados` con exactamente uno de `referencia_catastral` o
`geojson`, y `radio_m` igual a 1000, 5000 o 10000. `periodo_anios` es opcional,
15 por defecto. GeoJSON debe ser una geometría Polygon/MultiPolygon o Feature
en EPSG:4326. Para referencias de 20 caracteres se consulta la parcela de sus
primeros 14; la DGC no cubre todos los territorios forales.

Alternativamente, `POST /cribados/archivo` recibe multipart con `archivo`,
`radio_m` y `periodo_anios`. Admite GeoJSON EPSG:4326, KML con polígonos y ZIP
con un único conjunto `.shp`, `.shx`, `.dbf` y `.prj` válido. Los polígonos
de un archivo se unen en una sola área de estudio; no se admiten geometrías
no poligonales, KML con enlaces remotos ni GeoJSON con CRS heredado. El límite
es 20 MiB por archivo, 100 MiB descomprimidos y 10.000 geometrías. El CRS del
shapefile se lee obligatoriamente del `.prj` y se reproyecta a EPSG:4326.

`POST /exportar/excel` y `POST /exportar/pdf` reciben el resultado JSON de
`POST /cribados` o `POST /cribados/archivo`. Los archivos reflejan ese JSON,
que procede del cliente y no constituye una certificación verificable. Los
recuentos por dataset se calculan sobre las citas efectivamente exportadas;
las citas sin identificador se señalan como `SIN DATASETKEY`. El detalle del
Excel conserva licencia, datos disponibles de publicación y titular de
derechos. El PDF no incluye captura del mapa.

La respuesta contiene parcela, buffer y ocurrencias GeoJSON, resumen de
especies y metadatos de cálculo. La distancia es cero para puntos interiores.
El periodo incluye el año actual y los 14 anteriores por defecto; se excluyen
registros con incertidumbre ausente o superior a 1000 m. Se consultan CC0 1.0
y CC BY 4.0 por separado y se verifica la licencia individual. El límite de
100.000 resultados por consulta provoca un error explícito, no una descarga
truncada. No se garantiza el objetivo de 30 segundos: depende de servicios y
volúmenes externos. Para uso profesional son necesarios controles de acceso,
límites, observabilidad, gestión de grandes descargas y revisión legal.

La API de búsqueda no genera DOI de descarga; para publicar el resultado hay
que conservar datasetKey y recuentos y registrar un conjunto derivado en GBIF.

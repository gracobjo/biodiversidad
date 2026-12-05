# Guía de cribado ambiental y conexión con GBIF

Esta guía explica cómo analizar una parcela, descargar las especies
detectadas y entender de dónde vienen los datos y las categorías mostradas.
Para detalles de la API local y formatos admitidos, consulta también
[CRIBADO_MVP.md](./CRIBADO_MVP.md).

> **Importante:** es un cribado preliminar, no una evaluación legal ni una
> certificación de presencia o ausencia. Las coincidencias, los ámbitos y las
> excepciones deben contrastarse con el BOE, la normativa autonómica aplicable
> y una persona experta. Que no aparezca una especie o una coincidencia legal
> no demuestra que no exista o no esté protegida.

## 1. Qué hace el cribado

Con una referencia catastral o un archivo de polígonos, la aplicación:

1. Obtiene o lee la geometría de la parcela.
2. Construye un área alrededor de sus límites, con el radio elegido.
3. Consulta en línea a GBIF las citas situadas en esa zona y en los años
   seleccionados, aplicando los filtros descritos más abajo.
4. Compara los nombres y claves taxonómicas de esas citas con el catálogo
   legal JSON seleccionado.
5. Muestra mapa, contadores y tabla; permite descargar Excel, PDF y una lista
   de nombres en TXT.

Una **cita** o **registro** es una ocurrencia publicada a través de GBIF; una
misma especie puede tener muchas citas. El catálogo legal clasifica taxones,
no referencias catastrales. El área de búsqueda incluye el interior de la
parcela y una franja alrededor de su borde: no es un círculo alrededor del
centroide.

## 2. Antes de empezar

Se necesita el proyecto instalado, acceso a Internet, Node.js y un catálogo
legal JSON revisado. La opción de arranque desde Streamlit funciona en el
mismo equipo y en localhost; el cuadro de mando necesita su base de datos
configurada, creada y migrada. La consulta de cribado no busca citas en esa
base: consulta GBIF directamente.

Si todavía faltan las dependencias, desde la raíz del proyecto:

```powershell
uv sync
Set-Location frontend
npm ci
Set-Location ..
```

Inicia el cuadro de mando:

```powershell
uv run streamlit run app_web.py --server.address 127.0.0.1
```

El repositorio incluye la instantánea
`datos\catalogos\catalogo_legal_2026-12-05.json` y su CSV de revisión.
También se incluye una instantánea con resolución GBIF y sus avisos:
`datos\catalogos\catalogo_legal_2026-12-05_gbif.json`.
Ambas deben seleccionarse expresamente; no se instalan ni se actualizan
automáticamente. Son derivaciones de tablas, **no una garantía de vigencia
o de validez jurídica**. Cada CSV recoge avisos que deben revisarse, pero el
motor no lo usa durante el análisis. La [documentación del catálogo](../datos/catalogos/README.md)
detalla fuentes, omisiones, discrepancias y regeneración.

## 3. Arrancar y seleccionar el catálogo

1. En Streamlit, abre la página **Inicio**.
2. En la sección de cribado, pulsa **Browse files** y selecciona el JSON legal.
   Si no seleccionas ninguno, se usa `CRIBADO_CATALOGO` si está configurado.
3. Pulsa **Iniciar y abrir cribado**. Si no se abre otra pestaña, usa el
   enlace que muestra Streamlit.
4. Conserva Streamlit y los servicios iniciados mientras trabajas. Para cambiar
   el catálogo, pulsa **Detener cribado**, selecciona el archivo actualizado,
   vuelve a iniciar y repite el análisis. El catálogo seleccionado se copia
   temporalmente: modificar el archivo original no actualiza la copia activa.

Un catálogo vacío de prueba, como `{"version":"prueba","especies":[]}`, permite
comprobar la interfaz, pero no identifica protección ni especies invasoras.
No lo uses para sacar conclusiones legales.

## 4. Analizar una parcela

En la página **Cribado ambiental**:

1. En **Origen de la parcela**, elige una de estas opciones:
   - **Referencia catastral:** escribe 14 o 20 caracteres alfanuméricos. Para
     una referencia de 20 se consultan los primeros 14. Los botones de ejemplo
     solo rellenan el formulario; todavía hay que pulsar **Analizar parcela**.
   - **Subir archivo:** selecciona GeoJSON, KML o un ZIP con un único conjunto
     shapefile que incluya `.shp`, `.shx`, `.dbf` y `.prj`. El GeoJSON debe
     estar en EPSG:4326; el shapefile se reproyecta usando su `.prj`. Las
     geometrías deben ser polígonos válidos y se unen en una sola área.
2. Elige un **Radio**: 1, 5 o 10 km. Se mide desde la parcela, no desde cada
   punto ni desde su centro.
3. Elige **Año desde**. La búsqueda incluye ese año y el actual; el valor
   inicial abarca 15 años naturales, incluido el año actual. Se admiten hasta
   100 años.
4. Pulsa **Analizar parcela** y espera. El tiempo depende de Catastro, GBIF,
   la red y el volumen de citas.

Para Catastro se necesita conexión y una respuesta con una parcela compatible;
no todos los territorios forales están cubiertos por ese servicio. Para
archivos, el límite de subida es 20 MiB. Los formatos y restricciones se
detallan en [CRIBADO_MVP.md](./CRIBADO_MVP.md).

## 5. Qué ocurre exactamente con GBIF

### 5.1. La consulta de citas

Cada vez que pulsas **Analizar parcela**, el servidor de cribado hace una
consulta nueva a la API pública de búsqueda de ocurrencias de GBIF:
[`GET /v1/occurrence/search`](https://api.gbif.org/v1/occurrence/search).
No consulta únicamente las especies incluidas en el catálogo: solicita citas
para la zona y después las cruza con el JSON. No necesita usuario ni
contraseña de GBIF para esta búsqueda.

La aplicación envía, entre otros, estos filtros:

| Parámetro | Valor enviado | Consecuencia |
| --- | --- | --- |
| `country` | `ES` | Se solicitan registros atribuidos a España; una cita sin ese país puede quedar fuera aunque sus coordenadas estén cerca. |
| `hasCoordinate` | `true` | Se solicitan citas con coordenadas. |
| `hasGeospatialIssue` | `false` | Se excluyen citas que GBIF marque con problemas geoespaciales. |
| `coordinateUncertaintyInMeters` | `0,1000` | Se solicita incertidumbre entre 0 y 1.000 metros. |
| `year` | Año inicial, año actual | Incluye ambos extremos. |
| `geometry` | Rectángulo que envuelve el área de búsqueda, en WKT | GBIF devuelve candidatos para ese rectángulo; la aplicación aplica después el filtro geométrico preciso. |
| `license` | `CC0_1_0` o `CC_BY_4_0` | Se hace una búsqueda separada para cada una de esas dos licencias. No se incluyen las demás. |
| `limit` y `offset` | 300 y desplazamiento de página | Los resultados se leen página a página. |

El área enviada a GBIF es el rectángulo que envuelve el buffer de la parcela.
Esto significa que sus límites aproximados se comunican a GBIF; la referencia
catastral se envía al servicio de Catastro, no como filtro de GBIF. Las capas
de fondo del mapa se solicitan al IGN.

### 5.2. Filtros locales y distancia

Al recibir las páginas, el servicio vuelve a comprobar cada cita:

- Longitud, latitud e incertidumbre deben ser números finitos; la
  incertidumbre debe estar entre 0 y 1.000 m, inclusive. Se descartan valores
  ausentes, inválidos o fuera de ese intervalo.
- El año debe estar en el periodo elegido. Se comprueba que la licencia del
  registro corresponda exactamente a la licencia de la búsqueda.
- El punto debe estar dentro del buffer real o en su borde: se descartan los
  candidatos que solo estaban dentro del rectángulo enviado a GBIF.
- Se reúnen las citas por su identificador de ocurrencia `key`, evitando
  repetir la misma clave. Si falta esa clave en una cita aceptada, se informa
  de un error en vez de continuar con un resultado incompleto.
- Si una cita aceptada no tiene `species` ni `scientificName`, se cuenta como
  registro sin nombre y no se incorpora al mapa ni al resumen de especies.

Para medir en metros, el servicio proyecta la parcela a una zona UTM calculada
a partir de su centroide; usa ETRS89 para península y Baleares y WGS84 para
Canarias. Calcula la distancia desde la coordenada de cada cita hasta la
geometría original de la parcela: **0 m** significa que el punto está dentro
o en el borde. Una distancia positiva puede seguir estando dentro del radio
de búsqueda. La incertidumbre de la coordenada no se resta de esa distancia:
la posición real podría diferir del punto mostrado.

### 5.3. Qué campos usa

| Campo de GBIF | Uso en el cribado |
| --- | --- |
| `key` | Identifica la cita, evita repetir esa clave y permite abrir su ficha en GBIF. |
| `speciesKey` | Clave de especie usada primero para buscar la entrada legal y, si existe, agrupar las citas. |
| `species` | Nombre de especie preferido para mostrar y para el cruce por nombre cuando no hay coincidencia por clave. |
| `scientificName` | Alternativa si falta `species`; puede incluir autoría y no coincidir con un binomio del catálogo. |
| `genus`, `family` | Si están disponibles, se comparan con los géneros y familias del catálogo ampliado. Su falta se señala cuando ese rango es necesario. |
| `decimalLongitude`, `decimalLatitude` | Posición, filtro espacial, mapa y distancia. |
| `coordinateUncertaintyInMeters` | Filtro de calidad y resumen de incertidumbre. |
| `year`, `eventDate` | Periodo y fecha de observación disponible. |
| `license`, `datasetKey` | Comprobación de licencia y atribución del conjunto de datos. |
| `vernacularName`, `class` | Nombre común y grupo del resumen cuando GBIF los proporciona. |

El servicio conserva los campos `genus` y `family` si llegan en la respuesta;
no puede garantizar que estén presentes. Un punto del mapa permite abrir
**Ver registro GBIF** para consultar la ficha de esa ocurrencia.

### 5.4. Límites y condiciones de uso

- La búsqueda pagina por licencia. Si alcanza el límite de paginación de
  100.000 resultados en una de las búsquedas antes de terminar, devuelve un
  error explícito; no presenta una descarga truncada como completa.
- La sesión reintenta fallos transitorios de las peticiones GET, pero GBIF,
  la red o Catastro pueden no responder. Repetir un análisis puede producir
  resultados distintos porque las fuentes cambian.
- La API de **búsqueda** usada aquí no crea un DOI de descarga de GBIF. Para
  publicar o citar resultados, revisa las condiciones de cada registro y
  conjunto, conserva las atribuciones y considera registrar un
  [conjunto derivado de GBIF](https://www.gbif.org/derived-dataset).
  `datasetKey` identifica el conjunto, no sustituye por sí solo a una cita.
- GBIF reúne datos aportados por múltiples publicadores, con cobertura y
  esfuerzo de muestreo desiguales. Los registros no son un censo: pueden
  faltar especies, existir errores o corresponder a observaciones antiguas.
  Los filtros de licencia, país, fechas y calidad también dejan citas fuera.

## 6. Cómo se cruza GBIF con el catálogo legal

El catálogo seleccionado es un JSON local. Para cada cita con nombre:

1. Si GBIF devuelve `speciesKey`, se busca primero esa clave en el catálogo.
2. Si no hay coincidencia por clave, se busca el nombre `species` o, en su
   defecto, `scientificName`. La comparación elimina espacios al principio y
   al final y no distingue mayúsculas de minúsculas, pero no resuelve
   automáticamente sinónimos, autorías ni diferencias taxonómicas.
3. En el catálogo generado, si hay entrada de especie esta prevalece; en caso
   contrario, `genus` y `family` se comparan con los taxones superiores y sus
   inclusiones y excepciones explícitas.
4. El ámbito o la población pueden aplicar o dejar fuera una categoría según
   la región aproximada de la cita. Un ámbito desconocido, una nota, una
   subespecie o una regla que requiere revisión dejan la categoría pendiente.
   Si ninguna población encaja se conserva la unión de estatus pendientes.

Cada cita lleva una región calculada por caja geográfica o `null`. Las cajas
incluyen mar y territorios vecinos y no son límites administrativos. Si la
incertidumbre de coordenadas alcanza el borde de una caja, la condición queda
pendiente. No se determina la provincia, el municipio ni la isla: comprueba
siempre el ámbito real, la taxonomía y el BOE con una persona experta.
Los catálogos anteriores sin `modo_cruce` mantienen su comportamiento: las
coincidencias superiores y los ámbitos quedan pendientes, y pueden aparecer
junto a una entrada de especie.

La instantánea sin GBIF tiene las `speciesKey` vacías (`null`); la instantánea
con GBIF contiene claves para la mayoría de sus especies. Si no hay clave
aplicable, la coincidencia depende del nombre. No se consultan claves
taxonómicas nuevas durante el análisis. El conversor
`herramientas\construir_catalogo.py` puede consultar `species/match` con
`--gbif` al generar un catálogo; requiere red y sus coincidencias y avisos
necesitan revisión. Esa consulta **no es** la búsqueda de ocurrencias del
análisis. Consulta las opciones y advertencias en la
[documentación del catálogo](../datos/catalogos/README.md) y evita
sobrescribir archivos existentes.

Las instantáneas no incluyen Directivas Hábitats o Aves, CITES ni catálogos
autonómicos. Los ámbitos no reconocidos y las coincidencias dudosas quedan
pendientes; las subespecies se omiten por defecto al generar el catálogo.
Las filas sin categoría tampoco se incorporan sin curación humana. Una
ausencia de coincidencia no implica ausencia de protección.

Las categorías que el catálogo permite son `EN_PELIGRO`, `VULNERABLE`,
`LESRPE` e `INVASORA`. No se convierten automáticamente categorías globales
UICN de GBIF en categorías legales españolas. Una coincidencia directa o
«estatus aplicado» sigue siendo preliminar, no una conclusión jurídica.

### 6.1. Fuente complementaria: IDECyL (Castilla y León)

La ficha de IDECyL
[`SPAGOBCYLMNADTSPSAAE`](https://idecyl.jcyl.es/geonetwork/srv/spa/catalog.search#/metadata/SPAGOBCYLMNADTSPSAAE)
(ámbito de aplicación de planes de especies protegidas) se considera una
**fuente complementaria y meramente informativa**. No forma parte del cálculo
de prioridad ni del catálogo legal, y la aplicación no la consulta hoy.

- Servicio WFS: `https://idecyl.jcyl.es/geoserver/florafauna/wfs`, capa
  `florafauna:especies_prot_cyl_ambito_aplicacion_vw`, GeoJSON
  (`outputFormat=application/json`).
- Geometría MultiPolygon en EPSG:25830; unas 34 entidades, solo Castilla y León.
- Campos útiles: `n_especie` (nombre vernáculo), `n_espacio`, `d_tipplan`,
  `n_figura`, `n_norm_reg`, `url_info`, `m_sup_ha`, `f_actualiz`.
- Uso previsto: consulta manual de contexto territorial. Los datos pueden ser
  antiguos (p. ej. 2006) y la licencia no está confirmada; una coincidencia no
  cambia la prioridad ni equivale a una conclusión jurídica.

## 7. Interpretar mapa y tabla

Los contadores agrupan **especies** por prioridad; el número de citas se
muestra por separado. La prioridad usa únicamente los estatus aplicados:

| Indicador | Criterio |
| --- | --- |
| Críticas | Tiene `EN_PELIGRO` o `VULNERABLE` aplicado. |
| Protegidas | Si no es crítica, tiene `LESRPE` aplicado. |
| Invasoras | Si no es crítica ni protegida, tiene `INVASORA` aplicado. |
| Pendientes de revisión | No tiene estatus aplicado, pero sí alguna coincidencia pendiente. |
| General | No tiene estatus aplicado ni coincidencia pendiente. |

Una especie puede tener a la vez estatus aplicado y otro pendiente: el
contador usa la prioridad del aplicado y la tabla muestra también el
pendiente. En el catálogo ampliado, el resumen reúne coincidencias de todas
las citas agrupadas bajo la misma especie; un punto concreto puede tener
menos información que el resumen. Con un catálogo mínimo antiguo se
conserva el comportamiento anterior del resumen.

En el mapa se ven por defecto las citas no generales. Activa **Mostrar citas
generales en el mapa** para añadir las generales; esta casilla no cambia la
tabla ni las exportaciones. Si el catálogo está vacío, todas serán generales.
Abre un punto para ver su nombre, estatus, distancia y enlace a GBIF.

La tabla señala los géneros o familias consultados y los estatus descartados
por ámbito. Abre **Detalles del catálogo** para consultar el estado de cada
coincidencia, sus motivos, ámbitos, poblaciones, notas y texto original
disponibles. El buscador filtra solo las filas visibles, y la cabecera
**Distancia** cambia su orden. Ninguno modifica el análisis ni la descarga.

## 8. Descargar y revisar los resultados

### Lista de nombres en TXT

1. Tras completar el análisis, desplázate hacia abajo **dentro del panel
   izquierdo**. Debajo de las instrucciones y avisos, antes de **Especies
   detectadas**, está **Descargar nombres (.txt)**.
2. Pulsa el botón para guardar `especies_detectadas.txt` desde el navegador.
   Si no hay especies detectadas, aparece deshabilitado.
3. El archivo contiene los nombres científicos del resumen, uno por línea,
   sin nombres textuales idénticos repetidos y ordenados alfabéticamente.
   Incluye también los nombres que la búsqueda de la tabla oculta.

El TXT se construye con el resultado ya cargado en el navegador; pulsar el
botón no vuelve a consultar GBIF. Es una lista de nombres para revisar, **no
es un catálogo legal**, no incluye citas, coordenadas ni licencias y no se
sube automáticamente a GBIF.

### Excel y PDF

- **Exportar Excel** guarda `cribado.xlsx`. `Resumen_Especies` incluye citas,
  distancia, estatus aplicado y pendiente, coincidencias y avisos, además de
  vías consultadas, regiones aproximadas y estatus fuera de ámbito;
  `Registros_Detalle` incluye coordenadas, fecha, licencia, enlace a la ficha
  GBIF y trazabilidad disponible; `Atribucion_GBIF` cuenta registros por
  `datasetKey`. La hoja `Catalogo` recoge la versión y los metadatos disponibles
  de fecha, fuente, normas y aviso.
- **Exportar PDF** guarda `cribado.pdf` con datos de parcela, coincidencias
  aplicadas y pendientes, detalles disponibles, aviso preliminar y atribución.
  El pie muestra la versión y la fecha disponible del catálogo. No contiene
  captura del mapa.

Excel y PDF usan el resultado ya obtenido, sin volver a consultar GBIF; el
navegador lo envía a la API local de exportación. Los documentos reflejan ese
JSON y no constituyen una certificación verificable. Conserva el Excel junto
con el catálogo y su versión, y contrasta las coincidencias con las fuentes
oficiales [LESRPE/CEEA del MITECO](https://www.miteco.gob.es/es/biodiversidad/temas/conservacion-de-especies/especies-proteccion-especial/ce-proteccion-listado-situacion.html),
[CEEEI del MITECO](https://www.miteco.gob.es/es/biodiversidad/temas/conservacion-de-especies/especies-exoticas-invasoras/ce-eei-catalogo.html),
el BOE y la normativa autonómica.

## 9. Dudas frecuentes

**No veo el botón TXT.** Primero completa el análisis y desplázate por el
panel izquierdo, no por el mapa. Está después de las instrucciones y los
avisos; si no hay especies, está deshabilitado.

**No veo puntos en el mapa.** Comprueba si hay citas y activa **Mostrar citas
generales en el mapa**. Con un catálogo vacío todas son generales. Si tampoco
hay citas, revisa el radio, los años y las limitaciones de los datos; cero
resultados no demuestra ausencia.

**Veo «Pendiente de revisión».** Hay una coincidencia que requiere comprobar
su población, ámbito, nota o taxón superior. Abre sus detalles y contrástala;
la aplicación no aplica automáticamente ese estatus como confirmado.

**Una especie conocida no aparece.** Puede no haber citas en GBIF para los
filtros, faltar coordenadas, país, año, licencia o incertidumbre adecuados, o
existir diferencias taxonómicas. Tampoco se incorporan citas sin nombre.

**Aparece «Failed to fetch».** La página no ha podido completar la petición.
Comprueba que el cribado y Streamlit sigan activos, cierra pestañas de prueba
antiguas, vuelve a abrir el enlace actual y repite el análisis. Si el mensaje
se repite, revisa la conectividad y la salida de los servicios: ese mensaje
por sí solo no identifica la causa.

**El catálogo ha cambiado pero veo el resultado anterior.** Detén el cribado
en Streamlit, vuelve a seleccionar el JSON, inicia de nuevo y analiza otra
vez. Cambiar el archivo original no modifica la copia temporal activa.

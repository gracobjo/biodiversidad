# Catálogo legal para cribado preliminar

Este directorio conserva las tablas aportadas y dos instantáneas derivadas. El
JSON **no es un catálogo oficial ni acredita vigencia o validez jurídica**.
Contrasta las normas y sus modificaciones en el BOE, el ámbito territorial,
las excepciones y la normativa autonómica; requiere revisión experta.

## Fuentes e instantánea

- [LESRPE y CEEA, MITECO](https://www.miteco.gob.es/es/biodiversidad/temas/conservacion-de-especies/especies-proteccion-especial/ce-proteccion-listado-situacion.html):
  `TablaLESRPE-CEEA_12112026.xlsx`, SHA-256
  `8624e238d24bd59cb5a6017aac5394abd1f650db94cedf0203484bafa9ccc960`.
- [Catálogo de especies exóticas invasoras, MITECO](https://www.miteco.gob.es/es/biodiversidad/temas/conservacion-de-especies/especies-exoticas-invasoras/ce-eei-catalogo.html):
  `Tabla CEEEI_12112026.xlsx`, SHA-256
  `866bdb52ccfe550441e90cb3653bee7e0ec746268cd2e25eeed2b9ae2647502b`.
- `catalogo_legal_2026-12-05.json` se generó el 5 de diciembre de 2026 sin
  consultar GBIF. Después se le aplicaron algunas correcciones manuales de
  [correcciones_gbif.json](./correcciones_gbif.json): 54 entradas llevan
  `nota` y dos tienen `speciesKey` (*Lotus spectabilis* y *Australoheros
  facetus*, antes *Herychtys facetum*). El Excel
  LESRPE/CEEA indica fecha 19 de octubre de 2026; ambas tablas citan la Orden
  TED/1096/2026. Esto no demuestra su vigencia en una fecha posterior.
- `revision_catalogo_2026-12-05.csv` contiene 408 avisos que deben revisarse,
  incluidos 93 ámbitos o poblaciones que no se han podido normalizar y tres
  taxones superiores que requieren revisión manual.
  El JSON tiene 1.123 especies y 20 géneros o familias; solo dos especies
  tienen `speciesKey`. El cruce de especies depende por tanto del nombre.
- `catalogo_legal_2026-12-05_gbif.json` y
  `revision_catalogo_2026-12-05_gbif.csv` son una segunda instantánea,
  resuelta contra GBIF el 5 de diciembre de 2026 y con las correcciones
  manuales documentadas abajo. Tiene 1.122 entradas de especie, de las que
  1.105 tienen `speciesKey`, y 20 taxones superiores. El CSV contiene 431
  avisos, entre ellos 18 coincidencias GBIF no exactas correspondientes a
  17 especies, 35 filas sin categoría y una clave compartida que requiere
  revisión. La reducción en una entrada respecto a la instantánea anterior
  corresponde a dos nombres de *Sarcocapnos* agrupados por esa clave.
  La [comparación guardada](./catalogo_legal_2026-12-05_gbif.comparacion.json)
  identifica también dos cambios de nombre; no confirma equivalencia legal.
- En el CSV anterior sin GBIF, los avisos `AMBITO_TERRITORIAL` dicen que el
  motor no filtra por ámbito. Ese texto histórico no describe el modo
  territorial preliminar actual; usa los detalles de la guía y revisa siempre
  la región y el ámbito.
- La hoja de totales del CEEEI declara 211 taxones, pero la hoja de especies
  contiene 210 filas con nombre. Esta discrepancia se advierte al generar el
  catálogo y debe contrastarse con la fuente y el BOE.

Se incluyen las tablas como instantáneas de entrada; antes de redistribuirlas
o utilizarlas, comprueba las condiciones de uso y atribución de la fuente.
Ni el JSON ni el CSV se actualizan automáticamente.

## Regeneración

Desde la raíz del proyecto, con las dependencias instaladas (`uv sync`):

```powershell
uv run python herramientas\construir_catalogo.py `
  "datos\catalogos\TablaLESRPE-CEEA_12112026.xlsx" `
  --invasoras "datos\catalogos\Tabla CEEEI_12112026.xlsx" `
  --salida "datos\catalogos\catalogo_legal_AAAA-MM-DD.json" `
  --revision "datos\catalogos\revision_catalogo_AAAA-MM-DD.csv"
```

Sustituye `AAAA-MM-DD` por la fecha de generación. Las rutas de salida se
sobrescriben si ya existen. El campo `generado` contiene la fecha de
ejecución; conserva las fuentes y revisa los cambios y avisos antes de usar
una nueva versión.

Opcionalmente, `--gbif` consulta por red `species/match` de GBIF y guarda las
respuestas en `.cache_gbif_match.json` (ignorada por Git), o en la ruta dada
por `--cache`. Es un proceso separado de la consulta de ocurrencias del
cribado. Las respuestas y la caché son una instantánea: revísalas y regenera
sin caché cuando se necesite actualizar la taxonomía. Un fallo de red detiene
la generación; coincidencias no exactas y claves compartidas requieren
revisión. Las claves y los sinónimos no quedan verificados jurídicamente.
La versión generada incluye `+ GBIF` cuando se utiliza esa opción. Si una
consulta falla, el conversor guarda las respuestas obtenidas hasta ese momento
en la caché y termina con error; puede reanudarse usando la misma caché.

### Correcciones y categorías pendientes

[correcciones_gbif.json](./correcciones_gbif.json) contiene correcciones
taxonómicas revisables, identificadas por el texto completo del nombre
actualizado del Excel (o el nombre original si no hay actualizado). Cada
entrada requiere `nombre_excel`, `motivo`, `fuente` y al menos uno de
`nombre_aceptado` (binomio) o `speciesKey` (entero positivo). Con solo un
nombre aceptado, `--gbif` intenta resolver su clave; sin `--gbif` no consulta
la red. Con una clave curada, la utiliza sin consultar GBIF de nuevo. La
corrección queda anotada y genera `CORRECCION_GBIF` en el CSV; su estatus
queda pendiente de revisión. Contrasta cada corrección y su fuente al
actualizar las tablas: no es una validación jurídica. Una corrección que no se
aplique, por ejemplo si no se incluye la tabla invasora, genera
`CORRECCION_NO_UTILIZADA`.

[categorias_pendientes.json](./categorias_pendientes.json) está vacío: no
se ha asignado categoría a las filas `SIN_CATEGORIA`. Una persona experta,
con el BOE y las fuentes delante, puede añadir una entrada como esta
(los datos son únicamente ilustrativos):

```json
{
  "categorias": [{
    "id_taxon": 123,
    "nombre_excel": "Ejemplo especie",
    "poblacion": "",
    "estatus": "LESRPE",
    "motivo": "Motivo de la revisión",
    "fuente": "Referencia concreta a la norma"
  }]
}
```

La entrada solo se aplica a una fila sin categoría cuya identificación,
nombre actualizado y población coincidan; utiliza una cadena vacía si la
población está vacía. Se aceptan `LESRPE`, `VULNERABLE` y `EN_PELIGRO`.
Si la fila ya indica una categoría, la generación falla para evitar
sobrescribirla. La categoría curada se anota y genera `CATEGORIA_CURADA`;
la nota mantiene el resultado pendiente de revisión. Una entrada que no se
aplique genera `CATEGORIA_NO_UTILIZADA`. Las 8 discrepancias de
rango y las observaciones siguen registrándose en el CSV sin modificación
automática.

### Actualización y comparación

1. Descarga las tablas LESRPE/CEEA y CEEEI del MITECO; conserva las entradas
   anteriores y contrasta las normas y excepciones vigentes con el BOE.
2. Ejecuta el conversor con ambas tablas y `--gbif`, usando nombres de salida
   nuevos. Añade `--comparar` con la ruta del JSON anterior:

   ```powershell
   uv run python herramientas\construir_catalogo.py `
     "datos\catalogos\TablaLESRPE-CEEA_NUEVA.xlsx" `
     --invasoras "datos\catalogos\Tabla_CEEEI_NUEVA.xlsx" --gbif `
     --salida "datos\catalogos\catalogo_legal_AAAA-MM-DD.json" `
     --revision "datos\catalogos\revision_catalogo_AAAA-MM-DD.csv" `
     --comparar "datos\catalogos\catalogo_legal_2026-12-05.json"
   ```

3. Revisa el CSV y el informe JSON impreso y guardado junto a la salida como
   `catalogo_legal_AAAA-MM-DD.comparacion.json`. El informe distingue altas,
   bajas y cambios de categoría o ámbito por especie, género y familia.
   Para poblaciones compara también la relación entre categoría y ámbito.
4. Contrasta los cambios, la caché GBIF, los casos pendientes y las reglas
   curadas con las fuentes. Solo después incorpora tablas, catálogo, CSV e
   informe revisados al control de versiones; no incluyas la caché GBIF.

La comparación usa rango y nombre sin distinguir mayúsculas; una entrada sin
nombre usa `speciesKey`. Un cambio de nombre o de rango aparece como baja y
alta, no como sinonimia. No compara claves GBIF de entradas con nombre, notas,
reglas de excepciones, fuentes ni el modo de cruce. Una comparación sin
cambios **no garantiza** que dos catálogos sean equivalentes o estén vigentes.
El informe, al igual que las demás salidas, se sobrescribe si ya existe; la
ruta del catálogo anterior debe ser distinta de las entradas y salidas.

Por defecto se omiten las subespecies. `--subespecies especie` incluye las de
LESRPE/CEEA bajo su especie, con nota y pendiente de revisión; puede
sobreincluir citas. Las subespecies invasoras se omiten también con esa
opción. La revisión CSV registra las omisiones; **el motor no lee el CSV**.
Algunas observaciones y discrepancias se trasladan como notas al JSON; una
nota deja los estatus de esa entrada pendientes. Las poblaciones, ámbitos y
taxones superiores también requieren revisión. El listado y el conversor
pueden omitir o interpretar incorrectamente taxones, sinónimos o excepciones:
una ausencia de coincidencia no demuestra ausencia de protección.

El conversor conserva el texto territorial original y añade ámbitos
estructurados `incluye`/`excluye`: `ambito` para el ámbito invasor de la
especie, `ambito` en cada población protegida y `ambito_normalizado` en los
taxones superiores. Este último nombre evita cambiar el campo `ambito` textual
de los catálogos existentes. Los textos no reconocidos se guardan con
ámbito estructurado `null` y un aviso `AMBITO_NO_NORMALIZABLE` en el CSV.
El catálogo generado activa el modo `territorial_preliminar_v1`: el motor
puede aplicar o descartar estatus por región aproximada, pero los ámbitos
desconocidos, las notas y las citas de subespecie siguen pendientes. Las cajas
geográficas no son límites administrativos ni prueban el ámbito jurídico.

Las reglas de [excepciones_superiores.json](./excepciones_superiores.json)
se contrastaron con el [BOE consolidado](https://www.boe.es/buscar/act.php?id=BOE-A-2013-8565)
y, para los géneros de Ampullariidae, con la nota de la tabla MITECO.
El BOE enumera siete especies de *Austrocylindropuntia*, no todo el género.
*Vespa* y *Monochamus* requieren una lista de especies no europeas. La familia
Colubridae queda pendiente: el BOE contempla excepciones para determinadas
especies en Mallorca y Menorca, que las regiones actuales no distinguen.
El conversor compara una huella del nombre, observación y ámbito de cada
fila revisada; si cambia, desactiva la regla y avisa. Esa huella no detecta
cambios en el BOE: hay que volver a contrastar las fuentes en cada actualización.

Para usar la instantánea, selecciona el JSON en **Inicio** del dashboard o
configura su ruta en `CRIBADO_CATALOGO`. No se selecciona por defecto.
Consulta [la guía de cribado](../../docs/GUIA_CRIBADO_GBIF.md).

# Catálogo legal para cribado preliminar

Este directorio conserva las tablas aportadas y una instantánea derivada. El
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
  consultar GBIF. El Excel LESRPE/CEEA indica fecha 19 de octubre de 2026;
  ambas tablas citan la Orden TED/1096/2026. Esto no demuestra su vigencia
  en una fecha posterior.
- `revision_catalogo_2026-12-05.csv` contiene 312 avisos que deben revisarse.
  El JSON tiene 1.123 especies y 20 géneros o familias; ninguna especie tiene
  `speciesKey`. El cruce de especies depende por tanto del nombre.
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

Por defecto se omiten las subespecies. `--subespecies especie` incluye las de
LESRPE/CEEA bajo su especie, con nota y pendiente de revisión; puede
sobreincluir citas. Las subespecies invasoras se omiten también con esa
opción. La revisión CSV registra las omisiones; **el motor no lee el CSV**.
Algunas observaciones y discrepancias se trasladan como notas al JSON; una
nota deja los estatus de esa entrada pendientes. Las poblaciones, ámbitos y
taxones superiores también requieren revisión. El listado y el conversor
pueden omitir o interpretar incorrectamente taxones, sinónimos o excepciones:
una ausencia de coincidencia no demuestra ausencia de protección.

Para usar la instantánea, selecciona el JSON en **Inicio** del dashboard o
configura su ruta en `CRIBADO_CATALOGO`. No se selecciona por defecto.
Consulta [la guía de cribado](../../docs/GUIA_CRIBADO_GBIF.md).

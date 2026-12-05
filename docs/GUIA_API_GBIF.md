# Guía explicativa del API de GBIF, en lenguaje natural

Los enlaces oficiales que se usan en el proyecto están al principio del cuaderno 01 (`notebooks/exploracion_01_canis_lupus_espana_mortalidad.ipynb`, antes `exploracion_biodiversidad_gbif_v7_mortalidad.ipynb`):

- Resumen general de las APIs: <https://www.gbif.org/developer/summary>
- Especificaciones OpenAPI 3.1 de cada sub-API: <https://techdocs.gbif.org/en/openapi/>
- Occurrence: <https://techdocs.gbif.org/en/openapi/v1/occurrence>
- Species / ChecklistBank: <https://techdocs.gbif.org/en/openapi/v1/species>
- Registry: <https://techdocs.gbif.org/en/openapi/v1/registry>

Para el cribado espacial de parcelas consulta [GUIA_CRIBADO_GBIF.md](./GUIA_CRIBADO_GBIF.md). El flujo de datos JSON→CSV está en [MANUAL_USUARIO.md](./MANUAL_USUARIO.md).

## ¿Qué es GBIF?

**GBIF** (*Global Biodiversity Information Facility*) es una infraestructura internacional, fundada en 2001 por la OCDE y con secretaría en Copenhague, que agrega datos de biodiversidad de miles de instituciones científicas, agencias gubernamentales y ciudadanos de todo el mundo. Su objetivo es poner a disposición de cualquier persona, en cualquier lugar, información sobre cualquier especie de la Tierra: observaciones de campo, especímenes de museos, fototrampeo, datos de herbarios.

GBIF no recopila los datos por su cuenta: los **agrega**. Cada institución publica su colección y GBIF la normaliza bajo el estándar **Darwin Core** (vocabulario mantenido por TDWG) y expone todo mediante una API REST pública, gratuita y sin clave.

## ¿Para qué sirve su API?

En lugar de navegar la web de GBIF descargando a mano, la API permite:

1. **Automatizar descargas.** Un script recupera miles de registros en segundos; es lo que hacen el cuaderno 01 y la ingesta de `src/`.
2. **Consultar dinámicamente.** ¿Cuántos registros de *Canis lupus* hay en España entre 2020 y 2026? ¿Dónde se ha visto una especie invasora? La API responde.
3. **Validar taxonomía en tiempo real.** Resolver un nombre científico a su clave numérica vigente, sin codificar identificadores a mano.
4. **Integrar en pipelines de datos.** Actualizar bases SQLite/MySQL con nuevos registros, como hace la aplicación.
5. **Construir herramientas interactivas.** Mapas, cuadros de mando como el de Streamlit, informes.
6. **Educación e investigación.** Trabajar con datos reales de biodiversidad.

## Arquitectura del API

La API vive en `https://api.gbif.org`, habla HTTP/HTTPS, devuelve JSON y publica su contrato como especificaciones OpenAPI 3.1. Se organiza en sub-APIs por dominio funcional:

| Sub-API | Base | Qué responde |
|---|---|---|
| **Occurrence** | `/v1/occurrence` | Registros de presencia: avistamientos, especímenes, evidencias. |
| **Species / Taxon** | `/v1/species` (y v2 en migración) | Nombres científicos, claves taxonómicas, clasificación, nombres comunes. |
| **Registry** | `/v1` (dataset, organization, installation) | Metadatos: quién publicó cada dato, con qué licencia, cuándo. |

### 1. Occurrence API: el corazón

`GET /v1/occurrence/search` es el endpoint que la aplicación usa para descargar. Busca *ocurrencias* (cada una, un registro único de presencia) filtrando por múltiples criterios a la vez:

| Parámetro | Ejemplo | Significado |
|---|---|---|
| `taxonKey` | `5219173` | Clave del taxón en el GBIF Backbone |
| `country` | `ES` | País (código ISO 3166-1 alpha-2) |
| `year` | `2020,2026` | Año o intervalo de años |
| `hasCoordinate` | `true` | Solo registros con latitud/longitud |
| `hasGeospatialIssue` | `false` | Excluir incidencias geoespaciales |
| `limit` | `≤ 300` | Registros por página (máximo 300) |
| `offset` | `0` | Desplazamiento de paginación |

Cada respuesta trae tres campos de control: `count` (total de registros que cumplen **todos** los filtros, puede ser mucho mayor que lo descargado), `endOfRecords` (si ya estás en la última página) y `results` (la página de registros). Cada registro trae más de 130 campos Darwin Core: taxonomía completa (`kingdom`…`specificEpithet`), espacio (`decimalLatitude/Longitude`, `gadm` con comunidad/provincia/municipio), tiempo (`eventDate`, `eventTime`), biología (`vitality`, `lifeStage`, `individualCount`), metodología (`samplingProtocol`, `basisOfRecord`), calidad (`issues`, `coordinateUncertaintyInMeters`) y procedencia (`datasetKey`, `license`).

El cuaderno 01 descarga con un bucle de páginas de 200, pausa de 0,2 s y un máximo de 600 registros, y guarda el resultado **crudo** en `datos/registros_gbif_brutos.json` antes de cualquier transformación. La versión v1 también ofrece `GET /v1/occurrence/{key}` (ficha de un registro) y la descarga asíncrona para lotes grandes.

### 2. Species API: resolver el nombre

`GET /v1/species/match` es el traductor de nombres. Se le envía un nombre científico (p. ej. «Canis lupus», opcionalmente el reino para desambiguar homónimos) y devuelve el `usageKey` vigente en el *GBIF Backbone Taxonomy* junto con `scientificName`, `matchType` y la clasificación. El cuaderno exige `strict=true` y rechaza cualquier coincidencia que no sea `EXACT`, porque las revisiones taxonómicas reorganizan sinónimos y subespecies.

GBIF está migrando este servicio a la nueva **Taxon API v2** (`GET /v2/taxon/search/{datasetKey}` con `searchType=EXACT&searchContent=SCIENTIFIC` sobre el Backbone, `datasetKey=d7dddbf4-2cf0-4f39-9b2a-bb099caae36c`); la aplicación de escritorio ya la usa y convierte el `taxonID` devuelto en el `taxonKey` numérico de Occurrence. Para clasificación y nombres vernáculos: `GET /v2/taxon/{datasetKey}/{taxonKey}/info`. La categoría UICN global sigue en `/v1/species/{taxonKey}/iucnRedListCategory`.

**Por qué importa:** el `taxonKey=5219173` de *Canis lupus* agrupa lobo silvestre y perro doméstico/asilvestrado. Por eso el análisis separa ambos con el epíteto específico (`lupus` frente a `familiaris`) y no solo con la clave.

### 3. Registry API: quién publicó el dato

Cada ocurrencia trae un `datasetKey` (la colección de datos) y una organización publicadora detrás. `GET /v1/dataset/{datasetKey}` devuelve título, descripción, organización, contacto, licencia y número de registros; `GET /v1/organization/{key}` amplía la ficha de la institución. La ingesta de la aplicación consulta ambos enriquecer la base y los informes de atribución.

## Flujo de consulta típico

```text
«Quiero los lobos de España, 2020–2026»

1. Resolver taxón
   GET /v1/species/match?name=Canis lupus&kingdom=Animalia&strict=true
   → usageKey 5219173 (EXACT)

2. Contar sin descargar
   GET /v1/occurrence/search?taxonKey=5219173&country=ES&year=2020,2026
      &hasCoordinate=true&hasGeospatialIssue=false&limit=1
   → count: total disponible

3. Descargar paginando
   Bucle con limit=200 y offset creciente, pausa 0,2 s
   → results[] hasta el máximo (600) o endOfRecords=true

4. Guardar crudo
   datos/registros_gbif_brutos.json  (fuente única de verdad)

5. Normalizar, exportar y visualizar
   registros_biodiversidad_gbif.csv, gráficos, mapa Folium

(Opcional) Enriquecer con Registry: /v1/dataset/{datasetKey}
```

## Limitaciones y sesgos que hay que conocer

1. **Registros ≠ individuos.** Un mismo lobo puede generar decenas de registros (cámaras, huellas, excrementos, reiteraciones). Contar registros mide esfuerzo de publicación, no abundancia.
2. **Sesgo geográfico.** La cobertura es muy desigual: donde hay proyectos activos o ciencia ciudadana (iNaturalist) hay muchos más registros. La ausencia de registros no significa ausencia de especie.
3. **Sesgo taxonómico.** Aves y grupos carismáticos están sobre-representados frente a insectos u hongos.
4. **Ambigüedad de *Canis lupus*.** La clave agrupa lobo, perro y dingo; hay que separar con el epíteto (regla del proyecto) y revisar `scientificName`, rango y ficha antes de atribuir.
5. **Ofuscación de coordenadas.** Especies sensibles se publican desplazadas (iNaturalist hasta ±27,6 km); `informationWithheld` y `coordinateUncertaintyInMeters` lo indican.
6. **Datos históricos y años incompletos.** Hay especímenes del siglo XIX y el año en curso no está cerrado; no comparar periodos no equivalentes.
7. **Calidad variable.** Coordenadas erróneas, identificaciones dudosas y duplicados existen; el campo `issues` lista las incidencias que GBIF detecta automáticamente.

## Casos de uso reales

- **Monitoreo de especies invasoras:** resolver el taxón, consultar por países vecinos y mapear la expansión temporal para alertar pronto.
- **Epidemiología de zoonosis:** distribución de hospedadores (p. ej. quirópteros) cruzada con focos de brotes.
- **Agricultura de precisión:** inventario de polinizadores por comarca a partir de registros con coordenadas.
- **Educación ambiental:** mapas interactivos de la fauna local para el aula.
- **Investigación sistemática:** comparar rangos históricos y actuales para documentar desplazamientos por cambio climático.

## Resumen

| Aspecto | Respuesta |
|---|---|
| ¿Qué es? | API REST pública y gratuita del agregador mundial de datos de biodiversidad. |
| ¿Cómo funciona? | Sub-APIs (Occurrence, Species/Taxon, Registry) en JSON con specs OpenAPI 3.1. |
| ¿Qué permite? | Descargar ocurrencias filtradas, validar taxonomía, consultar metadatos de publicación. |
| ¿Reglas del juego? | Máx. 300 registros por petición, paginación con `offset`, `count` como total real. |
| ¿Precauciones? | Registros no son individuos; sesgos geográfico y taxonómico; coordenadas a veces ofuscadas. |
| ¿Dónde profundizar? | [gbif.org/developer/summary](https://www.gbif.org/developer/summary) y [techdocs.gbif.org/en/openapi](https://techdocs.gbif.org/en/openapi/). |

---

**Última actualización:** diciembre de 2026. Los recuentos citados corresponden a la muestra de 600 registros del cuaderno 01 y cambian al reejecutarlo.

# De la petición a GBIF a la fila en la base

Recorrido vigente de una ingesta. La respuesta de GBIF no se guarda en un archivo intermedio: vive en memoria como una lista de diccionarios y se escribe al salir de cada `with sesion_bd()`. El historial de la consulta sí se guarda, en la tabla `ingestas`, antes de bajar los registros.

`ejecutar_descarga()` en `src/descarga.py` ya no tiene llamadores. La ventana, `herramientas.descargar` y `herramientas.ingestar` entran por `ejecutar_ingesta()`. De `descarga.py` se siguen usando la paginación, el GADM, los catálogos y la deduplicación.

Diagrama de la misma secuencia: [UML.md, apartado 4](../UML.md#4-de-la-petición-gbif-a-la-fila).

## Quién llama

| Entrada | Fichero | Función | Qué pasa a `ejecutar_ingesta` |
|---|---|---|---|
| Botón Traer datos | `src/gui/pestana_descarga.py` | `iniciar_descarga` (hilo) y luego `_worker_descarga` | `sesion_bd=self.ctx.sesion` |
| CLI corta | `herramientas/descargar.py` | `main` | `sesion_bd=get_session` |
| CLI masiva | `herramientas/ingestar.py` | `main` | `sesion_bd=get_session` |

`Contexto.sesion` (`src/gui/app.py`) vale `get_session` por defecto. Las tres entradas llegan a `ejecutar_ingesta` en `src/servicio_ingesta.py`.

## Dónde está el commit

No hay `commit` dentro de `ejecutar_ingesta` ni del repositorio. Cada `with sesion_bd() as session:` abre una transacción. Al salir del bloque, el control vuelve a `get_session` en `src/database.py` y se ejecuta `session.commit()`. Si el bloque lanza, `session.rollback()`. En los dos casos, `session.close()`.

```python
@contextmanager
def get_session() -> Iterator[Session]:
    session = _fabrica_sesiones()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
```

Hay varios `with` en una misma ingesta. Cada uno confirma lo suyo. El que escribe las ocurrencias de un trozo es el de dentro del bucle. El primero, el que lista GADM, solo lee.

## Secuencia

### 1. Resolver el nombre

`ejecutar_ingesta` crea `ClienteGbif` y llama a `match_especie` (`src/gbif_cliente.py`), que delega en `buscar_taxon`. La petición es a la Taxon API v2. Devuelve `usageKey`, rango y nombre canónico. Sin clave, la función termina.

### 2. Comunidad y, si toca, incremental

`resolver_gadm` (`src/descarga.py`) traduce el texto de la comunidad a un `gadmGid`. Antes lee los GID ya conocidos con un `with sesion_bd()`; al salir, `get_session` hace commit de esa lectura.

Si la ingesta es incremental, otro `with` lee la última `Ingesta` correcta de ese `taxon_key` y arma `lastInterpreted` como `AAAA-MM-DD,*`. Ese filtro se añade después a cada búsqueda.

### 3. Contar y partir, sin bajar registros

`estimar_ingesta` llama a `planificar_trozos` (`src/servicio_ingesta.py`). Cada conteo es `GET /v1/occurrence/search` con `limit=0`: solo llega el campo `count`.

Si el total pasa de `TOPE_DURO` (100.000, constante de `src/descarga.py`), o si se fuerza la partición, la consulta se parte en objetos `Trozo`: por año y, si un año sigue por encima, por franjas de latitud. Cada trozo es una consulta que la búsqueda de GBIF acepta.

Hasta aquí no hay filas de ocurrencias. Si el total supera el máximo y quien llama pasa `confirmar`, se pregunta antes de seguir. Si supera 100.000 y hay credenciales, se puede desviarse a la Download API (apartado final).

### 4. Guardar la consulta, no los registros

Si no se está reanudando, `ejecutar_ingesta` abre otro `with` y llama a `BiodiversidadRepository.anotar_ingesta` (`src/repository.py`).

Esa función construye un objeto `Ingesta`, hace `session.add` y `flush`, y devuelve el `id`. Estado `en_curso`. En `filtros` va el JSON (nombre, países, fechas, incremental, `lastInterpreted`). En `trozos`, la lista serializada. Al salir del `with`, `get_session` confirma esa fila.

La tabla `ingestas` es el historial de la consulta. Los diccionarios de GBIF todavía no existen.

### 5. Bajar un trozo a memoria

El bucle de `ejecutar_ingesta` salta los trozos ya en estado `ok`. Para cada pendiente:

1. `paginar_ocurrencias` (`src/descarga.py`) monta la URL con `_parametros`: `taxonKey`, `country`, `hasCoordinate=true`, `limit`, `offset`, año o `lastInterpreted`, y `gadmGid` si hay. Cada GET pide como mucho `PAGINA_GBIF` (300). Lee `payload["results"]` y los acumula en una lista. Pausa 0,2 s entre páginas. Si se cancela, devuelve lo que lleve y ese trozo no se guarda.
2. `_unicos` (`src/descarga.py`) quita `key` repetidas. La lista sigue en memoria.
3. `_catalogos` (`src/descarga.py`) pide `GET /v1/dataset/{clave}` y `GET /v1/organization/{clave}`. `aplicar_org_desde_datasets` rellena `publishingOrgKey` en los diccionarios si el registro no lo traía.
4. `claves_existentes` (`src/servicio_ingesta.py`) mira qué `key` ya están en `ocurrencias`. Sirve para contar nuevos y actualizados. No escribe filas de ocurrencia. Su `with` también hace commit al salir.

### 6. Insertar o actualizar el trozo

Este `with sesion_bd()` es el commit de los registros:

1. `upsert_taxon`: la ficha del nombre resuelto.
2. `upsert_organizaciones` y `upsert_datasets`.
3. `completar_publishing_org` (`src/descarga.py`): si aún falta una organización, la pide y la inserta en la misma sesión.
4. `upsert_ocurrencias` (`src/repository.py`):
   - `fusionar_raw_json`: un campo vacío de la respuesta nueva no borra un valor ya guardado. `media` se une aparte.
   - Arma el diccionario de columnas: `key` pasa a `occurrence_key`; país, coordenadas, fecha, `license` y `licencia` (normalizada) salen del JSON; el diccionario entero va a `raw_json`.
   - Si la clave ya existía, `fusionar_fila_ocurrencia` conserva la columna anterior cuando la nueva viene vacía.
   - `_soltar_claves_foraneas_desconocidas` deja a `None` un `taxon_key`, `species_key`, `dataset_key` u `organization_key` que no esté en el catálogo, para que la fila no falle por la clave foránea.
   - `_upsert`, en lotes de 250. En SQLite es `ON CONFLICT` sobre `occurrence_key`. En MySQL, `ON DUPLICATE KEY UPDATE`. Solo actualiza las columnas listadas (taxón, coordenadas, licencia, `issues`, `raw_json`, `updated_at`).

`upsert_ocurrencias` hace `session.execute`. La fila queda pendiente hasta que termina el `with`. Entonces corre el `commit` de `get_session`.

Después, `_actualizar_trozos` abre otro `with`, marca el trozo `ok` y reescribe `ingestas.trozos` y `descargados`. Otro commit.

### 7. Cerrar la misma fila de ingesta

Al acabar el bucle, un último `with` hace `session.get(Ingesta, ingesta_id)` y rellena `estado` (`completa`, `truncada`, `cancelada` o `vacia`), `fin`, `nuevos` y `actualizados`. No se inserta otra fila. `ejecutar_ingesta` devuelve un `ResumenIngesta`.

## Download API: el zip

La búsqueda `/v1/occurrence/search` no admite más de 100.000 registros. Si el conteo pasa de ese tope y hay usuario de GBIF, la ventana pregunta si usar la Download API. En consola es `herramientas.ingestar --download-api`. Sirve para bajar el conjunto completo, sin ese tope, y GBIF asigna un DOI. Hacen falta `GBIF_USER`, `GBIF_PASSWORD` y `GBIF_EMAIL` en `.env`. El formato por defecto es DWCA. `SIMPLE_CSV` también llega en zip, con menos columnas: no lleva multimedia ni el GADM completo.

El zip no se guarda en ningún archivo del proyecto. `_ingesta_download_api` (`src/servicio_ingesta.py`) lo deja en memoria, lo convierte en la misma lista de diccionarios que la búsqueda y, al salir del `with`, las filas quedan en la base.

1. `POST /v1/occurrence/download/request` con el taxón, los países, las fechas y el formato. GBIF responde con una clave de descarga, no con el zip.
2. Un `with` llama a `anotar_ingesta`: fila en `ingestas`, estado `en_curso`, método `download_api` y esa clave en `filtros`. El `commit` es al salir del `with`.
3. Cada 30 segundos, `GET /v1/occurrence/download/{clave}` hasta `SUCCEEDED`. Ahí aparece el DOI. Si se cancela, se pide a GBIF que anule la petición y la ingesta queda `cancelada`.
4. `GET /v1/occurrence/download/request/{clave}` lee el cuerpo entero en `zip_resp.content`. Son bytes en una variable, no una ruta.
5. `leer_download_zip` abre esos bytes con `zipfile` sobre un `BytesIO`. De un DWCA lee `occurrence.txt` y, si vienen, el de multimedia y `verbatim.txt`. De un SIMPLE_CSV lee el `.csv` separado por tabuladores. El resultado es la lista de diccionarios, con `key` igual al `gbifID`.
6. El resto es el apartado 6: `_unicos`, `_catalogos` y un `with` con `upsert_taxon`, organizaciones, datasets y `upsert_ocurrencias`. En la misma fila de `ingestas` se escriben el DOI, `descargados`, `nuevos` y `actualizados`, y el estado pasa a `completa`.

| Qué | Dónde queda |
|---|---|
| El zip | Solo en la variable `contenido` mientras dura la función. No hay carpeta de descargas ni fichero `.zip`. |
| Cada registro | `ocurrencias`, más `taxones`, `organizaciones` y `datasets`. El diccionario va a `raw_json`. |
| Clave de GBIF y DOI | La fila de `ingestas`: `download_key` dentro de `filtros`, el DOI en su columna. El historial de la ventana los muestra. |

## Qué no forma parte de este camino

- `ejecutar_descarga` en `src/descarga.py`: coordinación antigua, sin llamadores.
- `app_web.py`: solo lee. No lanza ingestas.
- Los KPI y el informe leen `ocurrencias` ya confirmadas. No vuelven a GBIF en este flujo.

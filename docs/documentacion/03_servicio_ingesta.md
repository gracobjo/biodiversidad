# `src/servicio_ingesta.py` — Orquestación de la ingesta

## 1. Responsabilidad

Este módulo coordina el proceso completo de incorporación de datos de GBIF a la base de datos. Es el orquestador entre el cliente GBIF, las utilidades de descarga, el repositorio y el historial de ingestas.

La GUI Tkinter llama a `ejecutar_ingesta()`. El servicio decide cómo obtener los datos, cómo dividir la consulta, cómo guardar cada parte y cómo registrar el resultado.

El recorrido con fichero, función y el `commit` de cada `with` está en [15_flujo_peticion_a_fila.md](./15_flujo_peticion_a_fila.md). El diagrama de esa secuencia está en [UML.md](../UML.md#4-de-la-petición-gbif-a-la-fila).

## 2. Conceptos principales

### Ingesta

Una ingesta representa una ejecución de incorporación de datos con unos filtros determinados. Se conserva en la tabla `Ingesta`, incluyendo estado, método, fechas, número de registros y, cuando procede, trozos de trabajo.

### Trozo

La clase `Trozo` representa una parte de una consulta. Puede contener país, año, mes o intervalo de latitud, además de total estimado y estado. Sus métodos permiten serializarlo y obtener filtros para la consulta.

### Estimación

La clase `Estimacion` agrupa el resultado de estimar el volumen de la consulta: total GBIF, máximo permitido, tamaño aproximado, trozos y si es necesaria una partición.

### ResumenIngesta

La dataclass `ResumenIngesta` estructura el resultado final: identificador, taxón, nombre, rango, total, descargados, nuevos, actualizados, especies, duración, estado, método, trozos y DOI cuando corresponde.

## 3. Planificación y partición

`estimar_ingesta()` calcula el volumen y decide si la consulta puede realizarse directamente o debe dividirse.

El servicio contempla:
- búsqueda normal;
- partición por año;
- partición por franjas de latitud;
- división adicional cuando el volumen por trozo lo requiere;
- posibilidad de forzar una estrategia desde la interfaz.

Las funciones de planificación evitan enviar una consulta individual que exceda el tope de búsqueda de GBIF.

`ParticionInconsistente` representa un problema en la planificación o coherencia de los trozos.

## 4. Entrada principal: `ejecutar_ingesta()`

La función recibe, entre otros parámetros:

- nombre científico;
- países;
- filtros de año/fecha;
- máximo de registros;
- GADM;
- `sesion_bd`;
- `on_log`;
- `on_progreso`;
- `cancelado`;
- `confirmar`;
- `proponer_download_api`;
- `incremental`;
- `forzar_particion`;
- `reanudar_id`;
- opción de estimación previa.

### Secuencia general

1. Registra el instante y el reloj de inicio.
2. Crea `ClienteGbif`.
3. Resuelve el taxón mediante `match_especie()`.
4. Obtiene `usageKey`, nombre científico y rango.
5. Recupera ámbitos GADM conocidos y resuelve el seleccionado.
6. Si se ha solicitado modo incremental, busca la última ingesta completa aplicable y obtiene el marcador `lastInterpreted`.
7. Si se ha solicitado reanudación, recupera el registro de ingesta y reconstruye los trozos almacenados.
8. Ejecuta `estimar_ingesta()`.
9. Gestiona errores de partición, modo de solo estimación y confirmaciones.
10. Decide el método: búsqueda o partición.
11. Crea o reutiliza la fila de historial.
12. Recorre los trozos pendientes.
13. Consulta GBIF, deduplica, obtiene catálogos y persiste.
14. Actualiza el estado de cada trozo y de la ingesta.
15. Devuelve `ResumenIngesta`.

## 5. Procesamiento de cada trozo

Para cada trozo pendiente:

- comprueba cancelación;
- calcula cuántos registros quedan por traer;
- omite trozos que sigan por encima del tope duro;
- llama a `paginar_ocurrencias()` de `descarga.py`;
- deduplica los registros;
- obtiene datasets y organizaciones;
- completa claves de organización a partir de datasets;
- comprueba de nuevo la cancelación;
- detecta claves ya existentes;
- abre una sesión de base de datos;
- guarda taxón, organizaciones, datasets y ocurrencias mediante `BiodiversidadRepository`;
- marca el trozo como completado y actualiza el historial.

La persistencia se hace por trozos, de modo que los trozos ya guardados se conservan aunque se cancele una ejecución posterior.

## 6. Cancelación y reanudación

La cancelación es cooperativa. El servicio recibe una función `cancelado` y la consulta en puntos seguros: entre páginas, entre trozos y antes de persistir.

Cuando se cancela un trozo antes de guardarlo, se conserva como pendiente para poder reanudarlo. Los trozos ya marcados como correctos se mantienen.

`reanudar_id` identifica la fila de historial que debe recuperarse. El servicio lee los trozos guardados, reconstruye sus objetos y omite los que ya están completados.

## 7. Modo incremental

El modo incremental utiliza el campo `lastInterpreted` de GBIF. El servicio consulta la última ingesta completa que sea aplicable y puede añadir el marcador temporal a los filtros de búsqueda.

No debe confundirse con una simple repetición de la misma consulta: su intención es recuperar registros interpretados desde el último punto conocido.

## 8. Download API

Cuando el volumen supera el límite de búsqueda (100.000) y hay credenciales, el servicio puede ofrecer la Download API. El recorrido, y el hecho de que el zip no se escribe en disco, está en [15_flujo_peticion_a_fila.md](./15_flujo_peticion_a_fila.md).

Se comprueban las variables:
- `GBIF_USER`
- `GBIF_PASSWORD`
- `GBIF_EMAIL`

La solicitud se envía a:

```http
POST https://api.gbif.org/v1/occurrence/download/request
```

El cuerpo incluye creador, dirección de notificación, formato y predicado. La API devuelve una clave de descarga.

Después:
1. se consulta el estado de la descarga;
2. se espera hasta que termine;
3. se obtiene el DOI;
4. se descarga el ZIP;
5. se interpretan los registros;
6. se normalizan;
7. se guardan mediante el repositorio.

### Lectura de ZIP

`leer_download_zip(ruta_o_bytes, formato="DWCA")` acepta una ruta o bytes. En la ingesta real se le pasan los bytes de la respuesta (`zip_resp.content`), no un fichero guardado en el proyecto.

- `SIMPLE_CSV`: interpreta el CSV tabulado simplificado.
- `DWCA`: interpreta el Darwin Core Archive, especialmente `occurrence.txt` y, cuando están disponibles, ficheros auxiliares de multimedia y verbatim.

Las funciones `filas_simple_csv_a_registros()` y `filas_dwca_a_registros()` normalizan tipos, claves, coordenadas, fechas, issues y multimedia.

## 9. Historial

### `listar_ingestas(sesion_bd, limite=50)`

Consulta los registros `Ingesta` más recientes y devuelve diccionarios con identificador, taxón, nombre, estado, método, descargados, total, fechas, DOI, nuevos, actualizados, trozos y filtros.

### `marcar_retirados(...)`

Compara las claves locales del ámbito de una ingesta con las claves que GBIF devuelve actualmente. Puede simular el resultado o marcar las ocurrencias que ya no aparecen mediante `retirado_en`.

## 10. Estados

Entre los estados utilizados por el servicio se encuentran:
- `en_curso`
- `completa`
- `truncada`
- `cancelada`
- `vacia`
- `bloqueada`
- `error`

El estado final se calcula a partir de los trozos completados, el total anunciado y si hubo cancelación.

## 11. Relación con los otros módulos

- `gbif_cliente.py`: resolución taxonómica, IUCN y vernaculares.
- `descarga.py`: conteo, filtros, GADM y paginación.
- `repository.py`: persistencia y consultas locales.
- `database.py`: ciclo de vida de sesiones.
- `models.py`: entidades ORM `Ingesta`, `Taxon`, `Ocurrencia`, etc.
- `gui/pestana_descarga.py`: interfaz que llama al servicio.

## 12. Idea para explicar en clase

`servicio_ingesta.py` es el director de orquesta. No dibuja ventanas ni define las tablas; coordina el cliente de GBIF, la paginación, la planificación y el repositorio para que la operación completa tenga un historial, soporte cancelación y pueda reanudarse.

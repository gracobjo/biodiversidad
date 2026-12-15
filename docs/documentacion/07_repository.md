# `src/repository.py` — Repositorio y persistencia

## 1. Responsabilidad

`BiodiversidadRepository` encapsula las operaciones de acceso a datos. Recibe una sesión SQLAlchemy y concentra inserciones, actualizaciones, consultas y operaciones de mantenimiento.

La separación permite que el servicio de ingesta no tenga que construir directamente todas las sentencias SQL.

## 2. Constructor

```python
class BiodiversidadRepository:
    def __init__(self, session: Session):
        self.session = session
```

El repositorio recibe una sesión ya creada. No crea el motor ni administra por sí solo el ciclo completo de conexión.

La transacción y el commit se coordinan desde el gestor de sesión utilizado por la aplicación.

## 3. Constantes

- `CATEGORIAS_AMENAZADAS = ("CR", "EN", "VU")`.
- `DIAS_ENTRE_ENRIQUECIMIENTOS = 30`.

Representan las categorías que el proyecto considera amenazadas en determinados filtros y el intervalo de referencia para volver a enriquecer información.

## 4. Helpers de fusión y normalización

Entre los helpers estudiados:

- `_desde_fecha()`: genera expresiones SQL para fechas desde una cota.
- `_ahora_utc()`: obtiene fecha/hora UTC.
- `_entero()`: convierte valores a entero cuando es posible.
- `claves_taxon_y_especie()`: distingue taxonKey y speciesKey.
- `_valor_vacio()`: identifica valores vacíos sin confundir `0` o `False` con ausencia.
- `fusionar_media()`: fusiona recursos multimedia.
- `fusionar_raw_json()`: conserva datos previos cuando la propuesta nueva trae valores vacíos.
- `fusionar_fila_ocurrencia()`: combina columnas de una ocurrencia previa y una propuesta nueva.
- `clausula_perro()` y `clausula_lobo()`: construyen expresiones SQLAlchemy para clasificar registros.
- `canonical_sin_autor()` y funciones relacionadas: normalizan nombres científicos.
- `_fila_taxon_minima()` y `_fila_especie_minima()`: preparan filas taxonómicas básicas a partir de ocurrencias.

La fusión evita que una actualización parcial de GBIF borre información útil que ya se había guardado.

## 5. `_upsert()`

Implementa inserción o actualización en caso de conflicto de clave primaria.

El repositorio distingue el dialecto:
- MySQL: `mysql_insert(...).on_duplicate_key_update(...)`.
- SQLite: `sqlite_insert(...).on_conflict_do_update(...)`.

Recibe el modelo, las filas y las columnas que se deben actualizar. Ejecuta la sentencia con `session.execute()`.

**No hace commit por sí mismo.**

## 6. `_insertar_si_no_existe()`

Inserta las filas que faltan sin sobrescribir las existentes.

- MySQL utiliza un upsert que conserva los valores existentes.
- SQLite utiliza `on_conflict_do_nothing()`.

Se utiliza para crear fichas taxonómicas mínimas sin sustituir información más completa que ya exista.

## 7. Persistencia de entidades

### `upsert_taxon(taxon_data)`

Adapta los datos de GBIF al modelo `Taxon`. Convierte `usageKey` a `taxon_key` y actualiza selectivamente campos como nombre científico, nombre canónico, estado taxonómico y `raw_json`.

### `enriquecer_taxon(taxon_key, cliente, forzar=False)`

Recupera el taxón local, comprueba si corresponde enriquecerlo y respeta el intervalo temporal salvo que se fuerce.

Consulta:
- categoría global IUCN mediante `cliente.iucn()`;
- nombres vernáculos mediante `cliente.vernaculos()`.

Actualiza la ficha y sustituye los nombres vernáculos guardados para ese taxón. Devuelve un booleano que indica si se realizó el enriquecimiento.

### `recalcular_nombres_comunes()`

Recalcula nombres comunes a partir de los nombres vernáculos ya almacenados. No consulta GBIF.

### `anotar_ingesta(...)`

Añade una fila `Ingesta`. Utiliza `flush()` para obtener el identificador antes del commit final. `flush()` envía cambios a la base de datos dentro de la transacción, pero no equivale a `commit()`.

### `upsert_organizaciones()` y `upsert_datasets()`

Transforman las respuestas de GBIF a las columnas internas y guardan o actualizan las entidades de catálogo.

### `upsert_taxones_desde_ocurrencias(registros)`

Crea fichas mínimas de taxones/especies a partir de los registros de ocurrencia cuando todavía no existen.

## 8. `upsert_ocurrencias()`

Es uno de los métodos centrales del repositorio.

Proceso conceptual:

1. Si no hay registros, devuelve cero.
2. Prepara fichas taxonómicas mínimas.
3. Obtiene las claves de ocurrencia.
4. Recupera las filas que ya existen.
5. Fusiona el JSON anterior con el nuevo.
6. Extrae información GADM.
7. Normaliza claves taxonómicas y referencias.
8. Prepara columnas relacionales y licencia.
9. Fusiona los campos para evitar que valores vacíos borren datos previos.
10. Elimina referencias foráneas desconocidas poniéndolas a `None`, sin descartar la ocurrencia.
11. Ejecuta upserts por lotes.

El tamaño de lote predeterminado estudiado es 250. El método devuelve el número de filas procesadas, que no debe interpretarse como el número de inserciones nuevas.

## 9. Claves foráneas desconocidas

`_soltar_claves_foraneas_desconocidas()` comprueba si las claves de taxón, especie, dataset y organización existen localmente. Si alguna referencia no existe, la deja en `None`.

Esto permite conservar la ocurrencia aunque todavía no se disponga de la ficha relacionada.

## 10. Consultas y filtros

`_filtros_ocurrencias(...)` construye expresiones SQLAlchemy para criterios como:
- país;
- lobo silvestre o perro doméstico;
- años y fechas;
- comunidad, provincia o localidad;
- taxones, familias y clases;
- issues graves;
- duplicados;
- categorías amenazadas;
- retirados;
- licencias.

`contar_ocurrencias()` cuenta filas aplicando los filtros.

`buscar_ocurrencias()` consulta primero las claves ordenadas y paginadas, y después carga los objetos relacionados. Esta estrategia evita ordenar directamente por el JSON voluminoso.

`_cargar_por_claves()` usa `joinedload()` para cargar relaciones y `defer()` para aplazar `raw_json`, recuperando los resultados en el orden solicitado.

## 11. Otras consultas relevantes

Entre los métodos estudiados figuran:
- `listar_taxones()`;
- `listar_taxones_con_familia()`;
- `listar_fichas_especie()`;
- `categorias_de_ocurrencias()`;
- `nombres_comunes_de_ocurrencias()`;
- `listar_provincias()`;
- `listar_localidades()`;
- `mapa_provincias_por_comunidad()`;
- `listar_paises()`;
- `listar_comunidades()`;
- `conteo_por_comunidad()`;
- `resumen_territorial()`;
- `top_datasets_publicadores()`;
- `muestras_con_media_o_habitat()`: filtra `raw_json` con `longitud_de_lista`. En SQLite la longitud del array `$.media` es `json_array_length`; en MySQL sigue siendo `JSON_LENGTH` sobre `JSON_EXTRACT`. El hábitat se lee con `json_extract` en los dos. `consultar_campos_raw_json` del cuaderno de análisis offline usa este método.
- `eliminar_ocurrencia()`;
- `resumen_conteo_tablas()`.

## 12. Conceptos SQLAlchemy imprescindibles

| Operación | Significado |
|---|---|
| `session.add(obj)` | Añade un objeto al seguimiento de la sesión. |
| `session.execute(stmt)` | Ejecuta una sentencia SQL/SQLAlchemy. |
| `session.flush()` | Envía cambios pendientes a la BD sin confirmar la transacción. |
| `session.commit()` | Confirma la transacción. |
| `session.rollback()` | Deshace los cambios pendientes. |
| `joinedload()` | Carga relaciones mediante JOIN. |
| `defer()` | Aplaza la carga de una columna. |

## 13. Ideas para explicar en clase

- El patrón Repository separa el acceso a datos de la lógica de negocio.
- El upsert permite insertar o actualizar sin duplicar claves.
- La fusión de JSON protege información previamente almacenada.
- El número devuelto por `upsert_ocurrencias()` representa filas procesadas, no necesariamente altas nuevas.
- El repositorio recibe una sesión; la gestión de transacciones se coordina fuera de él.

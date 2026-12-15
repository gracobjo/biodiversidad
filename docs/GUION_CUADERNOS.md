# Guion de los cuadernos, antes de la ventana

Este orden es para explicar en clase el camino **API → memoria → base → ORM**, y parar justo antes de abrir Tkinter. No es el orden 01–04 de exploración de una especie. Ese sigue en [CUADERNOS.md](./CUADERNOS.md) para trabajar *Canis lupus* o el catálogo.

Kernel en todos: **Python (biodiversidad)** (el intérprete de `.venv`). Antes de los cuadernos que escriben: `uv run python -m herramientas.crear_bd` y `uv run python -m herramientas.migrar`, con `DB_URL` en `.env`.

Cuatro cuadernos, en este orden. El resto no se abre en este tramo.

| Paso | Cuaderno | Qué se dice en una frase |
|---|---|---|
| 1 | `notebooks/howto_gbif_taxon_ocurrencias_bd.ipynb` | La API devuelve diccionarios; la lista vive en memoria y el mismo repositorio los guarda. |
| 2 | `notebooks/ingesta_gbif_mysql.ipynb` | La aplicación no repite esas celdas: llama a `ejecutar_ingesta`. |
| 3 | `notebooks/howto_orm_modelos_ocurrencias.ipynb` | El ORM es la clase que describe la tabla y la sesión que confirma al salir del `with`. |
| 4 | `notebooks/analisis_offline_gbif.ipynb` | Con las filas ya confirmadas se consulta sin volver a GBIF. Eso es lo que hará la pestaña Consultar. |

## 1. Cómo se pide a GBIF y qué queda en memoria

Abre `howto_gbif_taxon_ocurrencias_bd.ipynb`. Recorre las secciones 1 a 6. No hace falta ejecutar la escritura todavía.

Di esto:

- El nombre lo elige quien consulta. GBIF no decide la especie. La búsqueda es por nombre científico exacto.
- La sección 3 resuelve el nombre en el catálogo y se queda con una clave (`usageKey` / `taxonKey`). Sin esa clave no hay consulta de ocurrencias.
- La sección 5 solo cuenta: es el mismo papel que `limit=0` en la aplicación. Todavía no hay registros.
- La sección 6 baja páginas y acumula `results`. Cada elemento es un diccionario. El DataFrame de la celda siguiente es esa lista puesta en tabla. Sigue en memoria. No hay archivo intermedio obligatorio y no hay fila en la base.

Puente: «Esta lista es la que la ventana también tiene en el hilo de descarga, antes de abrir la sesión.»

## 2. La misma lista entra en la base

Sigue en el mismo cuaderno, secciones 7 a 9.

Di esto:

- Antes de escribir se comprueba que la base del proyecto existe.
- La sección 8 abre `with get_session()` y llama, en este orden, a `upsert_taxon`, `upsert_organizaciones`, `upsert_datasets` y `upsert_ocurrencias`. El argumento de las ocurrencias es la lista de diccionarios de la sección 6, no un CSV.
- El `commit` no está en esas funciones. Está en `get_session`: al salir del `with` se confirma; si la celda falla, se deshace.
- La sección 9 vuelve a leer y enseña que la fila ya está. Un conteo es de registros GBIF, no de individuos.

Puente: «El cuaderno llama al repositorio a mano. La ventana y el CLI no copian estas celdas: llaman a una sola función.»

## 3. La función que usará el botón

Abre `ingesta_gbif_mysql.ipynb`. Enseña la celda que llama a `ejecutar_ingesta`. Si la red o el tope no dan para ejecutarla, basta con leerla.

Di esto:

- Es la misma función que el botón Traer datos (`src/gui/pestana_descarga.py`) y que `herramientas.ingestar`.
- Por dentro hace lo que el cuaderno anterior enseñó en piezas: resuelve el taxón, pagina, deja los diccionarios en una lista y, en un `with`, llama a los mismos `upsert_*`.
- Además anota una fila en `ingestas` antes de bajar los registros. Esa fila es el historial de la consulta, no los registros.
- El detalle con fichero y función está en [documentacion/15_flujo_peticion_a_fila.md](./documentacion/15_flujo_peticion_a_fila.md).

Puente: «Hasta aquí el dato ya está guardado. Falta decir qué es el ORM, porque la sesión y las clases no se han nombrado.»

## 4. Qué es el ORM en este proyecto

Abre `howto_orm_modelos_ocurrencias.ipynb`. Si hace falta una consulta en vivo y MySQL está levantado, después se puede abrir `consultas_orm_mysql.ipynb` en las secciones 4 y 5. No hace falta recorrerlo entero.

Di esto, sección a sección:

- Sección 1 y 3: una clase de `src/models.py` describe una tabla. `Ocurrencia` es `ocurrencias`. Importar el módulo no crea las tablas.
- Sección 4: `taxon_key` y `species_key` no son la misma clave. La especie se agrupa con las dos.
- Sección 6: un diccionario de GBIF se traduce a columnas. `key` pasa a `occurrence_key`. El diccionario entero se guarda en `raw_json`.
- Sección 7 y 8: un `select()` se compila a SQL. Al leer, las filas vuelven como objetos o como tabla de pandas.
- La nota de la sección 8: al salir de `with get_session()` hay `commit`, o `rollback` si hubo un error, y siempre se cierra la sesión.
- Sección 9: el camino de vuelta es el `upsert` del cuaderno 1. En lote no se hace `session.add` de cada ocurrencia. Se usa la clave de GBIF para insertar o actualizar.

Puente: «El ORM no llama a GBIF. Recibe la lista que ya está en memoria y la confirma en la base.»

## 5. Leer sin red, y ahí entra la ventana

Abre `analisis_offline_gbif.ipynb`, secciones 1 y 2.

Di esto:

- `consulta_gbif.cargar_ocurrencias` abre `get_session` y usa el repositorio. No hay `GET` a GBIF.
- El filtro de lobo silvestre aparta *familiaris*. Sin ese filtro, *Canis lupus* mezcla lobo y perro.
- El mapa sale de las filas ya guardadas.

Cierra con la frase de paso a Tkinter:

«La pestaña Traer datos es el cuaderno de ingesta, con un botón. La pestaña Consultar es este análisis, con una tabla. Indicadores y Galería leen las mismas filas. La ventana no tiene otro camino de guardado.»

El mapa de esa ventana está en [documentacion/16_ventana_tkinter.md](./documentacion/16_ventana_tkinter.md).

## Qué no abrir en este tramo

| Cuaderno | Por qué se deja fuera |
|---|---|
| `exploracion_01` … `exploracion_04` | Misma idea de API y DataFrame, con el caso del lobo, la mortalidad y el catálogo. Sirven después, no para explicar el guardado. El 04 es archivo. |
| `gbif_especies_por_clase_es_pt.ipynb` | Solo lista especies. Es el botón «Cargar especies disponibles». No guarda ocurrencias. |
| `gbif_multiespecie_es_pt.ipynb` | CSV y mapas, sin base. |
| `gbif_multiespecie_es_pt_sqlite_mysql.ipynb` | Crea otro esquema (`biodiversidad_gbif.db`). No es el de `src/` ni el de la ventana. |
| `consultas_orm_mysql.ipynb` | Consultas de ejemplo sobre MySQL. Úsalo solo si quieres enseñar un `select()` en vivo después del how-to del ORM. |

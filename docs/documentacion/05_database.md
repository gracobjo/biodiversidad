# `src/database.py` — Motor y sesiones SQLAlchemy

## 1. Responsabilidad

Este módulo administra la conexión con la base de datos mediante SQLAlchemy. Proporciona un motor, una fábrica de sesiones y un gestor de contexto que controla commit, rollback y cierre.

No define las tablas: esa responsabilidad corresponde a `models.py`.

## 2. Importaciones principales

- `create_engine`: crea el motor SQLAlchemy.
- `event`: permite registrar eventos de conexión.
- `Engine`: tipo del motor.
- `Session` y `sessionmaker`: sesión y fábrica de sesiones.
- `StaticPool`: mantiene una única conexión para determinados usos de SQLite en memoria.
- `contextmanager`: permite implementar `get_session()` como gestor de contexto.
- `url_base_datos` y `url_mysql`: proceden de `db_config.py`.

## 3. Variables internas

```python
_engine: Engine | None = None
_fabrica: sessionmaker[Session] | None = None
_motores_con_claves: set[int] = set()
```

- `_engine`: motor real, cuando ya se ha creado.
- `_fabrica`: fábrica de sesiones vinculada al motor.
- `_motores_con_claves`: evita registrar repetidamente el listener de claves foráneas para el mismo motor.

## 4. Creación perezosa del motor

El módulo utiliza un patrón de inicialización perezosa (*lazy initialization*): importar el módulo no implica abrir inmediatamente una conexión.

`get_engine()` crea el motor cuando se necesita por primera vez, utilizando `url_base_datos()`.

El proxy `_MotorPerezoso` permite importar `engine` sin forzar su creación. Cuando se accede a un atributo del proxy, `__getattr__` delega en el motor real.

Ventaja: módulos que importan `engine` no provocan necesariamente una conexión durante la importación.

## 5. `_crear_engine(url)`

Configura el motor según el tipo de base de datos.

### SQLite

- `check_same_thread=False` permite utilizar la conexión desde distintos hilos, según la configuración del proyecto.
- Para SQLite en memoria se utiliza `StaticPool`, de modo que las sesiones compartan la misma base de datos en memoria.

### Otros motores

Se configuran opciones como:
- `pool_pre_ping=True`: comprueba conexiones del pool antes de utilizarlas.
- `pool_recycle=3600`: recicla conexiones antiguas.
- `echo=False`: no imprime todas las sentencias SQL.

## 6. Claves foráneas SQLite

`_escuchar_claves_foraneas(motor)` registra un listener para ejecutar:

```sql
PRAGMA foreign_keys=ON
```

SQLite no activa necesariamente la comprobación de claves foráneas por defecto en todas las conexiones. El listener garantiza que la restricción esté activada al conectar.

El conjunto `_motores_con_claves` evita instalar el mismo listener varias veces sobre el mismo motor.

## 7. `configurar_engine(url_o_engine)`

Permite configurar el motor mediante una URL o mediante un objeto `Engine` ya creado.

Proceso:
1. Determina el motor nuevo.
2. Configura el listener de claves foráneas cuando corresponde.
3. Actualiza `_engine`.
4. Construye una fábrica `sessionmaker`.
5. Dispone el motor anterior si se ha sustituido por otro.

La fábrica se configura con `autoflush=False` y `expire_on_commit=False`.

## 8. `get_session()`

Es un gestor de contexto para obtener una sesión.

Su patrón conceptual es:

```python
with get_session() as session:
    # operaciones ORM
```

El ciclo es:

1. Crear sesión.
2. Entregarla al bloque `with`.
3. Si todo termina correctamente, ejecutar `commit()`.
4. Si ocurre una excepción, ejecutar `rollback()` y volver a lanzar la excepción.
5. Cerrar siempre la sesión.

Esto centraliza el control transaccional y evita que cada método del repositorio tenga que implementar su propio commit y cierre.

## 9. `construir_url_mysql(config=None)`

Función de compatibilidad que delega en `db_config.url_mysql()`. Permite que código anterior o notebooks sigan construyendo una URL MySQL a través de `database.py`.

## 10. Diferencia entre motor, fábrica y sesión

| Elemento | Función |
|---|---|
| `Engine` | Gestiona el acceso y el pool de conexiones. |
| `sessionmaker` | Fabrica objetos Session vinculados al motor. |
| `Session` | Unidad de trabajo ORM para consultas y cambios. |

Una sesión no es lo mismo que una conexión física permanente: SQLAlchemy administra la conexión utilizada durante la transacción.

## 11. Relación con otros módulos

- `db_config.py` proporciona la URL.
- `models.py` define las tablas mapeadas.
- `repository.py` ejecuta operaciones ORM usando una sesión.
- `servicio_ingesta.py` abre sesiones mediante la función recibida como `sesion_bd`.

## 12. Ideas para explicar en clase

- El motor administra las conexiones; la sesión administra una unidad de trabajo.
- La inicialización perezosa evita abrir la base de datos solo por importar el módulo.
- `commit()` confirma; `rollback()` deshace los cambios pendientes.
- El `finally` garantiza el cierre de la sesión.
- SQLite necesita una configuración específica para claves foráneas y bases en memoria.

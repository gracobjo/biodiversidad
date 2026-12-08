# `src/db_config.py` — Configuración de la base de datos

## 1. Responsabilidad

Este módulo centraliza la lectura de la configuración de conexión. Separa las credenciales y parámetros de conexión del código que crea el motor SQLAlchemy.

Permite utilizar MySQL o SQLite sin tener que modificar `database.py` ni los repositorios.

## 2. Carga de variables de entorno

El módulo importa:

```python
import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy.engine.url import make_url
```

Calcula la raíz del proyecto:

```python
BASE_DIR = Path(__file__).resolve().parent.parent
```

Y carga el archivo `.env` situado en esa raíz:

```python
load_dotenv(BASE_DIR / ".env")
```

La ruta se calcula a partir de la ubicación del propio fichero, no del directorio desde el que se haya ejecutado Python. Esto evita que el resultado dependa del directorio de trabajo actual.

## 3. Prioridad de configuración

La documentación del módulo establece esta prioridad:

1. Si existe `DB_URL`, se utiliza directamente.
2. Si no existe `DB_URL`, se construye una URL MySQL con las variables `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` y `DB_NAME`.
3. Si no se configura MySQL, se utiliza SQLite en `datos/gbif_biodiversidad.sqlite`.

La ruta relativa de SQLite se resuelve desde la raíz del proyecto.

## 4. Constantes y configuración

`SQLITE_POR_DEFECTO` contiene:

```text
sqlite:///datos/gbif_biodiversidad.sqlite
```

`DB_CONFIG` reúne host, puerto, usuario, contraseña y base de datos a partir del entorno, con valores predeterminados adecuados para desarrollo local.

No se deben guardar contraseñas reales en el repositorio. El fichero `.env` debe mantenerse fuera del control de versiones si contiene secretos.

## 5. `url_mysql(config=None)`

Construye una URL de SQLAlchemy para MySQL.

Si se pasa `config`, utiliza ese diccionario. En caso contrario, obtiene los valores del entorno.

La función utiliza `quote_plus()` para codificar usuario y contraseña. Esto es importante si la contraseña contiene caracteres especiales como `@`, `/`, `:` o espacios: sin codificación podrían interpretarse como parte de la sintaxis de la URL.

Formato ilustrativo:

```text
mysql+mysqlconnector://usuario:contraseña@localhost:3306/gbif_biodiversidad?charset=utf8mb4
```

No copiar una contraseña real en ejemplos o documentación pública.

## 6. Resolución de URL

El módulo importa `make_url` de SQLAlchemy para analizar y validar la estructura de las URL. La función `url_base_datos()` es la interfaz que utiliza `database.py` para obtener la conexión efectiva, aplicando la prioridad de configuración descrita.

La decisión de conexión queda centralizada en este módulo.

## 7. Ejemplos de `.env`

### SQLite

```dotenv
DB_URL=sqlite:///datos/gbif_biodiversidad.sqlite
```

### MySQL mediante URL completa

```dotenv
DB_URL=mysql+mysqlconnector://root:CAMBIAR_CLAVE@localhost:3306/gbif_biodiversidad?charset=utf8mb4
```

### MySQL mediante variables separadas

```dotenv
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=CAMBIAR_CLAVE
DB_NAME=gbif_biodiversidad
```

Si se define `DB_URL`, tiene prioridad sobre las piezas individuales.

## 8. Relación con `database.py`

`database.py` importa `url_base_datos()` y la utiliza cuando necesita crear el motor por primera vez.

`db_config.py` no crea sesiones ni ejecuta consultas. Su responsabilidad es devolver la configuración de conexión.

## 9. Ideas para explicar en clase

- La configuración no debe estar mezclada con la lógica de negocio.
- Las variables de entorno permiten cambiar de entorno sin cambiar el código.
- `quote_plus()` evita errores al construir URLs con contraseñas que contienen caracteres reservados.
- La ruta SQLite se ancla a la raíz del proyecto.
- La selección entre MySQL y SQLite se centraliza en un único punto.

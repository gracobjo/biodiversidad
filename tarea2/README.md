# Tarea 2 — Biodiversidad: GBIF y base de datos local

Aplicación de consola en Python que combina dos fuentes:

1. **API externa:** GBIF proporciona el catálogo taxonómico y las ocurrencias.
2. **Base local:** SQLite conserva las ocurrencias que el usuario decide importar, sus notas y su estado de revisión.

No incluye interfaz gráfica. El menú de texto permite realizar las operaciones CRUD sobre las copias guardadas localmente. Borrar una fila local no borra el registro original de GBIF.

Para una explicación del flujo, de todos los archivos Python y de cómo empezar a desarrollarlo, consulta la [Guía de desarrollo](DESARROLLO.md).

## Requisitos

- Python 3.10 o posterior.
- Acceso a Internet para consultar GBIF.
- Las dependencias de `requirements.txt`.

## Instalación y ejecución en Windows

Desde PowerShell, entra en esta carpeta:

```powershell
cd tarea2
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

La aplicación crea `data/tarea2.sqlite` y la tabla `occurrences` la primera vez que se ejecuta. Si ya existe una base de la versión anterior, añade la columna `review_status` con el valor `pending` sin borrar las filas existentes. La base queda dentro de esta carpeta y está excluida del control de versiones.

Para ejecutar las pruebas automatizadas:

```powershell
python -m unittest discover -s tests -v
```

Las pruebas usan SQLite en memoria y respuestas HTTP simuladas; no necesitan Internet ni modifican la base de uso.
Para ver qué verifica cada prueba y cómo ejecutar una sola, consulta [PRUEBAS.md](PRUEBAS.md).

## Flujo de uso

1. Seleccionar **Consultar GBIF e importar varias ocurrencias**.
2. Escribir un nombre científico, por ejemplo `Cervus elaphus`.
3. Elegir el resultado taxonómico que se desea usar.
4. Indicar país (por defecto `ES`) y, si se quiere, un año.
5. Elegir uno o más registros de GBIF, o escribir `todos` para elegir los resultados recuperados.
6. Usar el menú para buscar registros locales, editar una nota o cambiar el estado de revisión.

La aplicación pagina en grupos de 20 y limita cada importación a las primeras 60 ocurrencias. El total que comunica GBIF puede ser mayor; los resultados posteriores al tope no se ofrecen en esta versión. Las claves ya guardadas se omiten.

## CRUD implementado

| Operación | Menú | Qué hace |
|---|---|---|
| **Create** | 1 | Crea copias locales de una o varias ocurrencias seleccionadas en GBIF. |
| **Read** | 2 y 3 | Busca/lista por nombre científico, país y año, o muestra un registro por su clave GBIF. |
| **Update** | 4 y 5 | Cambia la nota o el estado (`pending`, `reviewed`, `discarded`) sin alterar los datos publicados por GBIF. |
| **Delete** | 6 | Borra la copia local tras confirmación; no elimina datos de GBIF. |

La clave primaria `occurrence_key` es la `key` de GBIF. Si se intenta importar la misma ocurrencia dos veces, la aplicación lo comunica en vez de crear un duplicado.

## API utilizada

- Búsqueda taxonómica exacta: `GET https://api.gbif.org/v2/taxon/search/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c`
  - Parámetros: `q`, `searchType=EXACT`, `searchContent=SCIENTIFIC`, `limit=10`.
- Búsqueda de ocurrencias: `GET https://api.gbif.org/v1/occurrence/search`
  - Parámetros: `taxonKey`, `country`, `hasCoordinate=true`, `limit`, `offset`; `year` es opcional.
  - La aplicación pagina con 20 resultados por petición y limita una importación a 60; el endpoint permite hasta 300 por página.

No se requieren credenciales ni claves privadas.

## Estructura

```text
tarea2/
├── app.py                 # Menú de consola
├── database.py            # Motor SQLite y creación de la tabla
├── gbif_client.py         # Consultas HTTP a GBIF
├── models.py              # Modelo ORM Occurrence
├── repository.py          # CRUD con SQLAlchemy
├── requirements.txt
├── tests/
│   └── test_crud.py       # Pruebas locales y de parámetros HTTP
└── data/                  # Se crea al ejecutar; contiene la base SQLite
```

## Arquitectura resumida

`app.py` recibe la opción del usuario. Para importar, `gbif_client.py` consulta primero el catálogo taxonómico y después pagina las ocurrencias. `repository.py` convierte cada resultado elegido en un objeto del modelo ORM declarado en `models.py`; SQLAlchemy lo guarda en SQLite mediante una sesión transaccional. En lectura, el repositorio devuelve objetos `Occurrence` que el menú presenta en consola o filtra por nombre, país y año.

El campo `raw_json` conserva el registro original de GBIF. Las columnas separadas (`scientific_name`, `country_code`, `year` y coordenadas, entre otras) permiten consultar los datos importantes sin volver a interpretar todo el JSON. Las notas y `review_status` (`pending` inicialmente) son propios de la aplicación y se pueden actualizar sin sobrescribir el contenido de GBIF.

## Base de datos alternativa

Por defecto se usa SQLite. Opcionalmente, `TAREA2_DB_URL` puede apuntar a otra base compatible con SQLAlchemy. Por ejemplo, para usar otro archivo SQLite:

```powershell
$env:TAREA2_DB_URL = "sqlite:///./data/pruebas.sqlite"
python app.py
```

Para esta entrega no hace falta configurar una base remota.

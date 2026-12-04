# Tarea 2 — Biodiversidad: GBIF y base de datos local

Aplicación de consola en Python que combina dos fuentes:

1. **API externa:** GBIF proporciona el catálogo taxonómico y las ocurrencias.
2. **Base local:** SQLite conserva las ocurrencias que el usuario decide importar, sus notas y su estado de revisión.

No incluye interfaz gráfica. El menú de texto permite realizar las operaciones CRUD sobre las copias guardadas localmente. Borrar una fila local no borra el registro original de GBIF.

Para una explicación del flujo, de todos los archivos Python y de cómo empezar a desarrollarlo, consulta la [Guía de desarrollo](DESARROLLO.md).
La carpeta incluye también los [requisitos](REQUISITOS.md), los
[casos de uso](CASOS_DE_USO.md), los [diagramas](UML.md) y la
[guía de pruebas](PRUEBAS.md), adaptados a esta aplicación de consola.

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
2. Elegir por número un nombre científico de las ocurrencias guardadas, o
   pulsar `0` para escribir otro, por ejemplo `Cervus elaphus`. Si la base
   está vacía, se solicita directamente el nombre.
3. Elegir el resultado taxonómico que se desea usar.
4. Elegir el alcance taxonómico: **1** para los resultados relacionados de GBIF
   o **2** para el taxón aceptado exacto; **0** cancela la importación.
5. Indicar país (por defecto `ES`) y, si se quiere, un año.
6. Elegir uno o más registros de GBIF, o escribir `todos` para elegir los resultados mostrados.
7. Usar el menú para buscar registros locales, editar una nota o cambiar el estado de revisión.

La aplicación pagina en grupos de 20 y limita cada importación a las primeras 60 ocurrencias. El total que comunica GBIF puede ser mayor; los resultados posteriores al tope no se ofrecen en esta versión. Las claves ya guardadas se omiten.

El submenú contiene los nombres distintos de **todas** las ocurrencias locales,
no un catálogo completo de especies. Después de elegir un nombre se consulta
GBIF y se selecciona el taxón; `0` cancela en esa segunda lista. Los nombres
guardados pueden no tener una coincidencia exacta en GBIF.

GBIF puede incluir sinónimos y subespecies en sus resultados. Por ejemplo, en
el Backbone usado por esta aplicación, `Canis familiaris` se acepta como
`Canis lupus familiaris`, dentro de `Canis lupus`. En el modo 1 se muestra el
nombre aceptado cuando es distinto del nombre de la cita. En el modo 2 se
comparan las claves del taxón aceptado, incluidos los sinónimos, y se excluyen
subespecies y registros sin clave comprobable. Si se selecciona un sinónimo,
la consulta usa su clave aceptada.

El filtro exacto se aplica **después** de recuperar hasta 60 registros: el
recuento total de GBIF no está filtrado y puede haber más coincidencias exactas
fuera de esos resultados. El filtro sigue la clasificación de GBIF y no
verifica la identificación biológica; para incluir el lobo ibérico u otras
subespecies, utiliza el modo 1 y revisa las citas.

### Ejemplo: lobo y perro doméstico

1. En el menú principal selecciona **1**. Elige `Canis lupus` en la lista
   local o escribe ese nombre con la opción **0**. El número asignado en la
   lista depende de los nombres guardados.
2. Selecciona el taxón `Canis lupus` devuelto por GBIF. En **Alcance
   taxonómico**, elige **1** para revisar también subespecies y nombres
   relacionados, o **2** para el taxón aceptado exacto.
3. En modo 1, una cita puede aparecer como `Canis familiaris` con nombre
   aceptado `Canis lupus familiaris`. En modo 2 se excluye cuando GBIF asigna
   esa clave aceptada de subespecie. Por ejemplo, esto ocurre en el
   [registro 6252900205 de GBIF](https://www.gbif.org/occurrence/6252900205).
4. Revisa las citas mostradas y elige sus números o `todos`. Ningún modo
   corrige identificaciones erróneas ni garantiza distinguir animales
   domésticos si GBIF los identifica como el taxón exacto.

El filtro solo afecta a la importación actual: no modifica ni borra registros
importados anteriormente. Para borrar una copia local existente utiliza la
opción **6** del menú y confirma su clave GBIF.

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

# 14. Pestaña Galería (`src/gui/pestana_galeria.py`)

## 1. Objetivo del módulo

El módulo `src/gui/pestana_galeria.py` implementa la pestaña **Galería** de la aplicación de biodiversidad.

Su finalidad es mostrar las fotografías asociadas a las ocurrencias almacenadas en la base de datos. Usa los mismos filtros que Consultar. El mapa de la ventana está en [16_ventana_tkinter.md](./16_ventana_tkinter.md).

Permite:

- Filtrar las ocurrencias por especie.
- Filtrar por país.
- Establecer un intervalo temporal.
- Seleccionar una comunidad autónoma.
- Aplicar filtros de calidad.
- Limitar los resultados a especies amenazadas.
- Aplicar restricciones relacionadas con las licencias.
- Visualizar las fotografías mediante miniaturas.
- Navegar por páginas de imágenes.
- Consultar los datos de cada fotografía.
- Abrir la ficha de la ocurrencia en GBIF.
- Abrir la imagen original.

La galería utiliza fotografías de tipo `StillImage`.

**Importante:** la pestaña no realiza una nueva consulta de ocurrencias a la API de GBIF. Recupera las ocurrencias de la base de datos y utiliza la información multimedia que se conserva en `raw_json`.

Después descarga las miniaturas desde el servicio de imágenes de GBIF o, si es necesario, desde la dirección original de la fotografía.

---

## 2. Arquitectura y flujo general

La galería interviene en varias partes de la aplicación:

```text
Usuario
   |
   v
PestanaGaleria
(pestana_galeria.py)
   |
   +-------------------------+
   |                         |
   v                         v
Filtros de consulta      Catálogo taxonómico
   |                         |
   v                         |
ControlesConsulta            |
   |                         |
   v                         |
parametros_consulta()        |
   |                         |
   v                         |
BiodiversidadRepository      |
   |                         |
   v                         |
Base de datos                |
   |                         |
   v                         |
Ocurrencias con raw_json     |
   |                         |
   v                         |
medias_still()               |
   |                         |
   v                         |
Filtro de licencias          |
   |                         |
   v                         |
Lista de fotografías         |
   |                         |
   v                         |
Paginación                   |
   |                         |
   v                         |
ThreadPoolExecutor           |
   |                         |
   v                         |
cargar_miniatura()           |
   |                         |
   v                         |
Caché local de imágenes     |
   |                         |
   v                         |
Image / ImageTk              |
   |                         |
   v                         |
Miniaturas en Tkinter        |
```

La arquitectura separa cuatro responsabilidades:

1. `pestana_galeria.py`: interfaz, filtros y coordinación.
2. `galeria_imagenes.py`: gestión de fotografías y licencias.
3. `gui/hilos.py`: ejecución de operaciones en segundo plano.
4. `repository.py`: recuperación de las ocurrencias almacenadas.

---

## 3. Imports y dependencias

### 3.1. Bibliotecas estándar

**logging**

Permite registrar errores relacionados con la carga y visualización de imágenes.

Se utiliza mediante:

```python
logger = logging.getLogger(__name__)
```

Por ejemplo, si Pillow no puede mostrar una miniatura, se registra el error.

**webbrowser**

Permite abrir direcciones web en el navegador predeterminado.

Se utiliza para:

- Abrir la ficha de una ocurrencia en GBIF.
- Abrir la fotografía original.

**pathlib.Path**

Se utiliza para trabajar con rutas de archivos.

Por ejemplo, `cargar_miniatura()` devuelve una ruta `Path` hacia el archivo almacenado en la caché.

**typing**

Se importa `Any` para trabajar con estructuras de datos flexibles.

### 3.2. Tkinter

Se utilizan:

- `tkinter`: variables, ventanas, lienzos y otros componentes.
- `messagebox`: mensajes de error.
- `ttk`: botones, etiquetas, paneles, selectores y barras de desplazamiento.

La galería utiliza `tk.Toplevel` para abrir una ventana independiente con los detalles de cada fotografía.

### 3.3. Pillow

Se importan:

```python
from PIL import Image, ImageTk
```

Pillow permite trabajar con imágenes.

- `Image` abre, transforma y redimensiona imágenes.
- `ImageTk` convierte una imagen de Pillow en un objeto que Tkinter puede mostrar.

La diferencia es importante: Pillow procesa la imagen, mientras que `ImageTk.PhotoImage` permite incorporarla a la interfaz.

### 3.4. Módulos internos

De `galeria_imagenes.py` se importan:

```python
autor_media
cargar_miniatura
licencia_media
medias_still
```

De `gui.comun`:

```python
leyenda_uicn
ControlesConsulta
destino_en_uso
parametros_consulta
pintar_etiqueta_uicn
```

De `gui.hilos`:

```python
TareaEnSegundoPlano
```

También se utilizan:

- `Ocurrencia`, de `models.py`.
- `BiodiversidadRepository`, de `repository.py`.

---

## 4. Constantes del módulo

Al comienzo del archivo se definen:

```python
TAMANO_PAGINA = 48
COLUMNAS = 6
```

Estas constantes controlan la presentación de las fotografías.

| Constante | Valor | Función |
|---|---:|---|
| `TAMANO_PAGINA` | 48 | Número máximo de fotografías por página. |
| `COLUMNAS` | 6 | Número de columnas de la cuadrícula. |

Por tanto, una página completa contiene:

```text
6 columnas × 8 filas = 48 fotografías
```

También se crea:

```python
logger = logging.getLogger(__name__)
```

para registrar errores del módulo.

---

## 5. Función auxiliar `_imagen_tk()`

Su definición es:

```python
def _imagen_tk(
    ruta: Path,
    master: tk.Misc,
    *,
    escala: int = 1
) -> ImageTk.PhotoImage:
```

### Parámetros

- `ruta`: ruta del archivo de imagen.
- `master`: componente Tkinter que será propietario de la imagen.
- `escala`: factor de ampliación.

### Funcionamiento

Primero abre la imagen:

```python
with Image.open(ruta) as imagen:
```

Si la escala es distinta de 1, modifica sus dimensiones:

```python
imagen = imagen.resize(
    (
        imagen.width * escala,
        imagen.height * escala
    ),
    Image.Resampling.LANCZOS
)
```

Finalmente devuelve:

```python
ImageTk.PhotoImage(imagen, master=master)
```

### Ejemplo

Para una miniatura de 200 × 200 píxeles:

```python
img = _imagen_tk(ruta, marco)
```

se mantiene el tamaño original.

Para mostrarla ampliada:

```python
img = _imagen_tk(ruta, ventana, escala=2)
```

se obtiene una imagen de 400 × 400 píxeles, si la imagen original tenía esas dimensiones.

**Concepto importante:** `PhotoImage` debe conservar una referencia en Python. Si se pierde esa referencia, Tkinter puede dejar de mostrar la imagen.

Por eso la clase mantiene:

```python
self._fotos_tk
```

como una lista de imágenes cargadas.

---

## 6. Clase principal `PestanaGaleria`

La clase principal es:

```python
class PestanaGaleria:
```

Su título es:

```python
titulo = "Galería"
```

Representa la pestaña gráfica de la galería.

### 6.1. Constructor `__init__()`

Recibe:

- `padre`: contenedor Tkinter donde se construirá la pestaña.
- `ctx`: contexto compartido de la aplicación.

Inicializa:

```python
self.ctx = ctx
self.marco = padre
self.tarea = TareaEnSegundoPlano(ctx)
```

Después crea los atributos de trabajo:

| Atributo | Función |
|---|---|
| `ctx` | Contexto compartido. |
| `marco` | Contenedor gráfico. |
| `tarea` | Gestión de tareas secundarias y cancelación. |
| `_fotos` | Fotografías encontradas y permitidas. |
| `_pagina` | Número de página actual. |
| `_fotos_tk` | Referencias a las imágenes mostradas por Tkinter. |

Inicializa la interfaz mediante:

```python
self._construir()
```

Y se suscribe al evento:

```python
self.ctx.suscribir(
    "catalogo_listo",
    lambda **_: self._rellenar_especies()
)
```

Esto significa que cuando la aplicación termina de cargar el catálogo taxonómico, la galería actualiza sus opciones de especies.

---

## 7. Construcción de la interfaz: `_construir()`

Este método crea todos los controles de la pestaña.

La interfaz se divide en tres zonas:

1. Filtros.
2. Barra de acciones y navegación.
3. Cuadrícula de fotografías.

### 7.1. Filtro de especie

Se crea una variable:

```python
self.var_especie = tk.StringVar(
    value="Todas las especies"
)
```

Y un `Combobox`:

```python
self.cb_especie = ttk.Combobox(...)
```

El usuario puede seleccionar una especie concreta o mantener todas las especies.

También existe una etiqueta:

```python
self.lbl_uicn
```

que muestra la categoría UICN asociada a la especie seleccionada.

### 7.2. Filtro de país

Se utiliza:

```python
self.var_pais = tk.StringVar(value="ES + PT")
```

El selector permite elegir:

- Todos.
- ES + PT.
- ES.
- PT.

La opción inicial es España y Portugal.

### 7.3. Filtros temporales

Se crean dos variables:

```python
self.var_desde = tk.StringVar(value="2015")
self.var_hasta = tk.StringVar(value="2025")
```

Permiten indicar los años o fechas inicial y final.

Se aceptan formatos como:

```text
2015
```

o:

```text
2018-03-01
```

La validación y conversión se realizan posteriormente en `parametros_consulta()`.

### 7.4. Filtro de comunidad autónoma

Se crea:

```python
self.var_comunidad
```

Su valor inicial es:

```text
Todas las comunidades
```

Las opciones se actualizan desde la base de datos.

### 7.5. Filtros de calidad y taxonomía

La galería incorpora varias casillas de verificación:

| Variable | Etiqueta | Valor inicial |
|---|---|---|
| `var_solo_lobo` | Excluir perro doméstico | False |
| `var_excluir_graves` | Excluir problemas graves | False |
| `var_excluir_duplicados` | Excluir duplicados probables | False |
| `var_solo_amenazadas` | Solo amenazadas (CR, EN, VU) | False |
| `var_excluir_domesticas` | Excluir especies domésticas | False |
| `var_excluir_retirados` | Excluir retirados | True |
| `var_uso_comercial` | Solo uso comercial | False |

Hay que tener en cuenta que el texto de la casilla `var_solo_lobo` dice "Excluir perro doméstico", aunque internamente el parámetro se denomina `solo_lobo`.

La intención es aplicar el criterio de lobo silvestre y excluir los registros correspondientes al perro doméstico.

### 7.6. Información sobre licencias

Se muestra un mensaje:

```text
Deja fuera CC BY-NC, otras licencias y las desconocidas.
Las fotos CC BY-NC tampoco se muestran.
```

Cuando se activa el uso comercial, se restringe la selección a las licencias CC0 y CC BY.

### 7.7. Leyenda UICN

Se muestra:

```python
leyenda_uicn()
```

La función proporciona la explicación de los colores y categorías UICN utilizados en la interfaz.

### 7.8. Barra de acciones

Se crean los siguientes botones:

| Botón | Método |
|---|---|
| Cargar fotos | `cargar()` |
| Cancelar | `self.tarea.cancelacion.set` |
| Quitar filtros | `quitar_filtros()` |
| Anterior | `_paginar(-1)` |
| Siguiente | `_paginar(1)` |

También se crea una etiqueta que informa sobre el destino de la base de datos:

```python
destino_en_uso()
```

### 7.9. Cuadrícula de imágenes

Se crea un `Canvas` con una barra de desplazamiento vertical.

Dentro se introduce:

```python
self.marco_fotos = ttk.Frame(self.lienzo)
```

Este marco contendrá las miniaturas.

La barra permite desplazarse cuando las imágenes ocupan más espacio que el disponible en la ventana.

---

## 8. Preparación de filtros: `_controles()`

Este método recoge los valores actuales de la interfaz y crea un objeto:

```python
ControlesConsulta
```

Ejemplo:

```python
return ControlesConsulta(
    especie=self.var_especie.get(),
    pais=self.var_pais.get(),
    desde=self.var_desde.get(),
    hasta=self.var_hasta.get(),
    comunidad=self.var_comunidad.get(),
    limite="5000",
    solo_lobo=self.var_solo_lobo.get(),
    mapa_taxones=self.ctx.estado.mapa_taxones,
    excluir_graves=self.var_excluir_graves.get(),
    excluir_duplicados=self.var_excluir_duplicados.get(),
    solo_amenazadas=self.var_solo_amenazadas.get(),
    excluir_domesticas=self.var_excluir_domesticas.get(),
    excluir_retirados=self.var_excluir_retirados.get(),
    uso="comercial" if self.var_uso_comercial.get() else "todo",
)
```

### ¿Por qué se utiliza `ControlesConsulta`?

Porque permite reutilizar la misma estructura de filtros que la pestaña Consultar.

Así se evita crear una clase diferente para cada pestaña.

### Un detalle importante: el límite

La galería utiliza:

```python
limite="5000"
```

Esto establece un máximo de 5.000 ocurrencias recuperadas para buscar fotografías.

No significa que se descarguen automáticamente 5.000 imágenes.

El número final de fotografías depende de:

- Cuántas ocurrencias devuelve la consulta.
- Cuántas tienen fotografías `StillImage`.
- Cuántas cumplen las reglas de licencia.

---

## 9. Actualización de catálogos

### 9.1. `poner_paises()`

Recibe una lista de países y actualiza las opciones del selector.

Intenta conservar el país que ya estaba seleccionado.

Si ya no existe entre las opciones, selecciona el primero disponible.

### 9.2. `actualizar_comunidades()`

Actualiza las comunidades autónomas.

Puede recibir:

- `repo_existente`: un repositorio ya creado.
- `comunidades`: una lista previamente calculada.

Si no recibe una lista de comunidades, consulta el repositorio.

Utiliza:

```python
repo.listar_comunidades(paises=None)
```

Si recibe un repositorio existente, reutiliza la sesión que ya tiene.

En caso contrario, abre una sesión mediante:

```python
with self.ctx.sesion() as session:
```

### 9.3. `aplicar_especies()`

Construye las opciones del selector de especies:

```python
nombres = [
    "Todas las especies",
    *sorted(self.ctx.estado.mapa_taxones)
]
```

Después actualiza el `Combobox`.

También actualiza la etiqueta UICN:

```python
pintar_etiqueta_uicn(
    self.lbl_uicn,
    self.ctx.estado.iucn_por_etiqueta.get(
        self.var_especie.get()
    )
)
```

### 9.4. `_rellenar_especies()`

Agrupa dos operaciones:

```python
self.aplicar_especies()
self.actualizar_comunidades()
```

Se ejecuta cuando llega el evento `catalogo_listo`.

---

## 10. Restablecimiento de filtros: `quitar_filtros()`

Este método devuelve la interfaz a sus valores iniciales.

Restablece:

- Especie: todas.
- País: ES + PT, si está disponible.
- Desde: 2015.
- Hasta: 2025.
- Comunidad: todas.
- Filtro del lobo: desactivado.
- Problemas graves: desactivado.
- Duplicados: desactivado.
- Amenazadas: desactivado.
- Domésticas: desactivado.
- Uso comercial: desactivado.
- Retirados: activado.

Finalmente limpia la etiqueta UICN.

**Importante:** quitar los filtros no ejecuta la búsqueda automáticamente. El usuario debe pulsar Cargar fotos.

---

## 11. Inicio de la carga: `cargar()`

Es el método que inicia el proceso principal de la galería.

Primero desactiva el botón Cargar fotos:

```python
self.btn_cargar.configure(state="disabled")
```

Después activa Cancelar:

```python
self.btn_cancelar.configure(state="normal")
```

Actualiza el mensaje:

```text
Buscando ocurrencias con foto...
```

Finalmente inicia la tarea:

```python
self.tarea.iniciar(self._worker_cargar)
```

La búsqueda se realiza en un hilo secundario.

Esto evita bloquear la ventana mientras se consultan las ocurrencias.

---

## 12. Búsqueda de ocurrencias: `_worker_cargar()`

Es uno de los métodos más importantes del módulo.

Se ejecuta en segundo plano.

### 12.1. Conversión de los filtros

Primero obtiene los parámetros:

```python
parametros = parametros_consulta(
    self._controles()
)
```

Esta función transforma `ControlesConsulta` en un diccionario con los argumentos necesarios para consultar el repositorio.

Entre ellos:

- Países.
- Años.
- Fechas.
- Comunidad.
- Identificador taxonómico.
- Filtro del lobo.
- Exclusiones de calidad.
- Licencia.
- Límite de registros.

### 12.2. Consulta a la base de datos

Abre una sesión:

```python
with self.ctx.sesion() as session:
```

Crea el repositorio:

```python
repo = BiodiversidadRepository(session)
```

Y ejecuta:

```python
ocurrencias = list(
    repo.buscar_ocurrencias(...)
)
```

La función `buscar_ocurrencias()` devuelve las ocurrencias que cumplen los filtros.

En este punto todavía no se han descargado las imágenes.

Se han recuperado los objetos `Ocurrencia` y sus datos asociados.

### 12.3. Recuperación de las fotografías

Después importa:

```python
from galeria_imagenes import foto_permitida
```

Inicializa:

```python
fotos = []
omitidas_nc = 0
```

Recorre todas las ocurrencias:

```python
for occ in ocurrencias:
```

Y obtiene sus imágenes mediante:

```python
medias_still(occ.raw_json)
```

Cada elemento multimedia se comprueba con:

```python
foto_permitida(
    licencia_media(media),
    parametros["uso"]
)
```

Si está permitido, se añade:

```python
fotos.append({
    "occ": occ,
    "media": media
})
```

Por tanto, cada fotografía queda asociada a:

- Su ocurrencia.
- Su información multimedia.

### 12.4. Fotografías omitidas

Cuando el usuario ha seleccionado uso comercial, el código cuenta las fotografías cuya licencia es CC BY-NC.

Utiliza:

```python
normalizar_licencia(
    licencia_media(media)
)
```

Si el resultado es:

```text
CC-BY-NC
```

incrementa:

```python
omitidas_nc += 1
```

Finalmente guarda:

```python
self._omitidas_nc = omitidas_nc
self._fotos = fotos
self._pagina = 0
```

Y solicita al hilo principal que muestre la primera página:

```python
self.ctx.en_principal(
    self._mostrar_pagina
)
```

### 12.5. Gestión de errores

Si se produce una excepción:

- Se muestra un mensaje de error.
- Se actualiza la etiqueta de estado.
- Se recupera el estado de los botones.

El bloque `finally` garantiza que se vuelvan a activar los controles, incluso cuando la búsqueda termina con un error.

---

## 13. Módulo `galeria_imagenes.py`

Este módulo contiene la lógica especializada para localizar, descargar, validar y almacenar fotografías.

Su responsabilidad es independiente de la interfaz gráfica.

### 13.1. Constantes

Se definen:

```python
CARPETA_CACHE = BASE_DIR / "datos" / "cache_imagenes"
TAMANO_MINIATURA = 200
```

Las miniaturas se guardan en:

```text
datos/cache_imagenes/
```

El tamaño objetivo es de 200 píxeles.

### 13.2. `md5_url()`

```python
def md5_url(url: str) -> str:
```

Calcula el hash MD5 de una dirección.

Utiliza:

```python
hashlib.md5(
    url.encode("utf-8")
).hexdigest()
```

Se utiliza para crear nombres de archivo deterministas y para construir la dirección del servicio de imágenes de GBIF.

No se utiliza como mecanismo de seguridad ni para proteger contraseñas.

### 13.3. `url_miniatura_gbif()`

```python
def url_miniatura_gbif(
    occurrence_key: int,
    identifier: str,
    ancho: int = TAMANO_MINIATURA
) -> str:
```

Construye la URL del servicio de imágenes de GBIF.

La estructura es:

```text
https://api.gbif.org/v1/image/cache/{ancho}x/occurrence/{id}/media/{md5}
```

Por ejemplo, el método recibe:

- Identificador de la ocurrencia.
- URL de la fotografía.
- Ancho deseado.

Calcula el hash de la URL original y construye la dirección que solicita la miniatura.

### 13.4. `ruta_cache()`

Recibe una clave y devuelve la ruta donde debe guardarse la imagen.

Primero crea la carpeta de caché:

```python
CARPETA_CACHE.mkdir(
    parents=True,
    exist_ok=True
)
```

Si la clave contiene una dirección o un separador de tipo `:`, calcula un hash para evitar nombres de archivo problemáticos.

Finalmente devuelve un archivo con extensión `.jpg`.

### 13.5. `medias_still()`

Esta función extrae las imágenes de una ocurrencia.

Recibe:

```python
raw_json: dict[str, Any] | None
```

Comprueba que exista información multimedia:

```python
media = raw_json.get("media") or []
```

Después recorre los elementos.

Solo admite:

```text
StillImage
```

Si el tipo está vacío, el elemento puede continuar pasando las comprobaciones.

Busca la dirección en:

```python
identifier
```

o, si no existe, en:

```python
references
```

Solo devuelve elementos cuya dirección empieza por `http`.

El resultado es una lista de diccionarios con los datos multimedia.

### 13.6. `licencia_incrustable()`

Comprueba si una licencia permite incorporar la imagen en la aplicación.

Acepta determinadas licencias:

- CC0.
- CC BY.
- CC BY-NC.

Rechaza:

- Licencias desconocidas.
- Todos los derechos reservados.
- CC BY-ND.
- CC BY-NC-ND.

Es importante no confundir esta comprobación con el uso comercial.

Una fotografía CC BY-NC puede ser incrustable en la galería bajo el modo general, pero no se muestra cuando se selecciona uso comercial.

### 13.7. `autor_media()`

Obtiene el autor de la fotografía.

Busca, por este orden:

1. `creator`.
2. `rightsHolder`.
3. `publisher`.

Si ninguno existe, devuelve:

```text
Autor no indicado
```

### 13.8. `foto_permitida()`

Recibe:

```python
licencia
uso
```

Primero comprueba:

```python
licencia_incrustable(licencia)
```

Si el uso es comercial, exige que la licencia normalizada sea:

```python
{"CC0", "CC-BY"}
```

Por tanto:

| Licencia | Uso general | Uso comercial |
|---|---|---|
| CC0 | Permitida | Permitida |
| CC BY | Permitida | Permitida |
| CC BY-NC | Permitida | No permitida |
| CC BY-ND | No permitida | No permitida |
| CC BY-NC-ND | No permitida | No permitida |
| Desconocida | No permitida | No permitida |

La aplicación aplica así una política conservadora de visualización.

### 13.9. `licencia_media()`

Extrae la licencia del elemento multimedia.

Prueba:

```python
license
```

y después:

```python
licence
```

Si no encuentra ninguna, devuelve:

```text
Licencia no indicada
```

### 13.10. `cargar_miniatura()`

Es la función que descarga y almacena físicamente la imagen.

Su firma es:

```python
def cargar_miniatura(
    occurrence_key: int,
    identifier: str,
    *,
    sesion: requests.Session | None = None,
    forzar: bool = False
) -> Path:
```

Parámetros:

- `occurrence_key`: identificador de la ocurrencia.
- `identifier`: dirección original de la fotografía.
- `sesion`: sesión HTTP opcional.
- `forzar`: obliga a descargar de nuevo la imagen.

#### Paso 1. Comprobar la caché

Construye la ruta:

```python
destino = ruta_cache(
    f"{occurrence_key}:{identifier}"
)
```

Si el archivo ya existe, tiene contenido y no se ha solicitado forzar la descarga, devuelve directamente esa ruta.

No necesita volver a descargar la imagen.

#### Paso 2. Preparar la conexión HTTP

Utiliza la sesión recibida o crea una nueva:

```python
http = sesion or requests.Session()
```

#### Paso 3. Intentar obtener la imagen

Prueba dos direcciones:

1. Miniatura del servicio de GBIF.
2. Dirección original de la fotografía.

```python
for url in (
    url_miniatura_gbif(...),
    identifier
):
```

Para cada dirección realiza:

```python
respuesta = http.get(
    url,
    timeout=40
)
```

Solo continúa si:

- El código HTTP es 200.
- Existe contenido.

#### Paso 4. Procesar la imagen

Pillow abre el contenido recibido:

```python
imagen = Image.open(
    io.BytesIO(respuesta.content)
).convert("RGB")
```

Después reduce la imagen para que quepa en un máximo de 200 × 200 píxeles:

```python
imagen.thumbnail(
    (TAMANO_MINIATURA, TAMANO_MINIATURA)
)
```

La operación conserva la proporción de la fotografía.

#### Paso 5. Guardar la imagen

Se crea la carpeta si es necesario y se guarda como JPEG:

```python
imagen.save(
    destino,
    format="JPEG",
    quality=85
)
```

Finalmente devuelve la ruta.

#### Paso 6. Gestión de errores

Si ninguna dirección funciona, genera un `RuntimeError`.

Esta función es fundamental porque permite que la galería utilice una caché local y no descargue repetidamente las mismas fotografías.

---

## 14. Paginación: `_paginar()` y `_mostrar_pagina()`

La galería no muestra todas las fotografías simultáneamente.

Utiliza páginas de 48 elementos.

### 14.1. `_paginar()`

Recibe:

```python
delta
```

Si el usuario pulsa Siguiente, recibe 1.

Si pulsa Anterior, recibe -1.

Actualiza:

```python
self._pagina = max(
    0,
    self._pagina + delta
)
```

Y llama a:

```python
self._mostrar_pagina()
```

### 14.2. `_mostrar_pagina()`

Este método prepara la cuadrícula de fotografías.

Primero elimina los elementos de la página anterior:

```python
for hijo in self.marco_fotos.winfo_children():
    hijo.destroy()
```

Después limpia las referencias visuales:

```python
self._fotos_tk.clear()
```

Calcula el comienzo de la página:

```python
inicio = self._pagina * TAMANO_PAGINA
```

Y obtiene el lote correspondiente:

```python
lote = self._fotos[
    inicio:inicio + TAMANO_PAGINA
]
```

Calcula el número total de páginas:

```python
total_pag = max(
    1,
    (len(self._fotos) + TAMANO_PAGINA - 1)
    // TAMANO_PAGINA
)
```

Actualiza la etiqueta de estado y habilita o deshabilita los botones Anterior y Siguiente.

### 14.3. Creación de espacios provisionales

Por cada fotografía crea un marco:

```python
marco = ttk.Frame(...)
```

Y coloca inicialmente:

```text
…
```

También muestra el nombre científico.

Las imágenes todavía no están descargadas.

Una vez creados los espacios, inicia:

```python
self.tarea.iniciar(
    self._worker_miniaturas,
    lote
)
```

---

## 15. Descarga paralela de miniaturas: `_worker_miniaturas()`

Este método descarga las miniaturas de la página actual.

Es una parte especialmente interesante del proyecto porque utiliza concurrencia.

### 15.1. Bibliotecas utilizadas

Importa:

```python
from concurrent.futures import (
    ThreadPoolExecutor,
    as_completed
)
```

También utiliza `time` para medir la duración.

### 15.2. Función interna `una()`

Dentro de `_worker_miniaturas()` existe una función:

```python
def una(indice, item):
```

Se encarga de descargar una miniatura.

Primero comprueba si se ha solicitado cancelar:

```python
if self.tarea.cancelada():
    return indice, item, None
```

Después recupera:

- La ocurrencia.
- El elemento multimedia.

Y ejecuta:

```python
cargar_miniatura(
    int(occ.occurrence_key),
    media["identifier"]
)
```

Si se produce un error, devuelve una ruta `None`.

### 15.3. ThreadPoolExecutor

Se crea:

```python
with ThreadPoolExecutor(max_workers=6) as pool:
```

Esto permite realizar hasta seis tareas de descarga simultáneamente.

Se envía una tarea por fotografía:

```python
futuros = [
    pool.submit(una, i, item)
    for i, item in enumerate(lote)
]
```

### 15.4. `as_completed()`

Se utiliza:

```python
for futuro in as_completed(futuros):
```

Esta función permite recoger los resultados conforme van terminando.

No es necesario esperar a que finalice la primera fotografía para mostrar las demás.

Por eso las miniaturas pueden aparecer progresivamente.

### 15.5. Comunicación con Tkinter

Cuando termina una descarga, se solicita al hilo principal que pinte la imagen:

```python
self.ctx.en_principal(
    lambda i=indice, it=item, r=ruta:
        self._pintar_una(i, it, r)
)
```

Se utilizan argumentos por defecto en la función lambda para conservar los valores de cada resultado.

Después publica el progreso:

```python
self.tarea.publicar_progreso(
    hechas,
    total,
    f"Miniatura {hechas}/{total}",
    self._progreso
)
```

### 15.6. Tiempo de carga

Se mide el tiempo total:

```python
segundos = round(
    time.perf_counter() - t0,
    2
)
```

Finalmente se solicita al hilo principal:

```python
self._fin_carga(segundos)
```

---

## 16. Presentación de una miniatura: `_pintar_una()`

Recibe:

- `indice`: posición de la fotografía.
- `item`: información de la ocurrencia y del medio.
- `ruta`: ruta local de la miniatura.

Primero comprueba que el índice sea válido.

Después elimina el contenido provisional del marco.

Si existe una ruta válida:

```python
img = _imagen_tk(ruta, marco)
```

Guarda la referencia:

```python
self._fotos_tk.append(img)
```

Y crea un botón con la imagen:

```python
ttk.Button(
    marco,
    image=img,
    command=lambda it=item: self._detalle(it)
)
```

Cuando el usuario pulsa la miniatura, se ejecuta `_detalle()`.

Si no se ha podido obtener la imagen, se muestra:

```text
(error)
```

Al final se muestra el nombre científico de la ocurrencia.

---

## 17. Actualización del progreso: `_progreso()`

Recibe:

- `valor`: tareas terminadas.
- `maximo`: tareas totales.
- `texto`: mensaje de progreso.

Actualiza la etiqueta:

```python
self.lbl_estado.configure(
    text=texto
)
```

Este método se ejecuta mediante el mecanismo de retorno al hilo principal.

Así se evita modificar directamente los componentes Tkinter desde un hilo secundario.

---

## 18. Finalización: `_fin_carga()`

Cuando termina la descarga de miniaturas:

1. Desactiva el botón Cancelar.
2. Actualiza el mensaje de estado.
3. Muestra el número de fotografías.
4. Indica la página actual.
5. Informa del tiempo de carga.

Por ejemplo:

```text
120 fotos. Página 1. Carga 4.25s.
```

El tiempo es ilustrativo; el valor real depende de la conexión, las imágenes y la caché.

---

## 19. Detalle de una fotografía: `_detalle()`

Este método se ejecuta cuando el usuario pulsa una miniatura.

Recibe el elemento:

```python
item
```

Y recupera:

```python
occ = item["occ"]
media = item["media"]
```

### 19.1. Ventana independiente

Crea:

```python
ventana = tk.Toplevel(self.marco)
```

Configura:

```python
ventana.title(
    occ.scientific_name or "Foto"
)
```

Y establece un tamaño inicial de:

```text
780 × 720
```

### 19.2. Autor y licencia

Obtiene:

```python
autor = autor_media(media)
licencia = licencia_media(media)
```

Estos datos se muestran en la ventana.

### 19.3. Información taxonómica

Busca la ficha taxonómica:

```python
ficha = self.ctx.estado.fichas_por_clave.get(
    int(occ.species_key or occ.taxon_key or 0)
)
```

De ella obtiene:

- Nombre común.
- Categoría UICN.

Si no existe ficha, estos datos quedan vacíos.

### 19.4. Carga de la imagen ampliada

Vuelve a utilizar:

```python
cargar_miniatura(...)
```

La función puede devolver la imagen desde la caché.

Para mostrarla ampliada utiliza:

```python
img = _imagen_tk(
    ruta,
    ventana,
    escala=2
)
```

Guarda la referencia en:

```python
self._fotos_tk
```

### 19.5. Información de la ocurrencia

La ventana muestra:

- Nombre científico.
- Nombre común, si existe.
- Categoría UICN global, si existe.
- Fecha.
- Comunidad autónoma.
- Provincia.
- Autor de la fotografía.
- Licencia.

La fecha se obtiene de:

```python
occ.event_date or occ.year or "—"
```

### 19.6. Abrir ficha GBIF

Se obtiene la dirección:

```python
url_gbif = (
    occ.gbif_url
    or f"https://www.gbif.org/occurrence/{occ.occurrence_key}"
)
```

El botón ejecuta:

```python
webbrowser.open(url_gbif)
```

### 19.7. Abrir fotografía original

El botón Abrir original ejecuta:

```python
webbrowser.open(
    media["identifier"]
)
```

Esto permite consultar la imagen original en su fuente.

---

## 20. Gestión de tareas: `gui/hilos.py`

La galería utiliza:

```python
TareaEnSegundoPlano
```

Esta clase proporciona un mecanismo reutilizable para ejecutar trabajos fuera del hilo principal.

### 20.1. Constructor

Recibe el contexto compartido y crea:

```python
self.cancelacion = threading.Event()
```

Este objeto permite solicitar la cancelación.

### 20.2. `iniciar()`

Recibe:

- Una función de trabajo.
- Los argumentos que debe recibir.

Limpia el evento de cancelación:

```python
self.cancelacion.clear()
```

Y crea un hilo:

```python
threading.Thread(
    target=trabajo,
    args=args,
    daemon=True
).start()
```

El hilo es demonio, por lo que no impide que el proceso termine cuando finaliza la aplicación.

### 20.3. `cancelada()`

Devuelve:

```python
self.cancelacion.is_set()
```

Permite comprobar si el usuario ha solicitado detener el trabajo.

### 20.4. `publicar_progreso()`

No modifica directamente Tkinter.

Envía la actualización al hilo principal mediante:

```python
self.contexto.en_principal(...)
```

---

## 21. Cancelación de las descargas

El botón Cancelar ejecuta:

```python
self.tarea.cancelacion.set
```

El evento se comprueba en `_worker_miniaturas()` y en la función interna `una()`.

Cuando se detecta la cancelación:

- Las tareas que todavía no han empezado pueden devolver `None`.
- El bucle que recoge los resultados deja de procesar nuevos resultados.
- El trabajo actual puede finalizar antes de que el hilo termine completamente.

**Matiz importante:** no es una cancelación forzosa de las peticiones HTTP que ya están ejecutándose. Una petición en curso puede continuar hasta que termine o alcance su timeout.

Además, la cancelación se utiliza principalmente durante la descarga de miniaturas. La consulta inicial de ocurrencias no comprueba el evento de cancelación.

---

## 22. Ejemplo completo de ejecución

Imaginemos que queremos consultar fotografías de lobo en España y Portugal entre 2018 y 2025.

### Paso 1. Abrir la pestaña

Se instancia:

```python
PestanaGaleria(padre, ctx)
```

La aplicación construye los filtros y la cuadrícula.

### Paso 2. Seleccionar los filtros

El usuario elige:

```text
Especie: Canis lupus
País: ES + PT
Desde: 2018
Hasta: 2025
```

También puede activar las exclusiones de calidad.

### Paso 3. Pulsar Cargar fotos

Se ejecuta:

```python
cargar()
```

Se inicia el hilo de búsqueda.

### Paso 4. Preparar parámetros

Se ejecuta:

```python
parametros_consulta(
    self._controles()
)
```

Se obtiene un diccionario con los filtros normalizados.

### Paso 5. Consultar la base de datos

Se abre una sesión SQLAlchemy y se ejecuta:

```python
repo.buscar_ocurrencias(...)
```

Se recuperan las ocurrencias que cumplen las condiciones, con un límite máximo de 5.000.

### Paso 6. Recuperar las fotografías

Para cada ocurrencia se examina:

```python
occ.raw_json
```

Se utiliza:

```python
medias_still()
```

para localizar las imágenes de tipo `StillImage`.

### Paso 7. Comprobar licencias

Se ejecuta:

```python
foto_permitida()
```

Solo las fotografías permitidas pasan a la lista final.

### Paso 8. Mostrar la primera página

Se ejecuta:

```python
_mostrar_pagina()
```

Se crean hasta 48 espacios para las miniaturas.

### Paso 9. Descargar miniaturas

Se ejecuta:

```python
_worker_miniaturas()
```

Se utilizan hasta seis trabajadores simultáneos.

Las imágenes se descargan desde GBIF o desde su dirección original y se guardan en la caché.

### Paso 10. Mostrar imágenes

Cada miniatura se convierte mediante:

```python
ImageTk.PhotoImage
```

Y se incorpora a la cuadrícula.

### Paso 11. Consultar detalles

Al pulsar una imagen se ejecuta:

```python
_detalle()
```

Se abre una ventana con la fotografía ampliada, autor, licencia y datos de la ocurrencia.

---

## 23. Diferencia entre Consultar y Galería

Las dos pestañas reutilizan los mismos criterios de búsqueda, pero tienen finalidades distintas.

| Característica | Consultar | Galería |
|---|---|---|
| Unidad principal | Ocurrencia | Fotografía asociada a una ocurrencia |
| Fuente inicial | Base de datos | Base de datos |
| Filtros | Geográficos, temporales y de calidad | Similares a Consultar |
| Resultado | Tabla de registros | Cuadrícula de miniaturas |
| Información multimedia | Indica si hay fotografía | Recupera y muestra las fotografías |
| Paginación | Tabla limitada por el usuario | 48 fotografías por página |
| Descarga de imágenes | No es su función principal | Sí |
| Caché de imágenes | No es su función principal | Sí |
| Detalle | Ficha de ocurrencia | Autor, licencia, fotografía y datos de ocurrencia |
| Acceso a GBIF | Ficha de ocurrencia | Ficha de ocurrencia y fotografía original |

La diferencia fundamental es que Consultar trabaja con registros, mientras que Galería trabaja con los elementos multimedia asociados a esos registros.

---

## 24. Conceptos de programación utilizados

| Concepto | Aplicación |
|---|---|
| Programación orientada a objetos | Clase `PestanaGaleria`. |
| Tkinter | Construcción de la interfaz. |
| StringVar y BooleanVar | Estado de los filtros. |
| Combobox | Selección de especies y países. |
| Canvas | Área desplazable de fotografías. |
| Toplevel | Ventana de detalle. |
| Pillow | Apertura y transformación de imágenes. |
| ImageTk | Integración de imágenes con Tkinter. |
| pathlib | Gestión de rutas de caché. |
| hashlib | Hash MD5 para nombres y URL. |
| requests | Descarga HTTP de imágenes. |
| Threading | Ejecución en segundo plano. |
| ThreadPoolExecutor | Descargas paralelas. |
| Event | Solicitud de cancelación. |
| Caché local | Reutilización de miniaturas descargadas. |
| SQLAlchemy | Consulta de ocurrencias almacenadas. |
| Patrón repositorio | Acceso a los registros mediante `BiodiversidadRepository`. |
| JSON | Recuperación de los metadatos multimedia desde `raw_json`. |

---

## 25. Guion para explicar el módulo al profesor

La pestaña Galería permite visualizar las fotografías asociadas a las ocurrencias de biodiversidad almacenadas en la base de datos.

La clase principal es `PestanaGaleria`, que construye los filtros, coordina la búsqueda y muestra las imágenes.

Para reutilizar la lógica de la pestaña Consultar, recoge los valores de la interfaz mediante un objeto `ControlesConsulta`. Después, `parametros_consulta()` transforma esos valores en los parámetros que necesita el repositorio.

La aplicación consulta las ocurrencias mediante `BiodiversidadRepository.buscar_ocurrencias()`. Una vez recuperadas, examina el campo `raw_json` de cada ocurrencia para localizar los elementos multimedia de tipo `StillImage`.

Antes de mostrar una fotografía, comprueba su licencia mediante `foto_permitida()`. De esta manera se aplican las restricciones de uso definidas por la aplicación.

Las fotografías se muestran en páginas de 48 elementos, distribuidos en seis columnas.

Para descargar las miniaturas se utiliza `ThreadPoolExecutor` con un máximo de seis trabajadores simultáneos. La función `cargar_miniatura()`, del módulo `galeria_imagenes.py`, intenta obtener primero la imagen desde el servicio de GBIF y después desde la dirección original.

Las imágenes se guardan en una caché local, de modo que no es necesario descargarlas de nuevo cuando ya están disponibles.

Finalmente, Pillow procesa las imágenes y `ImageTk` permite mostrarlas dentro de Tkinter. Si el usuario pulsa una miniatura, se abre una ventana con la fotografía ampliada, el autor, la licencia y los datos de la ocurrencia.

La arquitectura separa la interfaz, la gestión de imágenes, el acceso a la base de datos y la ejecución en segundo plano.

---

## 26. Resumen final

El módulo `pestana_galeria.py` permite explorar visualmente las fotografías asociadas a las ocurrencias almacenadas.

Sus principales responsabilidades son:

1. Construir los filtros de la galería.
2. Reutilizar `ControlesConsulta` y `parametros_consulta()`.
3. Recuperar ocurrencias desde la base de datos.
4. Extraer fotografías `StillImage` de `raw_json`.
5. Aplicar las restricciones de licencia.
6. Organizar las fotografías en páginas de 48.
7. Descargar miniaturas en paralelo.
8. Guardar las imágenes en una caché local.
9. Mostrar las imágenes con Pillow y Tkinter.
10. Consultar los detalles de cada fotografía.
11. Abrir la ficha de GBIF y la imagen original.

**Idea clave para recordar:** la galería no descarga de nuevo las ocurrencias desde GBIF. Utiliza las ocurrencias ya almacenadas, extrae sus metadatos multimedia de `raw_json` y descarga únicamente las imágenes que necesita mostrar.

La combinación de caché, paginación y descargas paralelas permite que la galería sea más eficiente y que la interfaz no quede bloqueada durante la carga.
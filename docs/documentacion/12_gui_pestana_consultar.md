# 12. Pestaña Consultar (`src/gui/pestana_consultar.py`)

## 1. Objetivo del módulo

El módulo `src/gui/pestana_consultar.py` implementa la pestaña **Consultar** de la aplicación de biodiversidad.

Su función principal es permitir al usuario consultar las ocurrencias de especies que ya están almacenadas en la base de datos. Solo lee. El mapa de la ventana y el resto de pestañas está en [16_ventana_tkinter.md](./16_ventana_tkinter.md).

Desde esta pestaña podemos:

- Seleccionar una especie.
- Filtrar por país y territorio.
- Establecer un intervalo de fechas.
- Aplicar filtros relacionados con la calidad de los datos.
- Consultar los registros que cumplen las condiciones.
- Visualizar los resultados en una tabla.
- Consultar la ficha individual de una ocurrencia.
- Abrir fotografías y fichas de GBIF.
- Exportar los resultados a CSV y JSON.
- Generar un mapa HTML.
- Consultar un resumen territorial de los registros.

Es importante comprender que esta pestaña **no realiza directamente consultas a la API de GBIF**. Trabaja con los datos que previamente se han descargado y almacenado en nuestra base de datos.

La consulta se realiza mediante la clase `BiodiversidadRepository`.

---

## 2. Relación con la arquitectura de la aplicación

La pestaña Consultar forma parte de la interfaz gráfica y utiliza los componentes de acceso a datos desarrollados en otros módulos.

El flujo general es:

```text
Usuario
  |
  v
Pestaña Consultar
(pestana_consultar.py)
  |
  v
Preparación de filtros
(_controles)
  |
  v
Ejecución de consulta
(ejecutar_consulta)
  |
  v
Hilo secundario
  |
  v
Sesión de SQLAlchemy
  |
  v
BiodiversidadRepository
  |
  v
Base de datos
  |
  v
Resultados
  |
  v
Tabla de Tkinter
```

La pestaña no contiene directamente las instrucciones SQL de consulta. Esa responsabilidad corresponde al repositorio.

Esto permite separar:

- La interfaz gráfica.
- La lógica de preparación de filtros.
- El acceso a los datos.
- La persistencia en la base de datos.

### Relación con otros módulos

| Módulo | Responsabilidad |
|---|---|
| `gui/app.py` | Crea la ventana principal y las pestañas. |
| `gui/comun.py` | Contiene funciones y componentes compartidos por la interfaz. |
| `repository.py` | Ejecuta las consultas sobre la base de datos. |
| `models.py` | Define los modelos ORM. |
| `exportacion_gbif.py` | Contiene funciones de exportación. |
| `kpis/filtros.py` | Contiene lógica relacionada con filtros y calidad. |
| `kpis/publicadores.py` | Proporciona información relacionada con publicadores. |
| `kpis/atipicos.py` | Contiene lógica para identificar valores atípicos. |

---

## 3. Imports y dependencias

El módulo utiliza diferentes bibliotecas y módulos internos.

### 3.1. Bibliotecas estándar

**threading**

Permite ejecutar determinadas operaciones en hilos secundarios.

Se utiliza para evitar que las consultas a la base de datos bloqueen la interfaz gráfica.

**webbrowser**

Permite abrir direcciones web en el navegador predeterminado.

Se utiliza, por ejemplo, para abrir una ficha de GBIF o un mapa HTML.

**pathlib.Path**

Permite trabajar con rutas de archivos y directorios de forma independiente del sistema operativo.

**typing**

Proporciona anotaciones de tipos, como `Any` y `Sequence`.

### 3.2. Tkinter

Se utilizan componentes de Tkinter:

- `tkinter`: elementos básicos de la interfaz.
- `messagebox`: ventanas de información, advertencia y error.
- `ttk`: componentes con estilos, como `Treeview`, `Combobox` y otros controles.

### 3.3. Módulos internos

**Exportación**

Se utilizan:

- `CARPETA_SALIDAS`
- `exportar_csv`
- `exportar_json`
- `exportar_mapa_html`

Estas funciones permiten generar archivos a partir de los registros consultados.

**Componentes comunes**

Se importan funciones auxiliares de `gui.comun`, entre ellas las relacionadas con:

- Los controles de consulta.
- La preparación de parámetros.
- La presentación de información.
- Los filtros territoriales.
- Los mensajes de la interfaz.

**Modelo ORM**

Se importa `Ocurrencia`, que representa los registros de ocurrencias en la base de datos.

**Repositorio**

Se importa `BiodiversidadRepository`, que centraliza las operaciones de consulta sobre los datos almacenados.

---

## 4. Clase principal: `PestanaConsultar`

La clase principal del módulo es:

```python
class PestanaConsultar:
```

Esta clase representa la pestaña Consultar dentro de la ventana principal.

Recibe dos argumentos en su constructor:

- `padre`: contenedor Tkinter donde se mostrará la pestaña.
- `ctx`: contexto compartido de la aplicación.

El contexto permite acceder a información común, publicar eventos y comunicarse con otros componentes de la interfaz.

### 4.1. Constructor `__init__()`

El constructor inicializa los atributos necesarios y construye la interfaz.

Entre los atributos principales se encuentran:

| Atributo | Función |
|---|---|
| `_ocurrencias` | Conserva los registros recuperados para mostrarlos. |
| `_total_filtro` | Guarda el total de registros que cumplen los filtros. |
| `_orden_col` | Identifica la columna utilizada para ordenar. |
| `_orden_desc` | Indica el sentido del orden. |

También se inicializa la interfaz mediante:

```python
self._construir()
```

Por tanto, el constructor prepara el estado inicial y delega la construcción visual en otro método.

---

## 5. Construcción de la interfaz: `_construir()`

Este método crea los elementos visuales de la pestaña.

La interfaz se organiza en diferentes bloques.

### 5.1. Filtros principales

Permite seleccionar:

- Especie.
- País.
- Fecha inicial.
- Fecha final.
- Comunidad autónoma.
- Provincia.
- Localidad.
- Límite de registros.
- Texto de búsqueda.

Los controles permiten definir las condiciones de la consulta.

### 5.2. Filtros adicionales

También existen filtros relacionados con la calidad, conservación y utilización de los datos.

Entre ellos:

- Filtrar únicamente registros relacionados con el lobo cuando la especie seleccionada lo permite.
- Excluir problemas graves.
- Excluir duplicados probables.
- Mostrar solamente especies amenazadas.
- Excluir especies domésticas.
- Excluir registros retirados.
- Limitar los resultados según las licencias comerciales permitidas.

Estos controles permiten adaptar la consulta a diferentes necesidades.

### 5.3. Tabla de resultados

Se utiliza `ttk.Treeview`.

Este componente permite mostrar los resultados en forma de tabla.

Entre las columnas disponibles están:

- Clave del registro.
- País.
- Año o fecha.
- Especie.
- Comunidad autónoma.
- Provincia.
- Evidencia.
- Fotografía.
- Dataset.
- Organización.

La tabla permite seleccionar registros y ordenar los resultados.

### 5.4. Ficha y acciones

La pestaña también incorpora controles para:

- Mostrar información detallada de una ocurrencia.
- Abrir una fotografía.
- Acceder a la ficha de GBIF.
- Generar un mapa.
- Exportar a CSV.
- Exportar a JSON.
- Mostrar el resumen territorial.

---

## 6. Preparación de los filtros: `_controles()`

Este método recoge los valores actuales de los controles gráficos.

Su responsabilidad es transformar los valores introducidos por el usuario en parámetros que pueda utilizar la lógica de consulta.

El procedimiento general es:

1. Leer los valores de los controles Tkinter.
2. Obtener las opciones seleccionadas.
3. Construir un objeto `ControlesConsulta`.
4. Llamar a `parametros_consulta`.
5. Preparar las condiciones que se enviarán al repositorio.

También se contempla el uso comercial de los datos.

En función de la selección del usuario, se establece:

```python
uso = "comercial"
```

o:

```python
uso = "todo"
```

Esta distinción es importante porque no todos los registros tienen necesariamente una licencia compatible con cualquier utilización.

**Idea fundamental:** `_controles()` no consulta la base de datos. Prepara los parámetros que posteriormente utilizará la consulta.

---

## 7. Filtro específico del lobo: `_actualizar_filtro_lobo()`

Este método actualiza la disponibilidad del filtro relacionado con el lobo.

Utiliza información compartida en el contexto de la aplicación, especialmente el catálogo de conservación IUCN.

Para determinar si el filtro tiene sentido utiliza:

```python
especie_permite_filtro_lobo
```

El comportamiento depende de la especie seleccionada.

Si la especie permite aplicar ese filtro, se muestra el control correspondiente.

En caso contrario, se oculta o se actualiza su disponibilidad.

La finalidad es evitar que el usuario aplique filtros específicos a especies para las que no tienen sentido.

---

## 8. Filtros geográficos

Uno de los elementos importantes de esta pestaña es la selección geográfica en cascada.

La selección de un territorio condiciona las opciones disponibles en los siguientes controles.

El flujo es:

```text
País
  |
  v
Comunidad autónoma
  |
  v
Provincia
  |
  v
Localidad
```

Por ejemplo, cuando seleccionamos un país, la aplicación puede actualizar las comunidades disponibles.

Cuando seleccionamos una comunidad, se actualizan las provincias.

Finalmente, al seleccionar una provincia, se pueden cargar las localidades correspondientes.

### 8.1. `_territorio_seleccionado()`

Obtiene el territorio seleccionado en los controles.

Su finalidad es recuperar la información geográfica necesaria para actualizar los filtros dependientes.

### 8.2. `_al_cambiar_pais()`

Se ejecuta cuando el usuario cambia el país.

Inicia la actualización de los controles territoriales que dependen de esa selección.

### 8.3. `_al_cambiar_comunidad()`

Se ejecuta cuando cambia la comunidad autónoma.

Permite actualizar la selección de provincias y localidades.

### 8.4. `_al_cambiar_provincia()`

Se ejecuta cuando cambia la provincia.

Permite actualizar las localidades disponibles.

### 8.5. `_recargar_territorio()`

Coordina la actualización de los controles territoriales.

### 8.6. `_recargar_localidades()`

Actualiza las localidades disponibles en función de la selección geográfica actual.

### 8.7. Métodos de actualización de catálogos

Entre los métodos relacionados se encuentran:

- `poner_paises()`
- `actualizar_comunidades()`
- `actualizar_territorio()`
- `aplicar_territorio()`
- `aplicar_localidades()`
- `aplicar_especies()`

Estos métodos reciben o aplican los catálogos que utiliza la interfaz.

La separación entre obtención de datos y actualización visual permite mantener organizada la interfaz.

---

## 9. Consulta a la base de datos: `ejecutar_consulta()`

Este es uno de los métodos más importantes del módulo.

Se ejecuta cuando el usuario solicita realizar una consulta.

### 9.1. Preparación

Primero obtiene los parámetros mediante:

```python
self._controles()
```

Después valida las condiciones de consulta.

### 9.2. Comprobación de la base de datos

Comprueba si la aplicación tiene disponible la conexión a la base de datos mediante el estado compartido:

```python
self.ctx.estado.bd_ok
```

Si la base de datos no está preparada, publica el evento:

```python
pedir_refresco
```

De esta forma, la aplicación puede intentar actualizar su estado de conexión.

### 9.3. Control de consultas simultáneas

Se utiliza el atributo:

```python
_consulta_en_curso
```

Su finalidad es evitar que se ejecuten varias consultas simultáneamente desde la misma pestaña.

### 9.4. Ejecución en un hilo secundario

La consulta se realiza mediante un hilo secundario.

El procedimiento es:

1. Crear un hilo.
2. Abrir una sesión de SQLAlchemy.
3. Crear una instancia de `BiodiversidadRepository`.
4. Ejecutar las consultas necesarias.
5. Preparar los resultados.
6. Enviar los resultados a la interfaz principal.

El objetivo es que una consulta que pueda tardar varios segundos no congele la ventana.

### 9.5. Dos operaciones diferentes

En esta parte aparece una distinción fundamental:

**A. `contar_ocurrencias()`**

Calcula el número total de registros que cumplen las condiciones establecidas.

**B. `buscar_ocurrencias()`**

Recupera los registros que se mostrarán en la tabla, respetando el límite de resultados.

Por tanto, ambas operaciones trabajan con los mismos filtros, pero tienen objetivos diferentes.

### Ejemplo didáctico

Imaginemos que en la base de datos existen 2.500 registros que cumplen los filtros.

El usuario establece un límite de 100 registros.

El resultado sería:

| Operación | Resultado |
|---|---:|
| `contar_ocurrencias()` | 2.500 |
| `buscar_ocurrencias()` | 100 |

La aplicación puede informar de que existen 2.500 coincidencias, aunque solamente cargue 100 filas en la tabla.

Esto es importante para evitar recuperar innecesariamente todos los registros.

### 9.6. Licencias y exclusiones

Durante la preparación de los resultados también se construyen avisos relacionados con las licencias.

Se utilizan elementos como:

- `FiltroKpi`
- `texto_exclusion_licencia`

El objetivo es informar de las exclusiones aplicadas y de las condiciones de utilización de los datos.

### 9.7. Comunicación con el hilo principal

Una vez finalizada la consulta, los resultados se envían a la interfaz mediante el mecanismo de colas del contexto.

Se programa la ejecución de:

```python
_aplicar_consulta(total, filas)
```

De esta forma, las modificaciones de los controles gráficos se realizan en el hilo principal de Tkinter.

---

## 10. Presentación de resultados

Una vez terminada la consulta, intervienen varios métodos.

### 10.1. `_aplicar_consulta()`

Recibe:

- El total de coincidencias.
- Las filas recuperadas.

Actualiza el estado de la pestaña y prepara la presentación de los resultados.

### 10.2. `_fallo_consulta()`

Gestiona los errores que se producen durante la consulta.

Permite informar al usuario y restablecer el estado de la pestaña.

### 10.3. `_filas()`

Prepara la información de las ocurrencias para su representación en la tabla.

### 10.4. `_ordenar_por()`

Gestiona la ordenación de la tabla.

Permite ordenar los resultados según la columna seleccionada.

También tiene en cuenta el sentido de ordenación.

### 10.5. `_pintar_filas()`

Introduce las filas en el `Treeview`.

Este método es el encargado de representar visualmente los registros recuperados.

### 10.6. `_actualizar_contador()`

Actualiza la información que indica cuántos registros se han encontrado y cuántos se están mostrando.

Es importante distinguir entre:

- Total de coincidencias.
- Filas recuperadas.
- Filas visibles después de aplicar filtros de presentación.

---

## 11. Selección y ficha de una ocurrencia

La tabla permite seleccionar una fila para consultar información más detallada.

### 11.1. `_ocurrencia_seleccionada()`

Recupera la ocurrencia que corresponde a la fila seleccionada.

### 11.2. `_al_seleccionar()`

Se ejecuta cuando el usuario selecciona una fila de la tabla.

Actualiza la información asociada al registro seleccionado.

### 11.3. `_al_doble_clic()`

Gestiona la acción de doble clic sobre una fila.

Permite acceder a la información detallada de la ocurrencia.

### 11.4. `_mostrar_ficha()`

Muestra los datos de una ocurrencia seleccionada.

La ficha permite consultar información que no resulta conveniente mostrar directamente en las columnas de la tabla.

### 11.5. `_avisar_sin_seleccion()`

Comprueba si existe una ocurrencia seleccionada antes de ejecutar una acción.

Si no hay ninguna selección, informa al usuario.

### 11.6. Acceso a GBIF y fotografías

También existen métodos para:

- `abrir_ficha_gbif_seleccionada()`
- `abrir_imagen_seleccionada()`

El primero permite abrir la ficha del registro en GBIF.

El segundo permite abrir la fotografía asociada, cuando existe.

Se utiliza `webbrowser` para abrir los recursos externos.

---

## 12. Exportación de resultados

La pestaña permite exportar los registros consultados a diferentes formatos.

### 12.1. `_tabla_visible()`

Obtiene los registros que realmente están visibles en la tabla.

Esta distinción es importante porque la tabla puede contener solamente una parte del total de coincidencias.

También se tienen en cuenta las condiciones de presentación, como el filtro textual y la ordenación.

### 12.2. `exportar_csv_visible()`

Exporta los registros visibles a un archivo CSV.

El formato CSV permite abrir los datos con aplicaciones como Excel o LibreOffice Calc y facilita su análisis posterior con Python o Pandas.

### 12.3. `exportar_json_visible()`

Exporta los registros visibles a JSON.

JSON es un formato estructurado que permite conservar la información organizada en pares clave-valor y listas.

### Diferencia importante

La exportación de estos métodos se realiza sobre los registros cargados y visibles, no necesariamente sobre todos los registros que cumplen los filtros en la base de datos.

Por ejemplo:

- Total de coincidencias: 2.500.
- Límite de consulta: 100.
- Registros visibles: 80, después de un filtro textual.

En ese caso, la exportación de la tabla visible trabaja con esos 80 registros.

---

## 13. Generación del mapa: `ver_mapa()`

Este método permite generar un mapa HTML a partir de los registros consultados.

Su funcionamiento general es:

1. Obtener los registros de la tabla.
2. Preparar los datos para la exportación.
3. Consultar información complementaria mediante el repositorio cuando es necesaria.
4. Incorporar información relacionada con categorías IUCN y nombres comunes.
5. Preparar las columnas necesarias para el mapa.
6. Llamar a `exportar_mapa_html()`.
7. Abrir el archivo generado mediante `webbrowser`.

El mapa se genera como un archivo HTML que puede abrirse en el navegador.

La función de exportación se encuentra separada de la interfaz, lo que facilita reutilizarla desde otros componentes.

**Importante:** el mapa se construye a partir de los registros disponibles en la consulta, no de todas las ocurrencias almacenadas en la base de datos.

---

## 14. Resumen territorial: `mostrar_resumen_territorial()`

Este método permite consultar la distribución territorial de los registros.

Su funcionamiento utiliza un hilo secundario para realizar la consulta.

El procedimiento es:

1. Crear un hilo secundario.
2. Abrir una sesión de base de datos.
3. Crear el repositorio.
4. Ejecutar `conteo_por_comunidad`.
5. Recuperar los resultados.
6. Enviar los datos al hilo principal.
7. Mostrar una ventana independiente con el resumen.

### 14.1. `_mostrar_ventana_resumen()`

Crea una ventana secundaria mediante:

```python
tk.Toplevel
```

Esta ventana muestra una tabla con información como:

- País.
- Comunidad.
- Evidencia.
- Total de registros.

El objetivo es ofrecer una visión agregada de la distribución geográfica de las ocurrencias.

---

## 15. Uso de hilos y protección de Tkinter

Uno de los aspectos técnicos más importantes del módulo es la utilización de hilos.

Las consultas a la base de datos pueden tardar cierto tiempo.

Si se ejecutasen directamente en el hilo principal, la ventana podría quedarse bloqueada hasta que terminase la operación.

Por eso se utilizan hilos secundarios.

### Flujo de trabajo

```text
Hilo principal de Tkinter
       |
       | El usuario solicita una consulta
       v
ejecutar_consulta()
       |
       v
Se crea un hilo secundario
       |
       v
Consulta a la base de datos
       |
       v
Se recuperan los resultados
       |
       v
Se envía una tarea a la cola
       |
       v
Contexto compartido
       |
       v
Hilo principal de Tkinter
       |
       v
_aplicar_consulta()
       |
       v
Actualización de la tabla
```

### ¿Por qué no actualizar directamente la tabla desde el hilo secundario?

Tkinter no está diseñado para que varios hilos manipulen simultáneamente sus componentes gráficos.

Por eso, las operaciones de consulta se ejecutan en segundo plano, pero la actualización de la interfaz se devuelve al hilo principal.

Este patrón evita bloqueos y reduce los problemas de concurrencia.

---

## 16. Conceptos de programación utilizados

| Concepto | Aplicación en el módulo |
|---|---|
| Programación orientada a objetos | Clase `PestanaConsultar`. |
| Encapsulación | Métodos internos y atributos de la clase. |
| Tkinter | Construcción de la interfaz gráfica. |
| `StringVar` | Gestión de valores de controles de texto. |
| `BooleanVar` | Gestión de opciones activadas o desactivadas. |
| `Treeview` | Presentación tabular de resultados. |
| Eventos `bind` | Respuesta a selecciones y acciones del usuario. |
| Hilos | Consultas sin bloquear la interfaz. |
| SQLAlchemy | Gestión de sesiones y consultas ORM. |
| Patrón repositorio | Separación entre interfaz y acceso a datos. |
| Exportación | Generación de CSV, JSON y HTML. |
| `Toplevel` | Ventana secundaria para el resumen territorial. |

---

## 17. Ejemplo completo de ejecución

Imaginemos que queremos consultar los registros de una especie en España durante un periodo determinado.

### Paso 1. El usuario configura los filtros

Selecciona:

- Especie: lobo.
- País: España.
- Fecha inicial: 2020.
- Fecha final: 2026.
- Límite: 100 registros.

También puede activar filtros relacionados con la calidad de los datos.

### Paso 2. Se preparan los parámetros

La interfaz recoge los valores mediante:

```python
_controles()
```

Se construyen los parámetros de consulta.

### Paso 3. Se ejecuta la consulta

El usuario pulsa el botón de consulta.

Se llama a:

```python
ejecutar_consulta()
```

Se valida la configuración y se comprueba que la base de datos esté disponible.

### Paso 4. Se inicia el hilo secundario

El hilo abre una sesión y crea el repositorio:

```python
BiodiversidadRepository
```

### Paso 5. Se cuentan los registros

Se ejecuta:

```python
contar_ocurrencias()
```

Supongamos que existen 350 coincidencias.

### Paso 6. Se recuperan las filas

Se ejecuta:

```python
buscar_ocurrencias()
```

Se recuperan como máximo 100 registros.

### Paso 7. Se actualiza la interfaz

Los resultados vuelven al hilo principal.

Se actualiza el `Treeview` y se muestra el total de coincidencias.

### Paso 8. El usuario trabaja con los resultados

Puede:

- Seleccionar una ocurrencia.
- Consultar su ficha.
- Abrir su ficha en GBIF.
- Consultar una fotografía.
- Exportar los registros.
- Generar un mapa.
- Mostrar el resumen territorial.

---

## 18. Diferencia entre `contar_ocurrencias()` y `buscar_ocurrencias()`

Esta es una de las cuestiones más importantes para explicar el funcionamiento de la pestaña.

| Característica | `contar_ocurrencias()` | `buscar_ocurrencias()` |
|---|---|---|
| Objetivo | Calcular el total de coincidencias. | Recuperar registros concretos. |
| Resultado | Un número. | Una colección de ocurrencias. |
| Uso | Mostrar el total encontrado. | Rellenar la tabla. |
| Límite de filas | No busca mostrar las filas. | Sí, utiliza el límite establecido. |
| Finalidad | Información estadística. | Presentación y trabajo con registros. |

### ¿Por qué se necesitan los dos métodos?

Porque no es lo mismo conocer cuántos registros cumplen una condición que recuperar todos esos registros.

Si una consulta devuelve 50.000 coincidencias, no resulta conveniente cargar los 50.000 registros en una tabla gráfica.

Podemos informar del total y recuperar solamente una cantidad limitada.

Esta separación mejora el rendimiento y la experiencia del usuario.

---

## 19. Guion para explicar el módulo al profesor

La pestaña Consultar permite trabajar con las ocurrencias que ya se encuentran almacenadas en nuestra base de datos.

Desde la interfaz podemos filtrar por especie, país, fechas y otros criterios geográficos y de calidad.

Cuando el usuario pulsa el botón de consulta, el método `ejecutar_consulta()` recoge los valores de los controles y prepara los parámetros.

Después inicia un hilo secundario para evitar bloquear la interfaz gráfica.

En ese hilo se abre una sesión de SQLAlchemy y se crea un objeto `BiodiversidadRepository`, que es el encargado de acceder a los datos.

Se ejecutan dos operaciones diferentes: `contar_ocurrencias()`, que calcula el total de coincidencias, y `buscar_ocurrencias()`, que recupera las filas que se mostrarán en la tabla, respetando el límite establecido.

Cuando termina la consulta, los resultados se envían al hilo principal de Tkinter para actualizar la interfaz.

Finalmente, el usuario puede seleccionar registros, consultar sus fichas, abrir recursos de GBIF, exportar los datos a CSV o JSON, generar mapas y consultar resúmenes territoriales.

La principal ventaja de esta arquitectura es que separa la interfaz gráfica del acceso a los datos y permite ejecutar consultas sin bloquear la aplicación.

---

## 20. Resumen final

El módulo `pestana_consultar.py` es el componente encargado de ofrecer al usuario una interfaz para consultar, filtrar y explotar las ocurrencias almacenadas en la base de datos.

Sus principales responsabilidades son:

1. Construir los controles de consulta.
2. Preparar los filtros.
3. Gestionar los filtros geográficos.
4. Ejecutar consultas mediante el repositorio.
5. Mostrar los resultados en una tabla.
6. Presentar fichas individuales.
7. Exportar información.
8. Generar mapas.
9. Mostrar resúmenes territoriales.
10. Mantener la interfaz fluida mediante el uso de hilos.

**Idea clave para recordar:** esta pestaña no descarga directamente información de GBIF. Consulta los datos previamente almacenados en nuestra base de datos mediante `BiodiversidadRepository`.
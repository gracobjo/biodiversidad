# 11. `src/gui/app.py`: ventana principal y coordinación de la GUI

## 1. Objetivo

Este módulo coordina la interfaz de escritorio. Crea la ventana principal, instancia las pestañas, comparte datos entre ellas, consulta el repositorio para cargar catálogos y gestiona la actualización sin bloquear Tkinter.

No implementa las consultas HTTP a GBIF ni contiene las consultas SQL: delega el acceso a datos en `BiodiversidadRepository` y la conexión en `database.py`.

El mapa de la ventana (arranque, regla del hilo y qué fichero de `src/` usa cada pestaña) está en [16_ventana_tkinter.md](./16_ventana_tkinter.md).

## 2. Importaciones y dependencias

- `threading`: hilos secundarios y bloqueo de las colas.
- `datetime`: hora de la última actualización manual.
- `Any`, `Callable`: anotaciones de tipos.
- `tkinter`, `messagebox`, `ttk`: ventana, diálogos y widgets.
- `get_engine`, `get_session`: motor y sesiones SQLAlchemy.
- `gui.comun`: funciones que generan etiquetas de estado y etiquetas de especies.
- `PestanaDescarga`, `PestanaConsultar`, `PestanaIndicadores`, `PestanaGaleria`: clases que implementan las cuatro pestañas.
- `BiodiversidadRepository`: capa de acceso a datos.

La ventana conoce qué datos necesita, pero delega cómo obtenerlos en el repositorio. Esta separación evita mezclar la presentación con las consultas de persistencia.

## 3. `PESTANAS`

```python
PESTANAS = (
    PestanaDescarga,
    PestanaConsultar,
    PestanaIndicadores,
    PestanaGaleria,
)
```

Tupla que centraliza las clases que se convertirán en pestañas. `_construir_ui()` recorre la tupla, crea un marco para cada una y la instancia pasando el marco y el contexto compartido. El atributo `titulo` de cada clase se utiliza como texto de la pestaña.

Para añadir otra pestaña hay que incorporarla a esta tupla y revisar si necesita referencias o coordinación adicional en otros métodos.

## 4. `EstadoCompartido`: catálogo temporal común

```python
class EstadoCompartido:
    def __init__(self) -> None:
        self.bd_ok = False
        self.mapa_taxones: dict[str, int] = {}
        self.iucn_por_etiqueta: dict[str, str | None] = {}
        self.fichas_por_clave: dict[int, tuple[str, str | None, str | None]] = {}
        self.taxones_kpi: list[tuple[int, str, str | None]] = []
        self.migraciones_pendientes = False
        self.paises_en_bd: set[str] = set()
```

- `bd_ok`: estado de la última comprobación de conexión.
- `mapa_taxones`: etiqueta visible de especie → clave interna.
- `iucn_por_etiqueta`: etiqueta → categoría IUCN, si existe.
- `fichas_por_clave`: clave → datos básicos de la ficha.
- `taxones_kpi`: datos preparados para los indicadores.
- `migraciones_pendientes`: indica si se detectó una migración pendiente.
- `paises_en_bd`: códigos de países presentes en la base de datos.

**No es una tabla ni sustituye a la base de datos.** Es memoria temporal del proceso Python. Se rellena desde la BD y desaparece al cerrar la aplicación.

## 5. `Contexto`: servicios compartidos y comunicación

El constructor `Contexto(ventana: tk.Misc, sesion: Callable[..., Any] = get_session)` recibe la ventana y una función que crea sesiones. Guardará el estado común, las colas, el bloqueo y los oyentes de eventos.

### Métodos

- `log(mensaje)`: añade un mensaje a `_cola_logs` dentro de `with self._lock`.
- `en_principal(accion)`: añade una función sin argumentos a `_cola_ui`. Se utiliza para solicitar que una operación gráfica se ejecute en el hilo principal.
- `suscribir(nombre, accion)`: registra una función como oyente de un evento.
- `publicar(nombre, **datos)`: llama a los oyentes registrados para ese evento, pasando los datos como argumentos con nombre.
- `procesar()`: extrae las colas bajo el bloqueo, entrega los logs a `volcar_log` si está configurado, ejecuta las tareas UI y vuelve a programarse con `ventana.after(150, self.procesar)`.

**Matiz importante:** `publicar()` ejecuta los callbacks directamente en el hilo que lo invoca; no los encola automáticamente en el hilo de Tkinter. Para pedir una operación gráfica desde un hilo secundario debe usarse `en_principal()`.

## 6. `BiodiversidadApp(tk.Tk)`

Hereda de `tk.Tk`: la propia instancia es la ventana raíz.

### 6.1. `__init__()`

1. Inicializa Tkinter con `super().__init__()`.
2. Establece título, tamaño inicial y tamaño mínimo.
3. Crea `self.ctx = Contexto(self)`.
4. Construye los widgets mediante `_construir_ui()`.
5. Se suscribe a `pedir_refresco` → `refrescar_resumen_bd`.
6. Se suscribe a `descarga_lista` → `_tras_descarga`.
7. Inicia `ctx.procesar()`.
8. Programa `_arranque()` con `after(200, ...)`.

### 6.2. `_construir_ui()`

- Crea `ttk.Style` y utiliza el tema `vista` si está disponible.
- Construye la barra superior y `lbl_estado_bd`.
- La URL se obtiene con `get_engine().url.render_as_string(hide_password=True)`, para no mostrar la contraseña.
- Crea los botones «Actualizar conteos» y «SALIR».
- Crea `ttk.Notebook`, el widget de Tkinter que organiza paneles como pestañas.
- Recorre `PESTANAS`, crea un `ttk.Frame` por pestaña y ejecuta `clase(marco, self.ctx)`.
- Guarda las instancias en `self.pestanias` y crea referencias directas: `descarga`, `consultar`, `indicadores` y `galeria`.
- Asocia `<<NotebookTabChanged>>` con `_al_cambiar_pestana()`.

Todas las pestañas reciben el mismo `Contexto`, por lo que comparten estado y mecanismos de comunicación.

### 6.3. `_al_cambiar_pestana(_evento=None)`

Compara la pestaña seleccionada con el marco de indicadores y llama a `indicadores.al_mostrar(...)`. El argumento `_evento` lo entrega Tkinter, aunque aquí no se necesita.

### 6.4. `avisar_migraciones()`

Importa `aviso_arranque` desde `herramientas.migrar` y comprueba el estado de las migraciones usando `get_engine()`.

- Si se produce una excepción o no hay aviso, termina.
- Si hay migraciones pendientes, marca `ctx.estado.migraciones_pendientes = True`, deshabilita `descarga.btn_descargar` y muestra un `messagebox.showwarning`.

El método evita que se inicie una descarga cuando la estructura de la BD requiere una migración. En el código actual, las excepciones de esta comprobación se capturan y se silencian.

### 6.5. `_arranque()` y `_tras_descarga()`

Ambos llaman a `refrescar_resumen_bd(luego_consultar=True)`.

- `_arranque()` se ejecuta poco después de construir la ventana.
- `_tras_descarga()` se ejecuta cuando la pestaña de descarga comunica que ha terminado.

Tras refrescar los catálogos, se solicita ejecutar la consulta de la pestaña de consulta.

### 6.6. `_salir()`

Llama a `destroy()` para cerrar la ventana.

### 6.7. `_actualizar_conteos_manual()`

Deshabilita temporalmente el botón, cambia el texto de estado y llama a `refrescar_resumen_bd(mostrar_resultado=True)`. El argumento permite distinguir la actualización manual de la automática.

## 7. `refrescar_resumen_bd()`: consultas en segundo plano

Firma:

```python
def refrescar_resumen_bd(
    self,
    luego_consultar: bool = False,
    mostrar_resultado: bool = False
) -> None:
```

- `luego_consultar`: indica si se debe ejecutar la consulta después de aplicar el resumen.
- `mostrar_resultado`: indica que la operación procede del botón manual y debe mostrar la hora de actualización.

Define una función interna `trabajo()` y la lanza así:

```python
threading.Thread(target=trabajo, daemon=True).start()
```

Dentro de `trabajo()`:

1. Abre una sesión con `with self.ctx.sesion() as session`.
2. Crea `BiodiversidadRepository(session)`.
3. Llama a los métodos siguientes:

| Método del repositorio | Finalidad |
|---|---|
| `resumen_conteo_tablas()` | Conteos generales de tablas. |
| `listar_fichas_especie()` | Fichas para construir el catálogo de especies. |
| `listar_paises()` | Países presentes en la BD. |
| `listar_comunidades(paises=["ES", "PT"])` | Comunidades de España y Portugal. |
| `listar_comunidades(paises=None)` | Comunidades de todos los países. |
| `listar_provincias(paises=["ES", "PT"], comunidad=None)` | Provincias de España y Portugal. |
| `listar_provincias(paises=None, comunidad=None)` | Provincias de todos los países. |

4. Cuando termina, encola una llamada a `_aplicar_resumen(...)` con `ctx.en_principal()`.
5. Si falla, encola `_fallo_refresco_resumen(...)`.

La consulta se hace fuera del hilo gráfico para que la ventana no se congele. Los widgets se actualizan después, desde el hilo principal.

## 8. Tratamiento de errores

### `_fallo_refresco_resumen(mostrar_resultado, error)`

Marca la conexión como fallida. Si la acción era manual, reactiva el botón y muestra un diálogo con el tipo de excepción y una recomendación de comprobar conexión y permisos.

### `_marcar_sin_conexion()`

Establece `ctx.estado.bd_ok = False`, genera la URL ocultando la contraseña y actualiza `lbl_estado_bd` mediante `etiqueta_sin_conexion(url)`.

## 9. `_aplicar_resumen()`: actualización de pestañas y estado

Recibe los datos consultados en el hilo secundario. Se ejecuta desde la cola UI, es decir, en el hilo principal.

### 9.1. Filtros geográficos

Guarda los países en `ctx.estado.paises_en_bd`. Prepara las opciones `["Todos", "ES + PT", *sorted(paises)]` y las entrega a consulta, indicadores y galería.

Después llama a los métodos específicos de cada pestaña para actualizar comunidades y provincias:
- `consultar.poner_paises()` y `consultar.actualizar_territorio()`.
- `indicadores.poner_paises()` y `indicadores.aplicar_territorio()`.
- `galeria.poner_paises()` y `galeria.actualizar_comunidades()`.

### 9.2. Catálogos de especies

Para cada ficha recibida construye una etiqueta mediante `etiqueta_especie(nombre, comun)` y rellena cuatro estructuras:

- `mapa[etiqueta] = clave`: permite obtener el identificador interno desde el texto mostrado.
- `iucn[etiqueta] = categoria`: conserva la categoría IUCN.
- `por_clave[clave] = (nombre, comun, categoria)`: ficha indexada por clave.
- `kpi.append((clave, etiqueta, familia))`: datos destinados a indicadores.

Después asigna estas estructuras a `EstadoCompartido` y notifica a las pestañas:
- `consultar.aplicar_especies()`
- `indicadores.aplicar_catalogo()`
- `galeria.aplicar_especies()`

### 9.3. Estado de conexión y finalización

Marca `bd_ok = True`, crea el texto de conexión con `etiqueta_conectada(url, conteos["ocurrencias"], conteos["datasets"])` y, si era una actualización manual, añade la hora mediante `datetime.now().strftime("%H:%M:%S")`.

Reactiva el botón manual si corresponde, llama a `descarga.cargar_gadm_async()` y, cuando `luego_consultar` es verdadero, llama a `consultar.ejecutar_consulta()`.

## 10. `lanzar_gui()`: entrada de la interfaz

```python
def lanzar_gui() -> None:
    app = BiodiversidadApp()
    app.after(0, app.avisar_migraciones)
    app.mainloop()
```

Crea la ventana, programa la comprobación de migraciones y comienza el bucle de eventos. `mainloop()` mantiene la interfaz activa y procesa pulsaciones, cambios de pestaña y callbacks.

Esta función es el punto de entrada público que utiliza la fachada `gui_tk.py`.

## 11. Flujo de ejecución

```text
gui_tk.lanzar_gui()
        |
        v
BiodiversidadApp()
        |
        +--> Contexto(self)
        +--> _construir_ui()
        |       +--> barra superior
        |       +--> ttk.Notebook
        |       +--> cuatro pestañas
        +--> registra eventos
        +--> ctx.procesar()
        +--> after(200, _arranque)
                    |
                    v
          refrescar_resumen_bd()
                    |
                    v
          hilo secundario: trabajo()
                    |
                    +--> sesión SQLAlchemy
                    +--> BiodiversidadRepository
                    +--> consultas de resumen y catálogos
                    +--> ctx.en_principal(_aplicar_resumen)
                                      |
                                      v
                              Contexto.procesar()
                                      |
                                      v
                              _aplicar_resumen()
                                      |
                                      +--> filtros geográficos
                                      +--> catálogo de especies
                                      +--> estado de conexión
                                      +--> carga GADM
                                      +--> consulta inicial
```

Después de una descarga, el evento `descarga_lista` activa `_tras_descarga()`, que repite el refresco.

## 12. Relaciones con otros módulos

| Módulo | Relación |
|---|---|
| `gui_tk.py` | Fachada que expone `BiodiversidadApp` y `lanzar_gui`. |
| `database.py` | Proporciona motor y sesiones. |
| `repository.py` | Proporciona conteos, fichas y catálogos geográficos. |
| `gui.comun` | Construye etiquetas de conexión y de especies. |
| `gui.pestana_descarga` | Pestaña de descarga; notifica el fin y carga datos GADM. |
| `gui.pestana_consultar` | Recibe países, territorios y especies y puede ejecutar consultas. |
| `gui.pestana_indicadores` | Recibe territorios y catálogo KPI; conoce cuándo se muestra. |
| `gui.pestana_galeria` | Recibe filtros y catálogo de especies. |
| `herramientas.migrar` | Comprueba si hay migraciones pendientes. |

## 13. Conceptos técnicos que debes poder explicar

- **Herencia:** `BiodiversidadApp(tk.Tk)` convierte la clase en una ventana raíz de Tkinter.
- **Composición:** la ventana contiene el contexto y las instancias de las pestañas.
- **Callbacks:** funciones registradas para ejecutarse ante eventos o acciones del usuario.
- **`ttk.Notebook`:** widget que organiza varios marcos como pestañas.
- **`after()`:** programa callbacks dentro del bucle de eventos.
- **`mainloop()`:** mantiene activa la interfaz.
- **Hilos:** separan tareas lentas del hilo gráfico.
- **`threading.Lock`:** protege las colas compartidas.
- **`with`:** administra el ciclo de vida de la sesión.
- **Lambda:** permite aplazar la llamada y conservar los valores necesarios.
- **Inyección de dependencias:** `Contexto` recibe la función de sesión, lo que permite sustituirla en pruebas.

## 14. Decisiones y precauciones

1. No se deben modificar widgets Tkinter desde un hilo secundario. El hilo de trabajo consulta y encola; `procesar()` ejecuta la actualización gráfica.
2. `publicar()` ejecuta los oyentes directamente. No equivale a `en_principal()`.
3. `EstadoCompartido` es temporal; la fuente persistente sigue siendo la base de datos.
4. La sesión SQLAlchemy se crea y utiliza dentro del hilo de trabajo; no se comparte entre hilos.
5. `lambda error=exc` conserva la excepción para usarla más tarde al procesar la cola.
6. `avisar_migraciones()` captura las excepciones y retorna sin mostrar un error. Es el comportamiento actual del código.
7. La carga GADM se delega a la pestaña de descarga.

## 15. Guion para explicar al profesor

> `app.py` es el coordinador de la interfaz gráfica. `BiodiversidadApp` hereda de `tk.Tk`, crea la ventana y un Notebook con cuatro pestañas. Cada pestaña recibe su marco y un objeto `Contexto`, que comparte estado y permite comunicar eventos.
>
> Al arrancar, la aplicación consulta el repositorio para obtener conteos, especies y filtros geográficos. Esa operación se realiza en un hilo secundario para no congelar la ventana. Cuando termina, el resultado se encola y se aplica desde el hilo principal, actualizando los controles de las pestañas y el estado de conexión.
>
> El módulo también coordina el refresco después de una descarga y comprueba las migraciones pendientes. No contiene toda la lógica de negocio: conecta la interfaz con el repositorio, la base de datos y los módulos de cada pestaña.

## 16. Preguntas de repaso

**¿Por qué hereda de `tk.Tk`?** Porque representa la ventana raíz y utiliza sus métodos como `title`, `after` y `mainloop`.

**¿`EstadoCompartido` es una tabla?** No. Es información temporal en memoria, recargada desde la base de datos.

**¿Por qué se usa un hilo secundario?** Para que las consultas no bloqueen la interfaz.

**¿Puede el hilo secundario cambiar una etiqueta Tkinter?** No debe hacerlo. Debe encolar una función con `en_principal()`.

**¿Qué hace `PESTANAS`?** Centraliza las clases que se construyen como pestañas.

**¿Qué sucede al terminar una descarga?** Se publica `descarga_lista`, se refrescan los datos y se ejecuta de nuevo la consulta si corresponde.

**¿Qué hace `lanzar_gui()`?** Crea la ventana, programa el aviso de migraciones e inicia `mainloop()`.

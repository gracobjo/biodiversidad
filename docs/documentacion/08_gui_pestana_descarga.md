# `src/gui/pestana_descarga.py` — Pestaña «Traer datos de GBIF»

## 1. Responsabilidad

Este módulo implementa la pestaña Tkinter para configurar, iniciar, cancelar y supervisar una ingesta de datos de GBIF.

La clase principal es `PestanaDescarga`. Construye los controles visuales y coordina la llamada al servicio de ingesta.

**Punto clave:** la GUI actual llama a `servicio_ingesta.ejecutar_ingesta()`, no a `descarga.ejecutar_descarga()`. Es la única pestaña que escribe. El mapa de las cuatro pestañas está en [16_ventana_tkinter.md](./16_ventana_tkinter.md).

## 2. Dependencias

- Tkinter (`tk`, `ttk`, `messagebox`): interfaz gráfica.
- `threading`: tareas en segundo plano y carga GADM asíncrona.
- `descarga.py`: máximo de descarga, validación y catálogo GADM.
- `gui.comun`: validación/normalización de países y fechas, etiquetas y colores UICN.
- `gui.hilos.TareaEnSegundoPlano`: hilos, progreso y cancelación.
- `gbif_cliente.listar_especies_con_coordenadas`: catálogo de especies.
- `paises_gbif.buscar_paises`: búsqueda de países.
- `servicio_ingesta`: `Estimacion`, `ejecutar_ingesta`, credenciales y listado de ingestas.

## 3. Clase `PestanaDescarga`

### Constructor

Recibe:
- `padre`: marco Tkinter donde se dibujará la pestaña.
- `ctx`: contexto compartido de la aplicación.

Inicializa:
- `self.ctx` y `self.marco`;
- `self.tarea` para la descarga;
- `self.tarea_catalogo` para el catálogo;
- diccionario `_cientifico_de_fila`;
- construcción visual mediante `_construir()`;
- callback de volcado de logs en el contexto.

## 4. Construcción de interfaz: `_construir()`

Crea varios grupos de controles:

### Parámetros de ingesta

- especie, inicialmente `Canis lupus`;
- países, inicialmente `ES,PT`;
- año desde y hasta;
- máximo de registros;
- comunidad/ámbito GADM;
- botones de descarga, cancelación, catálogo e historial;
- casilla de ingesta incremental.

### Opciones avanzadas

Desplegable `forzar_particion`:
- vacío: automático;
- `año`;
- `latitud`.

### Búsqueda de países

Un `Entry` se enlaza al evento `<KeyRelease>`, que llama a `_filtrar_paises_gbif()`. Los resultados aparecen en `tree_paises`; al seleccionar uno, `_anadir_pais_gbif()` añade su código.

### Catálogo de especies

`tree_especies` muestra clase, familia, especie y recuento de ocurrencias con coordenadas. Las categorías UICN se representan mediante etiquetas de color. Al seleccionar una fila se rellena el campo de especie.

### Progreso y log

Crea una etiqueta, una barra de progreso y un cuadro de texto de solo lectura para los mensajes.

## 5. Métodos de presentación y callbacks

- `_volcar_log(mensajes)`: inserta los mensajes en el cuadro de texto.
- `_aplicar_progreso(valor, maximo, texto)`: actualiza barra y etiqueta.
- `_poner_progreso(...)`: delega la actualización en `TareaEnSegundoPlano.publicar_progreso()`.
- `_filtrar_paises_gbif()`: busca países a medida que se escribe.
- `_anadir_pais_gbif()`: incorpora el código del país seleccionado.
- `_usar_especie_catalogo()`: rellena el nombre científico seleccionado.

Los callbacks permiten que el servicio informe del progreso sin conocer los widgets concretos.

## 6. Carga del catálogo de especies

### `cargar_especies_disponibles()`

Valida países y fechas con `paises_ingesta()` y `filtro_gbif()`. Deshabilita temporalmente los botones y arranca `_worker_especies()` mediante el hilo de catálogo.

### `_worker_especies()`

Llama a `listar_especies_con_coordenadas()` con países, periodo y callback de progreso. Cuando termina, solicita al hilo principal que ejecute `_pintar_especies()`.

### `_pintar_especies()`

Limpia la tabla y pinta las especies. Consulta las fichas ya presentes en el estado compartido para enriquecer el texto visible y colorear por categoría UICN. Mantiene el nombre científico original en `_cientifico_de_fila` para usarlo al seleccionar la fila.

## 7. Inicio de descarga: `iniciar_descarga()`

Este método está conectado al botón:

```python
ttk.Button(..., command=self.iniciar_descarga)
```

Secuencia:
1. Lee la especie.
2. Valida países y fechas.
3. Valida el máximo con `leer_maximo_registros()`.
4. Comprueba que se haya introducido una especie.
5. Impide continuar si hay migraciones pendientes.
6. Deshabilita botones y limpia el log.
7. Registra cómo se realizará la consulta.
8. Inicializa el progreso.
9. Arranca `_worker_descarga()` mediante `self.tarea.iniciar(...)`.
10. Habilita el botón Cancelar.

Los valores que transmite al worker son especie, países, filtros de fecha, máximo y GADM.

## 8. El worker: `_worker_descarga()`

Se ejecuta en el hilo secundario.

Define dos callbacks que pueden abrir ventanas de confirmación en el hilo principal:

- `confirmar(est)`: pregunta si se continúa cuando la estimación supera el máximo o requiere confirmación.
- `proponer_download(est)`: pregunta si se utiliza Download API cuando el volumen es superior al tope y hay credenciales.

Para mostrar una ventana desde el hilo secundario, `_preguntar_si_no()` programa la operación mediante `ctx.en_principal()` y espera la respuesta.

Después obtiene la partición seleccionada y realiza la llamada principal:

```python
resumen = ejecutar_ingesta(
    especie,
    paises,
    anios,
    maximo,
    gadm or None,
    sesion_bd=self.ctx.sesion,
    on_log=self.ctx.log,
    on_progreso=self._poner_progreso,
    cancelado=self.tarea.cancelada,
    confirmar=confirmar,
    proponer_download_api=proponer_download if hay_credenciales_gbif() else None,
    incremental=self.var_incremental.get(),
    forzar_particion=forzar,
)
```

Las funciones se pasan como callbacks: no se ejecutan al construir los argumentos, sino cuando el servicio las necesita.

Al terminar:
- registra DOI si existe;
- publica `descarga_lista` para los estados que corresponden;
- captura excepciones;
- restablece los botones en `finally`.

## 9. Historial

### `_abrir_historial()`

Crea una ventana secundaria y carga los registros mediante `listar_ingestas(self.ctx.sesion)`.

Muestra ID, nombre, estado, método, descargados y DOI.

### Repetición

La función interna `_repetir(solo_nuevo)` recupera filtros almacenados, rellena los controles y decide:

- reanudar si la ingesta estaba cancelada y se eligió repetir sin modo incremental;
- iniciar una nueva ingesta en los demás casos.

### `_reanudar_ingesta(ingesta_id)`

Vuelve a llamar a `ejecutar_ingesta()`, pasando `reanudar_id=ingesta_id`. Esto permite recuperar los trozos almacenados por el servicio.

## 10. Diagrama de flujo

```text
Botón Descargar
      |
      v
iniciar_descarga()
      |
      +--> validar países / fechas / máximo
      |
      v
TareaEnSegundoPlano.iniciar()
      |
      v
_worker_descarga()
      |
      +--> preparar callbacks de confirmación
      |
      v
ejecutar_ingesta()
      |
      v
GBIF + repositorio + base de datos
      |
      v
ResumenIngesta
      |
      v
log / progreso / evento descarga_lista
```

## 11. Observación técnica

En el código estudiado, `_worker_descarga()` consulta `StringVar`/`BooleanVar` de Tkinter para leer opciones avanzadas e incremental desde el hilo secundario. Como mejora de robustez, conviene capturar esos valores en el hilo principal antes de arrancar el worker y pasarlos como argumentos. Es preferible que el hilo secundario no lea ni modifique directamente objetos Tkinter.

## 12. Explicación breve para clase

La pestaña es la capa de presentación. Recoge y valida parámetros, ejecuta las tareas largas fuera del hilo de la ventana y delega la lógica de ingesta en `servicio_ingesta.py`. Se comunica con el servicio mediante callbacks para mostrar progreso, logs, confirmaciones y cancelación.

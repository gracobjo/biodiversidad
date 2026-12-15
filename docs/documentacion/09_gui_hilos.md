# `src/gui/hilos.py` — Tareas en segundo plano

## 1. Responsabilidad

Este módulo contiene la clase `TareaEnSegundoPlano`, utilizada por la interfaz Tkinter para ejecutar operaciones largas sin bloquear la ventana.

Se inspeccionó como dependencia de `pestana_descarga.py` para comprender la ejecución asíncrona y la comunicación del progreso. El mapa de la ventana y la regla del hilo principal está en [16_ventana_tkinter.md](./16_ventana_tkinter.md).

## 2. Clase `TareaEnSegundoPlano`

### Constructor

```python
def __init__(self, contexto):
    self.contexto = contexto
    self.cancelacion = threading.Event()
```

Guarda el contexto compartido y crea un `threading.Event` que representa la solicitud de cancelación.

Un `Event` es un indicador compartido entre hilos:
- `set()` lo activa;
- `clear()` lo desactiva;
- `is_set()` permite comprobarlo.

## 3. `iniciar(trabajo, *args)`

```python
def iniciar(self, trabajo, *args):
    self.cancelacion.clear()
    threading.Thread(
        target=trabajo,
        args=args,
        daemon=True
    ).start()
```

1. Limpia el indicador de cancelación para la nueva tarea.
2. Crea un hilo.
3. Establece la función que debe ejecutarse en `target`.
4. Pasa los argumentos mediante `args`.
5. Arranca el hilo con `start()`.

`daemon=True` significa que el hilo es demonio y no mantiene por sí solo el proceso vivo cuando termina el resto de hilos no demonio.

## 4. `publicar_progreso(...)`

Recibe el valor actual, el máximo, un texto y una función que aplica la actualización.

En lugar de modificar directamente un widget desde el hilo secundario, programa la operación en el hilo principal:

```python
self.contexto.en_principal(
    lambda: aplicar(valor, maximo, texto)
)
```

Esto respeta la regla práctica de Tkinter: los widgets deben actualizarse desde el hilo que gestiona la interfaz.

## 5. `cancelada()`

```python
def cancelada(self):
    return self.cancelacion.is_set()
```

Devuelve si se ha solicitado cancelar la tarea.

El botón Cancelar de `pestana_descarga.py` utiliza:

```python
command=self.tarea.cancelacion.set
```

La cancelación es cooperativa: activar el evento no mata el hilo. El código que realiza la ingesta debe consultar periódicamente `cancelada()` y detenerse en un punto seguro.

## 6. Relación con `pestana_descarga.py`

La pestaña mantiene dos instancias:
- `self.tarea`: descarga principal;
- `self.tarea_catalogo`: búsqueda del catálogo de especies.

Para arrancar la descarga:

```python
self.tarea.iniciar(
    self._worker_descarga,
    especie,
    paises,
    filtro_fecha,
    maximo,
    gadm
)
```

Para comunicar el progreso, el servicio recibe `self._poner_progreso`, que termina delegando en `publicar_progreso()`.

## 7. Idea para explicar en clase

El módulo encapsula el uso de `threading`. La interfaz no necesita crear hilos manualmente en cada operación: utiliza una clase reutilizable que arranca el trabajo, publica el progreso de forma segura para Tkinter y ofrece un mecanismo de cancelación cooperativa.

# 10. `src/gui_tk.py` — Fachada de la interfaz gráfica

**Repositorio:** `gracobjo/biodiversidad`  
**Commit:** `201b6ec6f8be9b3e8182b3db3b731481c658fc87`

## 1. Objetivo

`gui_tk.py` es el punto de entrada público de la interfaz Tkinter. Prepara Matplotlib para integrarse con Tkinter y expone dos elementos definidos realmente en `gui/app.py`:

- `BiodiversidadApp`: clase de la ventana principal.
- `lanzar_gui`: función que crea la aplicación y arranca el bucle de eventos.

No construye la ventana ni crea las pestañas. Esa responsabilidad corresponde a `src/gui/app.py`. El mapa de conjunto está en [16_ventana_tkinter.md](./16_ventana_tkinter.md). El lanzador de la raíz importa `lanzar_gui` desde este módulo, no desde `src/gui/__init__.py`.

## 2. Código completo

```python
"""Fachada de la ventana. La aplicación vive en gui/."""

from __future__ import annotations

import matplotlib

matplotlib.use("TkAgg")

from gui.app import BiodiversidadApp, lanzar_gui

__all__ = ["BiodiversidadApp", "lanzar_gui"]
```

## 3. Explicación línea por línea

### Docstring

`"""Fachada de la ventana. La aplicación vive en gui/."""` describe el propósito del módulo. Una fachada ofrece una entrada sencilla a una implementación que está organizada en otro lugar.

### `from __future__ import annotations`

Activa el comportamiento de anotaciones de tipos diferidas. Es una opción habitual para mantener anotaciones sin evaluarlas inmediatamente. En este módulo no hay anotaciones propias, pero se mantiene el estilo del proyecto.

### `import matplotlib`

Importa Matplotlib, biblioteca utilizada para representar gráficos.

### `matplotlib.use("TkAgg")`

Selecciona el backend `TkAgg`, que permite integrar los gráficos de Matplotlib en una interfaz Tkinter. Se configura antes de importar `gui.app`, porque la carga de la aplicación puede importar pestañas y módulos que utilizan Matplotlib. El orden evita que Matplotlib inicialice antes otro backend incompatible con la ventana.

### `from gui.app import BiodiversidadApp, lanzar_gui`

Importa dos objetos definidos en `gui/app.py`. No los redefine ni crea versiones nuevas: los pone a disposición desde el módulo `gui_tk`.

### `__all__`

```python
__all__ = ["BiodiversidadApp", "lanzar_gui"]
```

Declara los nombres que el módulo quiere exportar cuando se usa `from gui_tk import *`. Es una forma de señalar su interfaz pública prevista.

## 4. ¿Por qué separar `gui_tk.py` de `gui/app.py`?

| Fichero | Responsabilidad |
|---|---|
| `src/gui_tk.py` | Configura Matplotlib y ofrece un punto de entrada público |
| `src/gui/app.py` | Construye la ventana, registra pestañas, coordina eventos y arranca Tkinter |

Esta separación es una aplicación sencilla del patrón *Facade* (fachada). Otros módulos pueden importar `lanzar_gui` desde un punto estable sin tener que conocer la organización interna del paquete `gui`.

## 5. Recorrido de ejecución

```text
Punto de entrada de la aplicación
          |
          v
       gui_tk.py
          |
          | configura Matplotlib: TkAgg
          | importa BiodiversidadApp y lanzar_gui
          v
      gui/app.py
          |
          | lanzar_gui()
          v
   BiodiversidadApp()
          |
          | construye la ventana y las pestañas
          v
      app.mainloop()
          |
          v
   Bucle de eventos de Tkinter
```

Importar `gui_tk.py` no arranca automáticamente la ventana. La interfaz se inicia cuando se llama a `lanzar_gui()`.

## 6. Relación con `src/gui/app.py`

El fichero `gui/app.py`, que se importa desde `gui_tk.py`, contiene la implementación de la ventana. Sus elementos principales son:

### `PESTANAS`

```python
PESTANAS = (
    PestanaDescarga,
    PestanaConsultar,
    PestanaIndicadores,
    PestanaGaleria,
)
```

Tupla que centraliza las clases que se incorporan al `ttk.Notebook`. En `_construir_ui()` se recorre y se instancia cada clase dentro de un `ttk.Frame`.

### `EstadoCompartido`

Objeto que mantiene información en memoria que varias pestañas necesitan reutilizar:

- `bd_ok`: estado conocido de la conexión.
- `mapa_taxones`: etiqueta de especie → clave de taxón.
- `iucn_por_etiqueta`: categoría IUCN por etiqueta.
- `fichas_por_clave`: fichas indexadas por clave.
- `taxones_kpi`: datos usados por indicadores.
- `migraciones_pendientes`: indica si hay migraciones pendientes.
- `paises_en_bd`: países disponibles en la base de datos.

No es una tabla ni sustituye a la base de datos; es estado compartido de la sesión de interfaz.

### `Contexto`

Centraliza servicios compartidos por las pestañas:

- Referencia a la ventana (`ventana`).
- Función para abrir sesiones (`sesion`, por defecto `get_session`).
- Estado compartido (`estado`).
- Colas de logs y de acciones pendientes para el hilo gráfico.
- Suscripciones a eventos.

Métodos:

| Método | Responsabilidad |
|---|---|
| `log(mensaje)` | Añade un mensaje a la cola de logs |
| `en_principal(accion)` | Encola una acción para el hilo principal de Tkinter |
| `suscribir(nombre, accion)` | Registra una función para un evento |
| `publicar(nombre, **datos)` | Ejecuta los oyentes registrados para ese evento |
| `procesar()` | Extrae logs y acciones pendientes y programa la siguiente revisión |

`procesar()` usa `ventana.after(150, self.procesar)` para volver a ejecutarse periódicamente. Así, las acciones que afectan a widgets se ejecutan en el hilo principal de Tkinter.

### `BiodiversidadApp`

Hereda de `tk.Tk`; por tanto, la instancia es la ventana raíz.

Su constructor:
1. Inicializa Tkinter con `super().__init__()`.
2. Define título y dimensiones.
3. Crea `Contexto`.
4. Construye la interfaz con `_construir_ui()`.
5. Se suscribe a los eventos `pedir_refresco` y `descarga_lista`.
6. Inicia el procesamiento de colas.
7. Programa `_arranque()` con `after(200, ...)`.

### `_construir_ui()`

Construye la barra superior, la etiqueta de conexión, los botones y el `ttk.Notebook`. Para cada clase de `PESTANAS` crea un marco y llama a:

```python
self.pestanias[clase.titulo] = clase(marco, self.ctx)
```

Cada pestaña recibe:
- `marco`: el contenedor visual donde debe dibujarse.
- `self.ctx`: el contexto común para acceder a estado, sesiones y comunicación entre componentes.

Después guarda referencias directas a las pestañas y registra el evento `<<NotebookTabChanged>>`.

### `refrescar_resumen_bd()`

Lee información de la base de datos sin bloquear la ventana. Lanza un hilo secundario con `threading.Thread(..., daemon=True)`. Dentro de ese hilo utiliza `BiodiversidadRepository` para consultar conteos, fichas, países, comunidades y provincias.

Cuando termina, no modifica widgets desde el hilo secundario. Encola una acción mediante `ctx.en_principal(...)`, que será procesada por el hilo principal.

### `_aplicar_resumen()`

Recibe los datos consultados y los distribuye a las pestañas:
- Países y territorios a los filtros.
- Catálogo de especies a Consulta, Indicadores y Galería.
- Conteos y estado de conexión a la etiqueta superior.
- Solicitud de carga asíncrona de GADM a la pestaña de descarga.
- Si corresponde, lanza la consulta inicial.

También actualiza los diccionarios y listas de `EstadoCompartido`.

### `avisar_migraciones()`

Consulta `aviso_arranque(get_engine())`, del módulo `herramientas.migrar`. Si detecta migraciones pendientes, marca el estado compartido, deshabilita el botón de descarga y muestra una advertencia.

### `lanzar_gui()`

```python
def lanzar_gui() -> None:
    app = BiodiversidadApp()
    app.after(0, app.avisar_migraciones)
    app.mainloop()
```

Es la función de arranque:
1. Crea la ventana.
2. Programa la comprobación de migraciones.
3. Entra en `mainloop()`, el bucle de eventos que mantiene viva la interfaz y procesa las acciones del usuario.

El chequeo de migraciones se programa con `after(0, ...)` para que se ejecute cuando Tkinter ya esté procesando eventos.

## 7. Conceptos que debes conocer

- **Fachada:** módulo que presenta una interfaz sencilla hacia una implementación más amplia.
- **Backend:** componente que determina cómo Matplotlib representa los gráficos.
- **Herencia:** `BiodiversidadApp(tk.Tk)` especializa la ventana raíz.
- **Composición:** la aplicación contiene un contexto, un Notebook y varias pestañas.
- **Callback:** función que se ejecuta en respuesta a un evento.
- **Hilo secundario:** permite realizar consultas sin congelar la interfaz.
- **`after()`:** programa una función para ejecutarse posteriormente en el bucle de eventos.
- **`mainloop()`:** inicia el ciclo de eventos de Tkinter.

## 8. Ejemplos de uso

Forma recomendada:

```python
from gui_tk import lanzar_gui

lanzar_gui()
```

También se puede importar la clase:

```python
from gui_tk import BiodiversidadApp

app = BiodiversidadApp()
app.mainloop()
```

La segunda forma no programa por sí sola el aviso de migraciones que sí programa `lanzar_gui()`. Para el arranque normal debe utilizarse la función pública.

## 9. Cómo explicarlo al profesor

> `gui_tk.py` es una fachada de la interfaz gráfica. Primero configura Matplotlib con el backend TkAgg para que los gráficos puedan integrarse con Tkinter. Después importa y expone BiodiversidadApp y lanzar_gui desde gui.app. La ventana y su lógica no están implementadas en gui_tk.py, sino en gui/app.py. Así tenemos un punto de entrada pequeño y mantenemos la implementación de la interfaz organizada en un paquete.

## 10. Siguiente fichero

El siguiente módulo lógico es `src/gui/app.py`, porque contiene la implementación real de la ventana principal, la coordinación de pestañas, el estado compartido y el arranque de Tkinter.

# Documentación didáctica del proyecto GBIF

Esta carpeta contiene el análisis de la aplicación por módulos, desde las consultas a GBIF hasta la persistencia y la explotación mediante las interfaces gráficas.

## Índice

| Archivo | Contenido |
|---|---|
| [`01_gbif_cliente.md`](./01_gbif_cliente.md) | Cliente de la API de GBIF: comunicación HTTP, endpoints y parámetros. |
| [`02_descarga.md`](./02_descarga.md) | Descarga de datos y tratamiento de respuestas. |
| [`03_servicio_ingesta.md`](./03_servicio_ingesta.md) | Servicio que coordina la ingesta y el flujo de datos. |
| [`15_flujo_peticion_a_fila.md`](./15_flujo_peticion_a_fila.md) | Recorrido de una ingesta: fichero, función y en qué `with` se hace el commit. |
| [`04_db_config.md`](./04_db_config.md) | Configuración de la conexión a la base de datos. |
| [`05_database.md`](./05_database.md) | Motor, sesiones y utilidades de persistencia. |
| [`06_models.md`](./06_models.md) | Modelos ORM y correspondencia con las tablas. |
| [`07_repository.md`](./07_repository.md) | Acceso a datos mediante el patrón repositorio. |
| [`08_gui_pestana_descarga.md`](./08_gui_pestana_descarga.md) | Pestaña gráfica de descarga. |
| [`09_gui_hilos.md`](./09_gui_hilos.md) | Trabajo en segundo plano y coordinación con Tkinter. |
| [`10_gui_tk.md`](./10_gui_tk.md) | Fachada y punto de entrada de la interfaz Tkinter. |
| [`11_gui_app.md`](./11_gui_app.md) | Ventana principal, pestañas, contexto compartido y coordinación general. |
| [`12_gui_pestana_consultar.md`](./12_gui_pestana_consultar.md) | Documenta la interfaz de consulta de ocurrencias 
| [`13_gui_pestana_indicadores.md`](./13_gui_pestana_indicadores.md) | Documenta la interfaz de análisis de biodiversidad
| [`14_galeria.md`](./14_galeria.md) | Muestrar las fotografías asociadas a las ocurrencias almacenadas en la base de datos |
| [`16_ventana_tkinter.md`](./16_ventana_tkinter.md) | Mapa de la ventana: arranque, hilo principal, pestañas y qué módulo de `src/` llama cada una. |

## Orden recomendado

1. API y descarga: documentos `01` y `02`.
2. Ingesta y persistencia: documentos `03` a `07`. El recorrido de una sola ingesta, de la petición a la fila, está en `15`.
3. Interfaz gráfica: el mapa de conjunto es `16`; el detalle de cada módulo, los documentos `08` a `14`.

## Criterio de análisis

Cada documento explica el objetivo del módulo, importaciones, clases y funciones, parámetros y retornos, relaciones con otros módulos, flujo de ejecución y conceptos técnicos necesarios para defender el proyecto en clase.

**Versión de referencia:** repositorio `gracobjo/biodiversidad`, commit `201b6ec6f8be9b3e8182b3db3b731481c658fc87`. Si el código cambia, hay que revisar las diferencias antes de considerar vigente esta explicación.

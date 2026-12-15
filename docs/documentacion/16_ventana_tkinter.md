# La ventana Tkinter y lo que llama de `src/`

Mapa de la interfaz de escritorio. El detalle de cada módulo está en los documentos `08` a `14` de esta carpeta. Aquí está el conjunto: quién arranca la ventana, la regla del hilo, qué comparte las pestañas y qué fichero de `src/` usa cada una.

`app_web.py`, `src/web/` y `pages/` son Streamlit y solo leen. `src/cribado/` es el cribado, aparte. Los CLI de `herramientas/` llaman a los mismos servicios sin pasar por `src/gui/`.

## Arranque

`app_tkinter.py` (en la raíz, no en `src/`) mete `src` en el path e importa `lanzar_gui` de `src/gui_tk.py`.

`src/gui_tk.py` es la fachada. Fija `matplotlib.use("TkAgg")` antes de importar la ventana, para que los gráficos de Indicadores quepan dentro de Tkinter, y reexporta `BiodiversidadApp` y `lanzar_gui` desde `src/gui/app.py`. No construye pestañas.

`src/gui/__init__.py` también tiene un `lanzar_gui`, pero el lanzador de la raíz no lo usa: entra por `gui_tk`.

`lanzar_gui` en `src/gui/app.py` crea `BiodiversidadApp`, programa `avisar_migraciones` con `after(0, ...)` y entra en `mainloop()`. El aviso va después de abrir la ventana: un diálogo modal antes del bucle dejaría la interfaz sin eventos.

## La regla del hilo

Tkinter solo se toca desde el hilo principal. Consulta, ingesta, indicadores y miniaturas van en otro hilo. Ese hilo no llama a `after()` ni cambia un botón. Deja la acción en la cola y el hilo principal la aplica.

`Contexto` (`src/gui/app.py`) es esa cola:

| Método | Qué hace |
|---|---|
| `sesion` | Por defecto `get_session` de `src/database.py`. Cada `with self.ctx.sesion()` confirma al salir. |
| `log` | Encola texto para el registro de Traer datos. |
| `en_principal(accion)` | Encola un cambio de widget. |
| `procesar` | Vacía las dos colas cada 150 ms con `ventana.after`. Las protege un `threading.Lock`. |
| `publicar` / `suscribir` | Avisan a otras pestañas. `publicar` ejecuta el callback en el hilo que llama: no es lo mismo que `en_principal`. |

`EstadoCompartido`, dentro del mismo contexto, es memoria del proceso: si la base responde, el mapa etiqueta → clave, la categoría UICN, los países y si faltan migraciones. No es una tabla. Se rellena al arrancar y al pulsar Actualizar conteos, y se pierde al cerrar.

`TareaEnSegundoPlano` (`src/gui/hilos.py`) es el hilo demonio de una pestaña. `iniciar` limpia el `Event` y arranca el trabajo. `cancelada()` lo consulta. `publicar_progreso` mete la barra en `en_principal`. Cancelar no mata el hilo: la ingesta mira `cancelada()` entre páginas y entre trozos.

Un `messagebox` también es widget. En Traer datos, la pregunta de “¿supera el máximo?” se pide con `en_principal` y el hilo de trabajo espera la respuesta.

## Qué construye la ventana

`BiodiversidadApp` hereda de `tk.Tk`. Título «Biodiversidad GBIF». Arriba, la etiqueta de conexión (`gui.comun.etiqueta_conectada`), **Actualizar conteos** y **SALIR** (`destroy`). El centro del primer botón queda en el centro de la barra; SALIR va a su derecha.

Debajo, un `ttk.Notebook`. Las clases están en la tupla `PESTANAS`, en este orden:

| Pestaña | Clase | Fichero | Documento |
|---|---|---|---|
| Traer datos de GBIF | `PestanaDescarga` | `src/gui/pestana_descarga.py` | [08](./08_gui_pestana_descarga.md) |
| Consultar | `PestanaConsultar` | `src/gui/pestana_consultar.py` | [12](./12_gui_pestana_consultar.md) |
| Indicadores | `PestanaIndicadores` | `src/gui/pestana_indicadores.py` | [13](./13_gui_pestana_indicadores.md) |
| Galería | `PestanaGaleria` | `src/gui/pestana_galeria.py` | [14](./14_galeria.md) |

Cada una recibe el marco de su pestaña y el mismo `Contexto`. Añadir una pestaña es un módulo nuevo y una línea en `PESTANAS`.

Al arrancar, `avisar_migraciones` llama a `herramientas.migrar.aviso_arranque`. Si falta alguna, pone `migraciones_pendientes` y desactiva el botón de descarga: la ventana no guarda hasta `uv run python -m herramientas.migrar`.

A los 200 ms, `refrescar_resumen_bd` lee en un hilo, con `BiodiversidadRepository`: conteos, fichas de especie, países, comunidades y provincias. El resultado vuelve por `en_principal` a `_aplicar_resumen`, que rellena los combos de Consultar, Indicadores y Galería y, la primera vez, ejecuta la consulta. Cuando Traer datos publica `descarga_lista`, la ventana repite ese refresco.

## Lo que comparten, sin ser una pestaña

| Fichero | Papel |
|---|---|
| `src/gui/comun.py` | No crea controles. Fechas, países, `ControlesConsulta`, `ControlesIndicador` y `filtro_kpi`, que arma el `FiltroKpi` de `src/kpis/`. Etiquetas de la barra: `MySQL · base` o `SQLite · archivo`, sin contraseña. |
| `src/gui/filtros.py` | Sí crea controles: la rejilla de Indicadores, incluida la casilla de uso comercial. |
| `src/gui/uicn.py` | Texto y color de la categoría global (CR, EN, VU, NT, LC). La nota dice que no es el catálogo español. `etiqueta_especie` da el rótulo `Canis lupus — lobo`. |
| `src/gui/hilos.py` | El hilo y la cancelación. Documento [09](./09_gui_hilos.md). |

La ventana en sí está en [11](./11_gui_app.md). La fachada, en [10](./10_gui_tk.md).

## Qué de `src/` usa cada pestaña

Traer datos es la única que escribe. El resto lee filas ya confirmadas.

| Pestaña | Llama en `src/` |
|---|---|
| Traer datos | `gbif_cliente.listar_especies_con_coordenadas` (catálogo), `paises_gbif.buscar_paises`, `descarga.listar_gadm_nivel1` y el tope `descarga_max`. El botón llama a `servicio_ingesta.ejecutar_ingesta` con `sesion_bd=self.ctx.sesion`. El historial usa `listar_ingestas` y puede reanudar con `reanudar_id`. El recorrido hasta la fila está en [15](./15_flujo_peticion_a_fila.md). |
| Consultar | `repository.contar_ocurrencias` y `buscar_ocurrencias`. La frase de licencias excluidas sale de `kpis.publicadores.texto_exclusion_licencia`. CSV, JSON y mapa, de `exportacion_gbif`. Coordenadas atípicas, de `kpis.atipicos`. La tabla pinta objetos `Ocurrencia` de `models.py`. |
| Indicadores | `kpis.vista.filas_indicador` arma el árbol. `kpis.grafico.figuras_indicador` dibuja, y `FigureCanvasTkAgg` mete la figura en la pestaña. El informe llama a `informes.generar.generar_informe` y abre el HTML. La cuadrícula GeoJSON sale de `kpis.espacial.geojson_del_filtro`. |
| Galería | Los mismos filtros que Consultar. `repository.buscar_ocurrencias` trae las filas. `galeria_imagenes` decide si la foto se incrusta (`foto_permitida`); con uso comercial también `licencias.normalizar_licencia`. Las miniaturas bajan en un grupo de hilos y se pintan con Pillow en el hilo principal. |

```mermaid
flowchart TB
  raiz[app_tkinter.py]
  fachada[src/gui_tk.py]
  app[src/gui/app.py]
  subgraph pestanas [src/gui]
    desc[pestana_descarga]
    cons[pestana_consultar]
    ind[pestana_indicadores]
    gal[pestana_galeria]
  end
  raiz --> fachada --> app
  app --> desc
  app --> cons
  app --> ind
  app --> gal
  desc --> si[servicio_ingesta]
  desc --> gc[gbif_cliente]
  cons --> repo[repository]
  cons --> exp[exportacion_gbif]
  ind --> kpis[kpis]
  ind --> inf[informes]
  gal --> repo
  gal --> fotos[galeria_imagenes]
  si --> repo
```

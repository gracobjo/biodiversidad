# Tarea 2 Tkinter — Biodiversidad y GBIF (independiente)

Versión con ventana de la aplicación de consola `tarea2/`. No depende de `src/`,
de `herramientas/` ni de ninguna otra carpeta del proyecto: todo lo necesario
está en este directorio.

## Arranque

```powershell
# desde la raíz del proyecto
python tarea2Tkinter/app_tkinter.py

# o desde dentro de la carpeta
python app_tkinter.py
```

Requisitos: Python 3.10+ con `requests`, `sqlalchemy` y `truststore`
(`pip install -r requirements.txt`). El resto de la carpeta es stdlib y Tk.

## Qué hace

Dos pestañas:

1. **Traer datos de GBIF.** Escribe o elige un nombre científico, busca el taxón
   en el GBIF Backbone (búsqueda exacta), elige el alcance (todos los resultados
   de GBIF o solo el taxón aceptado exacto), el país ISO y el año. Descarga una
   vista previa (máximo 60 registros, páginas de 20) y guarda los que marques.
   Los ya guardados se detectan como duplicados y se omiten.
2. **Ocurrencias locales.** Lista con filtros (nombre, país, año), detalle de la
   fila, nota local editable, estado de revisión (`pending`, `reviewed`,
   `discarded`), ficha del registro en GBIF en el navegador y borrado de la
   copia local (nunca de GBIF).

## Datos

- Base por defecto: `tarea2Tkinter/data/tarea2tkinter.sqlite` (se crea sola).
- Otra base: variable de entorno `TAREA2TK_DB_URL`
  (por ejemplo `sqlite:///otra.sqlite` o una URL MySQL).
- La tabla es la misma que la de la consola (`occurrences`), así que puede
  abrir la base de `tarea2` apuntando `TAREA2TK_DB_URL` a
  `sqlite:///tarea2/data/tarea2.sqlite`.

## Estructura

| Archivo | Origen |
|---|---|
| `app_tkinter.py` | Copia adaptada del lanzador principal (inserta su propia carpeta en `sys.path`). |
| `models.py`, `repository.py`, `gbif_client.py` | Copias de `tarea2/`. |
| `database.py` | Copia de `tarea2/database.py` con ruta y variable de entorno propias (`TAREA2TK_DB_URL`, `data/` local). |
| `servicio.py` | Lógica de importación de `tarea2/app.py`, sin diálogos de consola. |
| `gui/app.py` | Adaptación de la ventana de la aplicación principal (cuaderno, cola de eventos, conteo fuera del hilo). |
| `gui/hilos.py` | Copia del módulo de hilos de la aplicación principal. |
| `gui/pestana_importar.py` | Pestaña equivalente a la opción 1 del menú de consola. |
| `gui/pestana_local.py` | Pestaña equivalente a las opciones 2 a 6 (listar, detalle, nota, revisión, borrado). |

## Límites heredados de la tarea 2

- Máximo 60 registros por importación; el filtro exacto solo se aplica a los
  recuperados, no al total de GBIF.
- La descarga exige coordenadas (`hasCoordinate=true`).
- La búsqueda taxonómica es exacta: sin coincidencia no se inventa la clave.

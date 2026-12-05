# Tarea 2 Tkinter — Biodiversidad y GBIF

Versión con ventana completa de la tarea 2. Usa exactamente el mismo código
de la aplicación principal (`src/`): las cuatro pestañas completas (Traer datos
de GBIF, Consultar, Indicadores, Galería), pero con su propia base de datos
independiente.

## Arranque

```powershell
# desde la raíz del proyecto
python tarea2Tkinter/app_tkinter.py
```

Requisitos: los mismos que la aplicación principal (`uv sync` desde la raíz).
No necesita instalación adicional.

## Qué tiene

Las mismas cuatro pestañas de `app_tkinter.py`:

| Pestaña | Qué hace |
|---|---|
| **Traer datos de GBIF** | Busca el taxón en el Backbone, descarga por países y periodo, catálogo de especies por clase, buscador de países, historial de ingestas. |
| **Consultar** | Tabla filtrable con todos los campos, ficha del registro, exportar CSV/JSON/mapa HTML. |
| **Indicadores** | Volumen, territorio, cobertura, evidencia, diversidad, espacial, tendencias y más. |
| **Galería** | Miniaturas de las fotografías de los registros con caché en disco. |

## Base de datos

- Por defecto: `tarea2Tkinter/data/tarea2tkinter.sqlite` (se crea sola al arrancar).
- Otra base: variable de entorno `TAREA2TK_DB_URL` antes de lanzar:
  ```powershell
  $env:TAREA2TK_DB_URL = "sqlite:///ruta/a/otra.sqlite"
  python tarea2Tkinter/app_tkinter.py
  ```
- El esquema es idéntico al de la aplicación principal: puedes apuntar
  `TAREA2TK_DB_URL` a `datos/gbif_biodiversidad.sqlite` para ver los datos
  ya descargados, o a la base de `tarea2` si quieres verla con la GUI completa.

## Diferencia con `app_tkinter.py` (raíz)

La única diferencia es la base de datos. Todo el código de la GUI, el ORM, los
indicadores y los informes es el mismo; vive en `src/` y se reutiliza sin copiarlo.

## Estructura

```
tarea2Tkinter/
├── app_tkinter.py   ← lanzador (añade src/ al path, fija DB_URL, crea tablas y lanza)
├── data/            ← base SQLite local (creada al primer arranque)
└── README.md
```

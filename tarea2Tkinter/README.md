# Tarea 2 Tkinter — demostración desde cero

> **Propósito exclusivo:** mostrar el funcionamiento de la aplicación partiendo
> de una base de datos vacía, sin interferir con los datos ya descargados en el
> proyecto principal. No es una versión alternativa ni un producto independiente:
> es un punto de entrada didáctico para recorrer el flujo completo
> (descargar → consultar → indicadores → galería) desde el primer registro.

## Cuándo usarla

- Para una demostración o presentación en la que se quiere empezar con la base
  en blanco y mostrar cómo se descarga una especie paso a paso.
- Para probar la aplicación sin tocar la base de datos de trabajo.
- Como referencia de cómo se inicializa el entorno desde cero en un equipo nuevo.

Para el uso habitual del día a día, arranca la aplicación principal desde la
raíz del proyecto:

```powershell
python app_tkinter.py
```

## Arranque

```powershell
# desde la raíz del proyecto
python tarea2Tkinter/app_tkinter.py
```

Requisitos: los mismos que la aplicación principal (`uv sync` desde la raíz).
No necesita instalación adicional.

## Qué muestra

Las mismas cuatro pestañas completas de la aplicación principal:

| Pestaña | Qué demuestra |
|---|---|
| **Traer datos de GBIF** | Cómo se resuelve el taxón, se descarga por países y periodo, se usa el catálogo de especies por clase y el buscador de países. |
| **Consultar** | Cómo se filtra y exporta (CSV, JSON, mapa HTML) con la base recién poblada. |
| **Indicadores** | Cómo se calculan volumen, territorio, diversidad, tendencias, etc. sobre los datos descargados. |
| **Galería** | Cómo se cargan las miniaturas de las fotografías de los registros. |

## Base de datos

Usa su propia base, separada de la del proyecto principal:

- Por defecto: `tarea2Tkinter/data/tarea2tkinter.sqlite` (se crea sola al arrancar).
- Otra base: variable de entorno `TAREA2TK_DB_URL` antes de lanzar:
  ```powershell
  $env:TAREA2TK_DB_URL = "sqlite:///ruta/a/otra.sqlite"
  python tarea2Tkinter/app_tkinter.py
  ```
- El esquema es idéntico al de la aplicación principal: si se apunta
  `TAREA2TK_DB_URL` a `datos/gbif_biodiversidad.sqlite` se ven los datos
  ya descargados con la GUI completa.

## Código

No duplica nada. El lanzador (`app_tkinter.py`) hace tres cosas:

1. Añade `src/` al path.
2. Fija `DB_URL` a la base propia antes de que el motor se cree.
3. Crea las tablas, aplica migraciones y lanza `BiodiversidadApp`, que es
   exactamente la misma clase que arranca `app_tkinter.py` del raíz.

```
tarea2Tkinter/
├── app_tkinter.py   ← lanzador (50 líneas)
├── data/            ← SQLite vacío, creado al primer arranque
└── README.md
```

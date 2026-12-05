# Inicio rápido (v0.2.0)

Si acabas de abrir el proyecto o has perdido el hilo tras muchos cambios, la referencia de uso es:

**[GUIA_USO.md](./GUIA_USO.md)** — qué es la 0.2.0, arranque, Tkinter, consola, Streamlit, publicación y avisos.

## Arranque en 5 minutos

```powershell
.venv\Scripts\Activate.ps1
uv sync
cp .env.example .env
# Edita DB_URL=sqlite:///datos/gbif_biodiversidad.sqlite
# o mysql+mysqlconnector://…
uv run python -m herramientas.crear_bd   # solo base vacía
uv run python -m herramientas.migrar
uv run python app_tkinter.py
```

Cuadro web (solo lectura):

```powershell
uv run streamlit run app_web.py
```

Comprobación opcional: `uv run pytest -q` ejecuta la suite sin red ni tu `.env`.

## Qué abrir según el rol

| Quieres… | Abre |
| --- | --- |
| Usar la app de punta a punta | [GUIA_USO.md](./GUIA_USO.md) |
| Descargar e indicar | `app_tkinter.py` |
| Compartir un panel | `app_web.py` + `herramientas.exportar_sqlite` |
| Cribar una parcela y entender su consulta a GBIF | [GUIA_CRIBADO_GBIF.md](./GUIA_CRIBADO_GBIF.md) |
| Entender la muestra *Canis lupus* | `notebooks/exploracion_01_…` + `datos/registros_gbif_brutos.json` |
| Ver el ORM | `notebooks/consultas_orm_mysql.ipynb` |
| API GBIF en prosa | [GUIA_API_GBIF.md](./GUIA_API_GBIF.md) |
| Pipeline técnico | [documentacion_del_pipeline.md](./documentacion_del_pipeline.md) |

## Documentación viva vs histórica

Actualizados con la app: [GUIA_USO.md](./GUIA_USO.md), [GUIA_CRIBADO_GBIF.md](./GUIA_CRIBADO_GBIF.md), este archivo, [UML.md](./UML.md), [ESPECIFICACION_REQUISITOS.md](./ESPECIFICACION_REQUISITOS.md), [CASOS_DE_USO.md](./CASOS_DE_USO.md), [CUADERNOS.md](./CUADERNOS.md), [documentacion_del_pipeline.md](./documentacion_del_pipeline.md), el README raíz y [CHANGELOG.md](../CHANGELOG.md).

[MANUAL_USUARIO.md](./MANUAL_USUARIO.md) mezcla la muestra de los cuadernos 01 y 04 con notas de la GUI actual; para el día a día manda la guía de uso.

[VISION_GENERAL.md](./VISION_GENERAL.md) y [RESUMEN_EJECUTIVO.md](./RESUMEN_EJECUTIVO.md) resumen el proyecto; si discrepan de la guía, manda la guía. En `docs/exportaciones/`, `ingesta_gbif_mysql.md` es una traza de la ingesta antigua (`volcarEndpoints`, retirado).

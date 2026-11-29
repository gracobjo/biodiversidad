# Inicio rápido (v0.2)

## Requisitos

- Python 3.14 y [uv](https://github.com/astral-sh/uv)
- MySQL 8 **o** un SQLite (local o exportado)
- Opcional: credenciales GBIF Download API en `.env`

## Arranque en 5 minutos

```bash
uv sync
cp .env.example .env
# Edita DB_URL=mysql+mysqlconnector://… o sqlite:///datos/mi.sqlite
uv run python -m herramientas.crear_bd
uv run python -m herramientas.migrar
uv run python app_tkinter.py
```

Cuadro web (solo lectura):

```bash
uv run streamlit run app_web.py
```

## Qué abrir según el rol

| Quieres… | Abre |
|---|---|
| Descargar e indicar | `app_tkinter.py` |
| Compartir un panel | `app_web.py` + `herramientas.exportar_sqlite` |
| Entender la muestra *Canis lupus* | `notebooks/exploracion_01_…` + `datos/registros_gbif_brutos.json` |
| Ver el ORM | `notebooks/consultas_orm_mysql.ipynb` |
| API GBIF en prosa | [GUIA_API_GBIF.md](./GUIA_API_GBIF.md) |
| Pipeline técnico | [documentacion_del_pipeline.md](./documentacion_del_pipeline.md) |

## Documentación viva vs histórica

Actualizados con la app: este archivo, [UML.md](./UML.md), [CUADERNOS.md](./CUADERNOS.md), [documentacion_del_pipeline.md](./documentacion_del_pipeline.md), el README raíz y [MANUAL_USUARIO.md](./MANUAL_USUARIO.md) (parcial).

Con aviso **versión 0.1**: especificación de requisitos, casos de uso, visión general y resumen ejecutivo.

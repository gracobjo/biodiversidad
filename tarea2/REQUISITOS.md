# Requisitos — aplicación de consola de Tarea 2

Este documento describe únicamente la aplicación contenida en esta carpeta.
Para instalarla y usarla, consulta [README.md](README.md); el diseño está en
[DESARROLLO.md](DESARROLLO.md) y [UML.md](UML.md).

## Alcance

Una persona consulta GBIF, selecciona ocurrencias y gestiona copias locales
mediante un menú de texto y una base de datos. No modifica los registros
originales de GBIF.

## Requisitos funcionales

| ID | Funcionalidad implementada |
|---|---|
| RF-01 | Ofrecer los nombres científicos distintos de todas las ocurrencias locales por número o permitir introducir otro; buscarlo exactamente en GBIF y permitir seleccionar un taxón de los resultados. |
| RF-02 | Consultar ocurrencias del taxón con coordenadas, país ISO de dos letras y año opcional. El país predeterminado es `ES`. Permitir conservar los taxones relacionados de GBIF o filtrar por clave de taxón aceptado exacto, excluyendo subespecies y claves no comprobables. |
| RF-03 | Obtener páginas de 20 ocurrencias, hasta un máximo de 60 por importación. Informar del total de GBIF y del número recuperado. |
| RF-04 | Seleccionar varios resultados por número, escribir `todos` o cancelar con `0`. Guardar las selecciones en una transacción y omitir claves ya existentes. |
| RF-05 | Buscar copias locales por fragmento de nombre científico, país y año; listar hasta 50 resultados con la configuración del menú. |
| RF-06 | Consultar una ocurrencia local por su clave de GBIF y mostrar sus datos, nota y estado. |
| RF-07 | Modificar la nota local y cambiar el estado entre `pending`, `reviewed` y `discarded`. |
| RF-08 | Borrar una copia local únicamente tras la confirmación `s`. |
| RF-09 | Guardar el JSON original recibido y campos consultables de la ocurrencia, junto a sus anotaciones locales. |
| RF-10 | Crear la tabla local si falta y añadir `review_status` con valor `pending` a una base anterior que no tenga esa columna. |

## Requisitos operativos y límites

- Python 3.10 o posterior y dependencias de `requirements.txt`; acceso a
  Internet para consultas a GBIF.
- SQLite en `data/tarea2.sqlite` por defecto; `TAREA2_DB_URL` permite
  configurar otra URL SQLAlchemy. Las operaciones locales no requieren GBIF.
- Las escrituras del menú se ejecutan en transacciones; errores de entrada,
  GBIF y base de datos se comunican en consola.
- El filtro remoto exige coordenadas, pero **no** aplica filtros de licencia,
  incertidumbre o problemas geoespaciales. Revisa las condiciones de uso y
  la calidad de cada registro antes de reutilizarlo.
- Las primeras 60 ocurrencias no constituyen una descarga completa cuando
  GBIF informa de más resultados. Los registros son citas, no un censo ni
  una demostración de presencia o ausencia actual.
- No incluye Catastro, buffer, catálogo legal, mapas ni exportación de
  informes. Esas funcionalidades pertenecen a otra aplicación del repositorio.

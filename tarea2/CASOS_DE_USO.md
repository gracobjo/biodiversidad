# Casos de uso — aplicación de consola de Tarea 2

**Actor:** persona usuaria. **Sistemas:** API de GBIF y base local SQLite.
Los números corresponden al menú de `app.py`. Véanse [README.md](README.md)
para instalación y [REQUISITOS.md](REQUISITOS.md) para el alcance.

## CU-01: consultar GBIF e importar

**Precondiciones:** dependencias instaladas y conexión a GBIF.

1. Selecciona la opción **1** y elige por número un nombre guardado, o pulsa
   `0` para escribir otro, por ejemplo `Cervus elaphus`. Si la base está
   vacía, escribe el nombre directamente.
2. Selecciona un taxón de la lista; `0` cancela.
3. Elige resultados relacionados de GBIF o el taxón aceptado exacto; `0`
   cancela. El filtro exacto excluye subespecies y claves no comprobables.
4. Introduce país o pulsa Enter para `ES`; introduce un año o pulsa Enter
   para no filtrarlo.
5. Revisa el total informado por GBIF y los resultados recuperados. Escribe
   posiciones separadas por comas, `todos` o `0` para cancelar.
6. Se guardan en la base las ocurrencias seleccionadas que no existían; se
   muestran las claves guardadas y las omitidas por duplicadas.

**Límites:** se solicitan páginas de 20 y se ofrecen como máximo 60 registros.
La lista refleja las ocurrencias locales, no todas las especies de GBIF. La
selección se busca de nuevo en GBIF y puede no tener coincidencia exacta.
El filtro taxonómico exacto se aplica solo a los registros recuperados; el
total de GBIF incluye también los relacionados. Si se elige un sinónimo sin
clave aceptada comprobable, se muestra un error en lugar de filtrar.
Una selección inválida o un error de red se muestra en consola.

## CU-02: buscar y leer copias locales

1. Selecciona **2** y proporciona, opcionalmente, nombre, país y año. Cada
   campo vacío omite ese filtro; el menú muestra hasta 50 resultados.
2. Para ver una copia concreta, selecciona **3** e introduce su clave GBIF.

Si no hay coincidencias o la clave no existe, la consola lo indica.

## CU-03: editar nota o estado

1. Selecciona **4**, introduce la clave GBIF y escribe una nota; una nota
   vacía elimina la anterior.
2. Para cambiar el estado, selecciona **5**, introduce la clave y elige
   `1` (`pending`), `2` (`reviewed`) o `3` (`discarded`).

Las modificaciones afectan solo a la copia local. Una clave inexistente o
una selección inválida se comunica como error.

## CU-04: borrar una copia local

1. Selecciona **6** e introduce la clave GBIF.
2. Confirma con `s`; cualquier otra respuesta cancela.

Solo se borra la copia de la base local, nunca el registro publicado en GBIF.

## CU-05: salir

Selecciona **0** para terminar. El programa cierra la sesión HTTP y libera el
motor de base de datos.

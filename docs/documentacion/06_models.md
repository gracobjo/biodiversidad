# `src/models.py` — Modelos ORM

## 1. Responsabilidad

Este módulo define las entidades de la aplicación mediante el ORM de SQLAlchemy. Cada clase de modelo representa una tabla y sus atributos representan columnas o relaciones.

Los modelos describen la estructura de los datos; no son el lugar principal donde se realizan las consultas complejas ni donde se orquesta la ingesta.

## 2. Base declarativa

El módulo define o utiliza una clase `Base` declarativa. Los modelos heredan de ella para que SQLAlchemy registre sus tablas y metadatos.

Conceptualmente:

```python
class Taxon(Base):
    __tablename__ = "taxones"
    ...
```

`Base.metadata` reúne la información de las tablas mapeadas.

La creación efectiva del esquema depende del mecanismo de migraciones o inicialización de la aplicación. No debe suponerse que importar `models.py` ejecuta `create_all()`.

## 3. Entidades principales

El conjunto estudiado incluye modelos para:

- `Taxon`: información taxonómica.
- `NombreVernaculo`: nombres comunes en distintos idiomas y fuentes.
- `Organizacion`: organización publicadora.
- `Dataset`: conjunto de datos de origen.
- `Ocurrencia`: registro de presencia/observación procedente de GBIF.
- `Ingesta`: historial de procesos de incorporación.
- `EsfuerzoReferencia`: datos auxiliares de referencia del esfuerzo de muestreo.
- `MigracionAplicada`: control de migraciones aplicadas.

Consultar el código del commit de referencia para los nombres exactos de tablas, columnas, tipos, restricciones e índices antes de escribir SQL manual.

## 4. Columnas y claves

Una columna puede especificar:
- tipo SQL;
- clave primaria (`primary_key=True`);
- clave foránea (`ForeignKey`);
- nulabilidad;
- índice;
- valor predeterminado;
- restricciones.

Una clave primaria identifica una fila. Una clave foránea enlaza una fila con otra tabla y permite mantener integridad referencial.

## 5. Relaciones ORM

`relationship()` permite navegar entre entidades desde Python. `back_populates` declara los dos extremos de una relación.

Por ejemplo, una ocurrencia puede relacionarse con su taxón, dataset y organización. La relación ORM evita que la aplicación tenga que construir manualmente todos los JOIN para cada acceso sencillo.

En `Ocurrencia` se distinguen `taxon_key` y `species_key`: son referencias taxonómicas con significados diferentes. La relación `taxon` se asocia a `taxon_key`; no hay que asumir que ambas claves identifican siempre la misma entidad.

## 6. `Ocurrencia` y `raw_json`

La ocurrencia almacena campos normalizados útiles para filtrar, ordenar, mapear y analizar, además de `raw_json`, que conserva la respuesta original de GBIF.

Ventajas de `raw_json`:
- conserva campos que todavía no tienen columna;
- permite revisar el dato de origen;
- facilita incorporar posteriormente nuevos campos;
- reduce la necesidad de modificar el esquema por cada atributo adicional de GBIF.

Inconvenientes:
- ocupa más espacio;
- algunas consultas sobre campos JSON son menos sencillas;
- los datos importantes para filtros frecuentes suelen necesitar columnas normalizadas.

La estrategia es híbrida: columnas relacionales para los atributos principales y JSON para conservar información extensa o variable.

## 7. Propiedades Python de `Ocurrencia`

Se estudiaron propiedades como:
- `es_perro_domestico`;
- `es_lobo_silvestre`;
- `url_primera_imagen`;
- `habitat_json`;
- `__repr__`.

Una propiedad (`@property`) se calcula al acceder a ella. No equivale necesariamente a una columna almacenada en SQL.

Por tanto, que exista `ocurrencia.es_lobo_silvestre` no implica que haya una columna SQL con ese nombre.

## 8. Relaciones y carga de datos

Las relaciones pueden cargarse bajo demanda o mediante estrategias como `joinedload()` desde las consultas del repositorio. La definición de la relación en el modelo y la estrategia de carga de una consulta son conceptos distintos.

## 9. Relación con otros módulos

- `database.py` proporciona motor y sesiones.
- `repository.py` consulta y modifica los modelos.
- `servicio_ingesta.py` crea/actualiza registros a través del repositorio.
- Las interfaces consumen datos preparados por los servicios y repositorios.

## 10. Ideas para explicar en clase

- ORM significa mapear objetos Python a tablas relacionales.
- Una clase de modelo describe la estructura; una instancia representa una fila.
- `ForeignKey` expresa integridad referencial en la base de datos.
- `relationship()` facilita navegar entre objetos relacionados.
- Una propiedad calculada no es una columna.
- `raw_json` complementa, pero no sustituye, el diseño relacional.

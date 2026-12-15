# 13. Pestaña Indicadores (`src/gui/pestana_indicadores.py`)

## 1. Objetivo del módulo

El módulo `src/gui/pestana_indicadores.py` implementa la pestaña **Indicadores** de la aplicación de biodiversidad.

Su finalidad es analizar los registros ya guardados. El mapa de la ventana está en [16_ventana_tkinter.md](./16_ventana_tkinter.md). Las perspectivas son:

- Volumen de registros.
- Distribución territorial.
- Cobertura de los campos.
- Tipo de evidencia y estado de los ejemplares.
- Taxonomía.
- Calidad de los registros.
- Problemas de calidad.
- Organizaciones y datasets que publican los datos.
- Diversidad biológica.
- Distribución espacial.
- Tendencias y fenología.

La pestaña permite seleccionar un tema, establecer filtros y visualizar los resultados mediante:

1. Una tabla jerárquica con indicadores y valores.
2. Uno o varios gráficos.
3. Un mensaje de estado que informa sobre el resultado del cálculo.
4. La posibilidad de generar informes y exportaciones.

**Importante:** los indicadores se calculan sobre los datos almacenados en la base de datos. No se realiza una nueva descarga desde la API de GBIF.

Además, la aplicación incorpora una advertencia metodológica fundamental:

> Un conteo de registros mide publicación, no abundancia.

Esto significa que un mayor número de registros de una especie no demuestra necesariamente que existan más individuos de esa especie en la naturaleza. Puede reflejar diferencias en el esfuerzo de observación, la cobertura de los proyectos o la actividad de las instituciones que publican los datos.

---

## 2. Relación con la arquitectura de la aplicación

La pestaña Indicadores actúa como coordinadora entre la interfaz gráfica y los módulos especializados de cálculo.

El flujo general es:

```text
Usuario
   |
   v
PestanaIndicadores
(pestana_indicadores.py)
   |
   +--------------------------+
   |                          |
   v                          v
Filtros de la interfaz    Selección del tema
(gui/filtros.py)              |
   |                          |
   v                          |
ControlesIndicador            |
   |                          |
   v                          |
filtro_kpi()                  |
(gui/comun.py)                |
   |                          |
   v                          |
FiltroKpi                     |
(kpis/filtros.py)             |
   |                          |
   +-------------+------------+
                 |
                 v
          Hilo secundario
                 |
                 v
        Sesión SQLAlchemy
                 |
                 v
       Módulos especializados
              kpis/
                 |
          +------+------+
          |             |
          v             v
     filas_indicador()  figuras_indicador()
       kpis/vista.py      kpis/grafico.py
          |             |
          v             v
     NodoIndicador    Figuras Matplotlib
          |             |
          +------+------+
                 |
                 v
        Hilo principal Tkinter
                 |
          +------+------+
          |             |
          v             v
      Tabla KPI       Gráficos
```

La arquitectura separa tres responsabilidades:

- `pestana_indicadores.py`: interfaz y coordinación.
- `kpis/vista.py`: preparación de los datos para la tabla.
- `kpis/grafico.py`: construcción de los gráficos.

Los cálculos se apoyan en otros módulos de `kpis/`, especializados en cada área de análisis.

---

## 3. Imports y dependencias

### 3.1. Bibliotecas estándar

**threading**

Permite ejecutar los cálculos en segundo plano.

Es importante porque algunas consultas y cálculos estadísticos pueden tardar y no deben bloquear la ventana.

**typing**

Se importa `Any` para indicar tipos de datos flexibles.

### 3.2. Tkinter

Se utiliza Tkinter para construir y gestionar la interfaz:

- `tkinter`: variables, lienzos y elementos básicos.
- `messagebox`: mensajes de información, advertencias y errores.
- `ttk`: tablas, paneles, botones, etiquetas y controles.

### 3.3. Matplotlib

Se utiliza Matplotlib para generar los gráficos.

Destacan:

- `FigureCanvasTkAgg`: permite integrar una figura de Matplotlib dentro de una ventana Tkinter.
- `close`: se importa como `cerrar_figura` para cerrar las figuras anteriores y liberar recursos.

También se establece el backend:

```python
matplotlib.use("TkAgg")
```

Este backend permite utilizar Matplotlib con Tkinter.

### 3.4. Módulos internos

**`gui.comun`**

Proporciona elementos compartidos:

- `ControlesIndicador`
- `filtro_kpi`
- `filtro_lobo_visible`
- `nombres_de_familia`
- `opciones_familias`
- `paises_seleccionados`
- `pintar_etiqueta_uicn`
- `texto_marcas`

**`gui.filtros`**

Se importa:

```python
from gui.filtros import montar_filtros_indicador
```

Este módulo construye el formulario de filtros y crea las variables Tkinter que posteriormente utiliza la pestaña.

**`kpis.grafico`**

Se importa:

```python
from kpis.grafico import figuras_indicador
```

Su función es generar los gráficos correspondientes al tema seleccionado.

**`kpis.vista`**

Se importan:

```python
from kpis.vista import NodoIndicador, TEMAS, filas_indicador
```

- `TEMAS`: catálogo de indicadores disponibles.
- `NodoIndicador`: estructura de datos que representa una fila de la tabla.
- `filas_indicador()`: calcula y prepara la información que se mostrará en la tabla.

**`repository`**

Se importa `BiodiversidadRepository`, que permite consultar los datos almacenados mediante SQLAlchemy.

---

## 4. Clase principal: `PestanaIndicadores`

La clase principal es:

```python
class PestanaIndicadores:
```

Representa la pestaña Indicadores de la aplicación.

Tiene el atributo:

```python
titulo = "Indicadores"
```

Su constructor recibe:

- `padre`: el contenedor Tkinter donde se mostrará la pestaña.
- `ctx`: contexto compartido de la aplicación.

### 4.1. Constructor `__init__()`

El constructor inicializa el estado de la pestaña y llama a:

```python
self._construir()
```

Entre los atributos inicializados encontramos:

| Atributo | Responsabilidad |
|---|---|
| `ctx` | Contexto compartido de la aplicación. |
| `marco` | Contenedor gráfico de la pestaña. |
| `_kpi_ocupado` | Evita iniciar cálculos simultáneos. |
| `_canvas_kpi` | Lienzo de Matplotlib integrado en Tkinter. |
| `_paneles_kpi` | Lista de paneles y figuras calculadas. |
| `_tabla_kpi_visible` | Indica si la tabla está visible. |
| `_kpi_repartido` | Controla el ajuste inicial del espacio. |
| `_ajuste_grafico_pendiente` | Identifica un ajuste de tamaño programado. |
| `_kpi_visto` | Controla la primera activación de la pestaña. |
| `_exclusiones_manual` | Indica si el usuario ha modificado manualmente las exclusiones. |
| `_vars_especies_kpi` | Diccionario de variables asociadas a las especies seleccionables. |

Estos atributos permiten gestionar tanto los datos como el comportamiento visual de la pestaña.

---

## 5. Construcción de la interfaz: `_construir()`

Este método construye la estructura gráfica.

Lo primero que hace es llamar a:

```python
montar_filtros_indicador(self)
```

Esta llamada delega la construcción del formulario en `gui/filtros.py`.

Después crea la zona principal mediante varios paneles.

### 5.1. Panel de temas

Se utiliza:

```python
ttk.Treeview
```

para mostrar los temas disponibles.

Los temas se obtienen de:

```python
TEMAS
```

Cuando el usuario selecciona uno, se ejecuta:

```python
self.calcular_indicadores()
```

El evento utilizado es:

```python
<<TreeviewSelect>>
```

### 5.2. Panel de datos

Se crea otro `Treeview`, con las columnas:

| Columna | Contenido |
|---|---|
| Indicador | Nombre del indicador o sección. |
| Detalle | Información complementaria. |
| Registros | Número de registros. |
| % | Porcentaje correspondiente. |

Se configura con barras de desplazamiento horizontal y vertical.

El árbol permite representar información jerárquica: una sección puede contener varios indicadores y estos, a su vez, pueden contener elementos secundarios.

### 5.3. Panel de gráficos

Se crea un `LabelFrame` con el título "Gráfico".

Contiene:

- Un espacio para seleccionar el gráfico.
- Un botón para contraer o mostrar la tabla.
- Una etiqueta para informar de que todavía no existe ningún gráfico.
- Un `Canvas` que permite desplazarse por gráficos de gran tamaño.

### 5.4. Mensaje metodológico

La pestaña muestra inicialmente:

```text
Un conteo de registros mide publicación, no abundancia.
```

Este mensaje recuerda que los indicadores de volumen no deben interpretarse automáticamente como medidas de abundancia de las especies.

---

## 6. Construcción de filtros: `gui/filtros.py`

La pestaña no construye directamente todos los controles. Delega esta responsabilidad en:

```python
montar_filtros_indicador(pestana)
```

Esta función recibe la propia instancia de `PestanaIndicadores` y crea los controles, almacenando sus variables como atributos de esa instancia.

Es una decisión de diseño importante: el formulario se mantiene separado de la lógica principal de la pestaña.

### 6.1. Filtro geográfico

Permite seleccionar:

- País.
- Comunidad autónoma.
- Provincia.

El país inicial es:

```python
"ES + PT"
```

Es decir, España y Portugal.

Esta selección inicial evita comenzar con todos los registros de la base de datos, ya que el volumen de información puede hacer que la primera consulta resulte demasiado pesada.

### 6.2. Filtro taxonómico

Permite seleccionar:

- Familia.
- Especies concretas.

También incorpora un botón para seleccionar todas las especies y otro para limpiar la selección.

Las especies se presentan mediante casillas de verificación.

Junto a cada especie puede aparecer una etiqueta relacionada con su categoría UICN.

### 6.3. Filtro temporal

Permite indicar:

- Fecha inicial.
- Fecha final.

Se admiten valores como:

```text
2018
```

o:

```text
2018-03-01
```

El procesamiento de estos valores se realiza posteriormente en las funciones auxiliares.

### 6.4. Filtros avanzados

El formulario incorpora diferentes exclusiones y condiciones:

| Filtro | Finalidad |
|---|---|
| Excluir problemas graves | Eliminar registros con problemas graves. |
| Excluir duplicados probables | Evitar determinados duplicados. |
| Solo amenazadas | Limitar el análisis a categorías CR, EN y VU. |
| Separar lobo y perro | Distinguir ambos grupos. |
| Excluir domésticas | Excluir especies domésticas. |
| Excluir coordenadas atípicas | Excluir registros con coordenadas anómalas. |
| Excluir incertidumbre alta | Excluir coordenadas con incertidumbre elevada. |
| Solo península | Limitar el ámbito geográfico a la península. |
| Excluir retirados | Excluir registros retirados de GBIF. |
| Solo uso comercial | Limitar las licencias a CC0 y CC BY. |

También existen dos intervalos temporales adicionales:

- Periodo A.
- Periodo B.

Estos periodos permiten realizar comparaciones temporales en los indicadores que los utilizan.

### 6.5. Acciones disponibles

El formulario incorpora tres botones principales:

- Calcular.
- Exportar cuadrícula.
- Generar informe.

También dispone de un botón para mostrar u ocultar los filtros avanzados.

---

## 7. Preparación de los controles: `_controles()`

Este método recoge los valores actuales de los controles gráficos.

Devuelve un objeto:

```python
ControlesIndicador
```

Este objeto agrupa la información introducida por el usuario.

Entre sus propiedades están:

- País.
- Fechas.
- Comunidad.
- Provincia.
- Familia.
- Especies seleccionadas.
- Filtro del lobo.
- Exclusiones de calidad.
- Uso comercial.
- Periodos A y B.

También incorpora:

```python
self.ctx.estado.mapa_taxones
```

Este diccionario permite relacionar los nombres de las especies con sus identificadores taxonómicos.

La finalidad de `_controles()` es recoger los valores de la interfaz, no ejecutar las consultas.

---

## 8. Conversión a `FiltroKpi`: `filtro_kpi()`

La función `filtro_kpi()` se encuentra en `gui/comun.py`.

Recibe un objeto `ControlesIndicador` y devuelve un objeto:

```python
FiltroKpi
```

La transformación puede representarse así:

```text
Controles gráficos
       |
       v
ControlesIndicador
       |
       v
filtro_kpi()
       |
       v
FiltroKpi
       |
       v
Módulos de análisis KPI
```

### 8.1. ¿Por qué se necesita `FiltroKpi`?

Porque los controles gráficos utilizan variables y textos propios de Tkinter.

Los módulos de análisis necesitan recibir criterios de consulta organizados y normalizados.

`FiltroKpi` proporciona una estructura común para todos los indicadores.

### 8.2. Conversión de las especies

La función recupera las especies seleccionadas y consulta sus identificadores en:

```python
controles.mapa_taxones
```

Los identificadores se guardan en:

```python
taxon_keys
```

Si no hay especies seleccionadas, se puede utilizar la familia como criterio de filtrado.

### 8.3. Validación de periodos

Los campos de periodo deben contener años de cuatro cifras.

Por ejemplo:

```text
Periodo A: 2015 - 2018
Periodo B: 2020 - 2024
```

Si se introduce un valor incorrecto, se genera un `ValueError` con un mensaje explicativo.

### 8.4. Filtro del lobo

El filtro específico del lobo solamente se aplica cuando la selección de especies es compatible con ese criterio.

Se utiliza la función:

```python
es_canis_lupus()
```

De esta forma se evita aplicar una condición específica a especies que no corresponden al lobo.

---

## 9. Clase `FiltroKpi`: `kpis/filtros.py`

`FiltroKpi` es una clase de datos definida mediante:

```python
@dataclass(frozen=True)
class FiltroKpi:
```

Es una estructura inmutable.

Esto significa que, una vez creado el objeto, sus campos no deben modificarse directamente.

Entre sus atributos encontramos:

| Atributo | Función |
|---|---|
| `paises` | Países incluidos. |
| `anio_min` | Año mínimo. |
| `anio_max` | Año máximo. |
| `fecha_desde` | Fecha inicial. |
| `fecha_hasta` | Fecha final. |
| `comunidad` | Comunidad seleccionada. |
| `provincia` | Provincia seleccionada. |
| `familia` | Familia taxonómica. |
| `taxon_keys` | Identificadores taxonómicos seleccionados. |
| `excluir_graves` | Excluir problemas graves. |
| `excluir_duplicados` | Excluir duplicados probables. |
| `solo_amenazadas` | Limitar a especies amenazadas. |
| `excluir_domesticas` | Excluir especies domésticas. |
| `excluir_retirados` | Excluir registros retirados. |
| `uso` | Condición de licencia. |
| `periodo_a_desde` | Inicio del periodo A. |
| `periodo_a_hasta` | Final del periodo A. |
| `periodo_b_desde` | Inicio del periodo B. |
| `periodo_b_hasta` | Final del periodo B. |

También incluye otros criterios relacionados con el análisis espacial y taxonómico.

### 9.1. Función `condiciones()`

Esta función convierte el filtro en condiciones compatibles con SQLAlchemy.

Utiliza:

```python
BiodiversidadRepository(session)._filtros_ocurrencias(...)
```

Es importante porque reutiliza la lógica de filtrado del repositorio.

Así se evita duplicar todas las condiciones de consulta en cada módulo KPI.

### 9.2. Función `aplicar()`

Recibe una consulta y añade las condiciones correspondientes.

Conceptualmente:

```python
consulta = consulta.where(*clausulas)
```

Si no existen condiciones, devuelve la consulta sin modificarla.

### 9.3. Función `porcentaje()`

Calcula un porcentaje a partir de una parte y un total.

La fórmula utilizada es:

```text
porcentaje = 100 × parte / total
```

Si el total es cero o negativo, devuelve cero para evitar una división inválida.

---

## 10. Gestión de familias y especies

La pestaña utiliza varios métodos para gestionar la selección taxonómica.

### 10.1. `_rellenar_familias_kpi()`

Obtiene las familias disponibles mediante:

```python
opciones_familias()
```

Actualiza los valores del `Combobox`.

Si la familia seleccionada deja de estar disponible, vuelve a:

```text
Todas las familias
```

### 10.2. `_rellenar_especies_kpi()`

Obtiene las especies correspondientes a la familia seleccionada mediante:

```python
nombres_de_familia()
```

Después:

1. Elimina las casillas anteriores.
2. Reinicia el diccionario de variables.
3. Crea una casilla por especie.
4. Conserva, cuando corresponde, las selecciones anteriores.
5. Añade la etiqueta UICN.
6. Actualiza la visibilidad del filtro del lobo.

### 10.3. `_especies_marcadas()`

Devuelve una lista con los nombres de las especies cuyas casillas están seleccionadas.

### 10.4. `_marcar_todas_especies_kpi()`

Marca todas las especies disponibles.

### 10.5. `_limpiar_especies_kpi()`

Desmarca todas las especies.

La ausencia de selección no significa necesariamente que no se analice ninguna especie: en este diseño se incluyen todas las especies de la familia seleccionada.

### 10.6. `_actualizar_filtro_lobo_kpi()`

Comprueba si tiene sentido mostrar el filtro del lobo.

Utiliza:

```python
filtro_lobo_visible()
```

También actualiza el texto que informa de cuántas especies están seleccionadas.

---

## 11. Actualización de los filtros geográficos

La pestaña permite seleccionar país, comunidad autónoma y provincia.

### 11.1. `_al_cambiar_pais_kpi()`

Se ejecuta cuando el usuario cambia el país.

Llama a:

```python
_recargar_territorio_kpi()
```

### 11.2. `_al_cambiar_comunidad_kpi()`

Se ejecuta cuando cambia la comunidad.

Primero restablece la provincia:

```text
Todas las provincias
```

Después vuelve a cargar las opciones territoriales.

### 11.3. `_recargar_territorio_kpi()`

Comprueba que la base de datos esté disponible.

A continuación crea un hilo secundario que:

1. Abre una sesión.
2. Crea `BiodiversidadRepository`.
3. Obtiene los países seleccionados.
4. Consulta las comunidades.
5. Consulta las provincias.
6. Envía los resultados al hilo principal.

Se utilizan los métodos del repositorio:

```python
repo.listar_comunidades()
repo.listar_provincias()
```

### 11.4. `poner_paises()`

Actualiza las opciones del selector de países.

### 11.5. `actualizar_territorio()`

Obtiene las comunidades y provincias directamente desde el repositorio recibido como parámetro.

### 11.6. `aplicar_territorio()`

Actualiza los `Combobox` de comunidades y provincias.

No realiza consultas a la base de datos: recibe las listas ya preparadas.

### 11.7. `aplicar_catalogo()`

Actualiza el catálogo taxonómico de la pestaña:

- Familias.
- Especies.

---

## 12. Los once temas de indicadores

Los temas disponibles están definidos en `kpis/vista.py`, mediante la constante:

```python
TEMAS
```

Son los siguientes:

| Clave | Nombre mostrado | Qué analiza |
|---|---|---|
| `volumen` | Volumen | Registros por país, año y mes. |
| `territorio` | Territorio | Distribución por comunidad, provincia y municipio. |
| `cobertura` | Cobertura de campos | Presencia de información en distintos campos. |
| `evidencia` | Evidencia y estado | Tipo de evidencia, vitalidad, sexo y fase vital. |
| `taxonomia` | Taxonomía | Especies, categorías UICN y relaciones taxonómicas. |
| `calidad` | Calidad del registro | Fotografías, hábitat e incertidumbre de coordenadas. |
| `issues` | Problemas de calidad | Problemas por código, gravedad y dataset. |
| `publicadores` | Quién publica | Datasets, organizaciones, licencias y registradores. |
| `diversidad` | Diversidad | Riqueza, índices de diversidad y estimaciones. |
| `espacial` | Espacial | EOO, AOO y distribución espacial. |
| `tendencias` | Tendencias y fenología | Evolución temporal y distribución mensual. |

Cada tema dispone de sus propias funciones de cálculo.

---

## 13. Cálculo de indicadores: `calcular_indicadores()`

Este es el método central de la pestaña.

Se ejecuta cuando el usuario pulsa el botón Calcular o selecciona un tema.

### 13.1. Comprobación de concurrencia

Primero comprueba:

```python
self._kpi_ocupado
```

Si ya existe un cálculo en curso, no inicia otro.

Esto evita lanzar varias operaciones simultáneas desde la pestaña.

### 13.2. Recuperación del tema

Obtiene el tema seleccionado en:

```python
self.temas_kpi.selection()
```

Si no hay ningún tema, muestra un mensaje indicando que debe seleccionarse uno.

### 13.3. Exclusiones automáticas

Si el usuario no ha modificado manualmente las exclusiones, el método adapta algunos filtros al tema seleccionado.

Por ejemplo:

- Para `espacial` y `tendencias`, activa exclusiones relacionadas con domésticas, problemas graves, duplicados y coordenadas atípicas.
- Para `espacial`, también activa la exclusión de incertidumbre alta.
- Para `tendencias`, activa el filtro de península.
- Para `diversidad`, activa la exclusión de especies domésticas.

Esta lógica intenta aplicar criterios de calidad adecuados al tipo de análisis.

El atributo:

```python
_exclusiones_manual
```

permite distinguir entre los valores automáticos y los que ha decidido el usuario.

### 13.4. Construcción del filtro

Se ejecuta:

```python
filtro = filtro_kpi(self._controles())
```

Si existe un error en los filtros, se muestra una advertencia.

### 13.5. Comprobación de la base de datos

Comprueba:

```python
self.ctx.estado.bd_ok
```

Si la base de datos no está preparada, publica el evento:

```python
pedir_refresco
```

### 13.6. Inicio del cálculo

Marca la pestaña como ocupada y modifica el cursor para indicar que se está trabajando.

Después inicia un hilo secundario.

Dentro del hilo se abre una sesión de SQLAlchemy y se ejecutan dos operaciones:

```python
nodos, estado = filas_indicador(tema, session, filtro)
```

y:

```python
paneles = figuras_indicador(tema, session, filtro)
```

La primera prepara los datos de la tabla.

La segunda genera las figuras de Matplotlib.

Finalmente, los resultados se envían al hilo principal:

```python
self.ctx.en_principal(
    lambda: self._aplicar_indicadores(nodos, paneles, estado)
)
```

---

## 14. Preparación de la tabla: `kpis/vista.py`

El módulo `kpis/vista.py` contiene la lógica que prepara los datos que se mostrarán en el árbol de indicadores.

Su función principal es:

```python
filas_indicador(tema, session, filtro)
```

Recibe:

- `tema`: el indicador seleccionado.
- `session`: sesión de SQLAlchemy.
- `filtro`: objeto `FiltroKpi`.

Devuelve:

```python
nodos, estado
```

### 14.1. Clase `NodoIndicador`

Es una clase de datos:

```python
@dataclass(frozen=True)
class NodoIndicador:
```

Contiene:

| Atributo | Función |
|---|---|
| `titulo` | Nombre del indicador. |
| `detalle` | Información complementaria. |
| `registros` | Número de registros. |
| `porcentaje` | Porcentaje calculado. |
| `hijos` | Elementos secundarios del indicador. |

La propiedad `hijos` permite construir una estructura jerárquica.

Por ejemplo:

```text
Volumen
  |
  +-- Por país
  |     |
  |     +-- España
  |     +-- Portugal
  |
  +-- Por año
  |     |
  |     +-- 2020
  |     +-- 2021
  |
  +-- Por mes
```

Esta estructura es especialmente adecuada para representarla mediante un `Treeview`.

### 14.2. Selección del constructor

`filas_indicador()` utiliza un diccionario que relaciona cada tema con una función:

```python
constructores = {
    "volumen": _volumen,
    "territorio": _territorio,
    "cobertura": _cobertura,
    "evidencia": _evidencia,
    "taxonomia": _taxonomia,
    "calidad": _calidad,
    "issues": _issues,
    "publicadores": _publicadores,
    "diversidad": _diversidad,
    "espacial": _espacial,
    "tendencias": _tendencias,
}
```

De esta manera, cada tema utiliza su propio procedimiento.

Si el tema no existe, se genera un `ValueError`.

### 14.3. Funciones auxiliares

Entre las funciones auxiliares encontramos:

- `_n()`: formatea números.
- `_p()`: formatea porcentajes.
- `_traducir()`: traduce determinadas categorías.
- `_mes()`: convierte el número del mes en su nombre.
- `_conteos()`: transforma resultados de conteo en nodos.
- `_seccion()`: crea una sección con sus elementos secundarios.
- `_estado()`: genera el mensaje de estado.

### 14.4. Información adicional

La función también puede incorporar:

- Un aviso sobre exclusiones de licencia.
- Una sección de comparación por especies, cuando existen al menos dos especies comparables.

La comparación se prepara mediante:

```python
_nodo_comparacion()
```

---

## 15. Qué calcula cada tema

### 15.1. Volumen

La función `_volumen()` utiliza:

- `por_pais()`
- `por_anio()`
- `por_mes()`
- `por_pais_y_anio()`

Permite conocer la distribución de los registros por país y periodo temporal.

### 15.2. Territorio

La función `_territorio()` utiliza:

- `por_comunidad()`
- `por_provincia()`
- `por_municipio()`

El resultado muestra dónde se concentran los registros almacenados.

### 15.3. Cobertura de campos

La función `_cobertura()` utiliza:

```python
cobertura_campos()
```

Permite conocer cuántos registros tienen información disponible en determinados campos y qué porcentaje representan.

Es útil para estudiar la completitud de los datos.

### 15.4. Evidencia y estado

La función `_evidencia()` analiza:

- Tipo de evidencia.
- Vitalidad.
- Sexo.
- Fase vital.
- Individuos declarados.

Utiliza funciones del módulo `kpis/evidencia.py`.

Permite conocer qué tipo de observaciones componen los datos y qué información biológica se ha registrado.

### 15.5. Taxonomía

La función `_taxonomia()` utiliza:

- `lobo_y_perro()`
- `por_taxon()`
- `por_categoria_uicn()`
- `taxones_sin_ocurrencias()`
- `sin_taxon_en_catalogo()`

Permite analizar la clasificación taxonómica, las categorías globales UICN y la relación entre las fichas taxonómicas y las ocurrencias.

También permite distinguir los registros de lobo silvestre y perro doméstico.

### 15.6. Calidad del registro

La función `_calidad()` utiliza:

- `fotos_y_habitat()`
- `bandas_incertidumbre()`

Analiza la disponibilidad de fotografías y datos de hábitat, además de la incertidumbre de las coordenadas.

### 15.7. Problemas de calidad

La función `_issues()` utiliza:

- `por_codigo()`
- `por_gravedad()`
- `problemas_por_dataset()`
- `total_registros()`

Permite estudiar los problemas detectados en los registros, su gravedad y los datasets afectados.

### 15.8. Quién publica

La función `_publicadores()` utiliza:

- `catalogo_datasets()`
- `por_licencia()`
- `por_dataset()`
- `por_organizacion()`
- `pais_publicador_y_pais_avistamiento()`
- `top_registradores()`

Permite conocer qué organizaciones y datasets aportan información.

También analiza las licencias y la relación entre el país de la institución y el país del registro.

Una distinción importante es que el catálogo general de datasets puede mostrar información de toda la base, mientras que otros apartados están sujetos al filtro de consulta.

### 15.9. Diversidad

La función `_diversidad()` utiliza:

```python
por_unidad(session, filtro, "comunidad")
```

El análisis se realiza agrupando por comunidad autónoma.

Entre los resultados se encuentran:

- Riqueza observada de especies.
- Estimación Chao1.
- Índice de Shannon.
- Equidad de Pielou.
- Índice de Simpson.
- Información sobre el muestreo.
- Avisos sobre la fiabilidad.

También se incluye una sección con las especies que tienen más registros.

Es importante distinguir entre riqueza observada y riqueza estimada: Chao1 intenta estimar especies que podrían no estar representadas en la muestra.

### 15.10. Análisis espacial

La función `_espacial()` utiliza:

```python
por_especie()
```

Analiza dos medidas espaciales:

**EOO (Extent of Occurrence)**

Extensión de presencia. Representa la extensión geográfica que engloba las localizaciones conocidas de una especie.

**AOO (Area of Occupancy)**

Área de ocupación. Representa el área efectivamente ocupada dentro de la distribución considerada.

También se muestran:

- Celdas de 10 km.
- Número de registros utilizados.
- Registros excluidos.
- Motivos de exclusión.
- Fiabilidad.
- Variaciones entre periodos cuando existen datos comparables.

No debe confundirse el número de registros con el área de distribución: son magnitudes diferentes.

### 15.11. Tendencias y fenología

La función `_tendencias()` utiliza:

```python
por_tendencia()
```

Analiza:

- Evolución anual.
- Proporción normalizada cuando existe una referencia de esfuerzo.
- Fenología mensual.
- Fiabilidad de los datos.
- Año en curso.

En la representación se puede utilizar una tendencia calculada mediante Theil-Sen.

Si no existe información de esfuerzo de referencia, el gráfico muestra registros anuales, pero advierte de que no deben interpretarse como una proporción normalizada.

---

## 16. Generación de gráficos: `kpis/grafico.py`

La función principal es:

```python
figuras_indicador(tema, session, filtro)
```

Recibe el tema, la sesión de base de datos y el filtro.

Devuelve una lista de pares:

```python
[
    ("Título del panel", figura),
    ...
]
```

Cada figura es un objeto `Figure` de Matplotlib.

### 16.1. Diferencia entre tabla y gráficos

La tabla y los gráficos se calculan por separado:

| Módulo | Función |
|---|---|
| `kpis/vista.py` | Prepara los nodos de la tabla. |
| `kpis/grafico.py` | Construye las figuras. |

Ambos utilizan el mismo tema, sesión y filtro.

Por eso se intenta mantener la coherencia entre los valores de la tabla y los gráficos.

### 16.2. Funciones principales

Entre las funciones del módulo encontramos:

- `_figura()`: crea una figura de Matplotlib.
- `_vacia()`: representa un gráfico sin datos.
- `_barras()`: crea gráficos de barras horizontales o verticales.
- `_volumen()`: genera gráficos de volumen.
- `_territorio()`: genera gráficos territoriales.
- `_cobertura()`: representa la cobertura de campos.
- `_evidencia()`: representa tipos de evidencia y estados.
- `_taxonomia()`: representa información taxonómica.
- `_calidad()`: representa calidad del registro.
- `_issues()`: representa problemas de calidad.
- `_publicadores()`: representa información de publicación.
- `_espacial()`: representa EOO y AOO.
- `_tendencias()`: representa tendencias y fenología.
- `_diversidad()`: representa riqueza, Chao1 y curvas de acumulación.

### 16.3. Paneles múltiples

Algunos temas generan varios gráficos.

Por ejemplo, Volumen genera paneles de:

- Por país.
- Por año.
- Por mes.
- País y año.

Otros temas pueden generar paneles de comparación por especie.

Por eso la función devuelve una lista y no una única figura.

---

## 17. Aplicación de los resultados: `_aplicar_indicadores()`

Cuando termina el hilo secundario, los resultados vuelven al hilo principal.

Se ejecuta:

```python
_aplicar_indicadores(nodos, paneles, estado)
```

Este método realiza cuatro operaciones:

1. Actualiza la tabla mediante `_pintar_kpi()`.
2. Muestra los gráficos mediante `_mostrar_paneles()`.
3. Actualiza el mensaje de estado.
4. Restablece el estado de ocupación y el cursor.

Finalmente programa el ajuste de los paneles.

### 17.1. `_fallo_indicadores()`

Gestiona los errores que se producen durante el cálculo.

Restablece el estado de la pestaña y muestra un mensaje de error.

---

## 18. Presentación de la tabla: `_pintar_kpi()`

Este método elimina los elementos anteriores del `Treeview` y añade los nuevos nodos.

Para insertar cada elemento utiliza:

```python
_insertar_nodo_kpi()
```

### 18.1. `_insertar_nodo_kpi()`

Es una función recursiva.

Primero inserta el nodo actual y después recorre sus hijos.

Conceptualmente:

```text
Nodo principal
     |
     +-- Hijo 1
     |     |
     |     +-- Nieto 1
     |
     +-- Hijo 2
```

La recursividad permite representar estructuras jerárquicas sin tener que conocer previamente cuántos niveles existen.

Es una técnica especialmente útil para los resultados de los indicadores.

---

## 19. Presentación de los gráficos

### 19.1. `_mostrar_paneles()`

Recibe la lista de paneles generados por `figuras_indicador()`.

Primero cierra los gráficos anteriores mediante:

```python
_cerrar_graficos()
```

Después:

- Guarda los nuevos paneles.
- Limpia los selectores anteriores.
- Oculta el mensaje de gráfico vacío.
- Crea botones de selección si existen varios gráficos.
- Muestra el panel seleccionado.

### 19.2. `_elegir_panel_kpi()`

Recupera el índice del panel seleccionado y obtiene su figura.

Después integra la figura en Tkinter mediante:

```python
FigureCanvasTkAgg
```

Este componente permite mostrar una figura Matplotlib dentro de un contenedor Tkinter.

### 19.3. `_cerrar_graficos()`

Destruye el lienzo anterior y cierra las figuras existentes.

Esto es importante para evitar acumular objetos gráficos innecesarios cuando el usuario cambia de tema repetidamente.

### 19.4. Ajuste del tamaño

Se utilizan varios métodos:

- `_al_redimensionar_grafico()`
- `_ajustar_tamano_grafico()`
- `_rueda_grafico()`

Permiten adaptar el tamaño de las figuras al espacio disponible y desplazarse verticalmente cuando el gráfico es más grande que la ventana.

---

## 20. Mostrar y ocultar la tabla

La pestaña permite contraer la tabla para dedicar más espacio a los gráficos.

Se utiliza:

```python
_alternar_tabla_kpi()
```

Cuando la tabla está visible, el método la oculta.

Cuando está oculta, vuelve a insertarla en el `Panedwindow`.

También se utilizan:

- `_poner_tabla_corta()`
- `_repartir_paneles_kpi()`

Estos métodos ayudan a distribuir el espacio disponible entre la tabla y el gráfico.

---

## 21. Activación inicial: `al_mostrar()`

La ventana principal puede informar a la pestaña cuando se convierte en la pestaña activa.

El método:

```python
al_mostrar(activa)
```

comprueba si ya se había mostrado anteriormente.

La primera vez que se activa:

1. Marca la pestaña como vista.
2. Selecciona el tema `volumen`.
3. Comprueba si existen resultados.
4. Si todavía no hay datos calculados, llama a `calcular_indicadores()`.

Esto permite que la pestaña muestre inicialmente un análisis de volumen sin obligar al usuario a seleccionar manualmente el primer tema.

---

## 22. Generación de informes: `generar_informe()`

Este método permite generar un informe HTML con los datos filtrados.

Utiliza:

```python
from informes.generar import generar_informe
```

El procedimiento es:

1. Recoger los controles.
2. Construir el `FiltroKpi`.
3. Validar los filtros.
4. Crear o reutilizar una tarea en segundo plano.
5. Abrir una sesión de base de datos.
6. Ejecutar la generación del informe.
7. Recuperar la ruta del HTML.
8. Enviar el resultado al hilo principal.
9. Abrir el informe en el navegador.

Se utiliza la clase:

```python
TareaEnSegundoPlano
```

del módulo `gui.hilos`.

El informe muestra información como:

- Número de registros.
- Fotografías incrustadas.
- Ruta del documento generado.

La generación del informe está separada de la interfaz y delegada en el módulo `informes`.

---

## 23. Exportación de cuadrícula: `exportar_cuadricula()`

Este método permite exportar una cuadrícula geográfica en formato GeoJSON.

Utiliza:

```python
from kpis.espacial import geojson_del_filtro
```

### 23.1. Selección del destino

Se utiliza:

```python
filedialog.asksaveasfilename()
```

para que el usuario seleccione dónde guardar el archivo.

La extensión predeterminada es:

```text
.geojson
```

### 23.2. Exclusiones automáticas

Si el usuario no ha modificado manualmente las exclusiones, el método crea una nueva versión del filtro utilizando:

```python
dataclasses.replace()
```

Activa las siguientes exclusiones:

- Especies domésticas.
- Problemas graves.
- Duplicados probables.
- Coordenadas atípicas.
- Incertidumbre alta.

Esto permite aplicar criterios de calidad específicos a la exportación espacial.

### 23.3. Generación del archivo

En un hilo secundario:

1. Abre una sesión.
2. Ejecuta `geojson_del_filtro()`.
3. Convierte el resultado a JSON.
4. Escribe el archivo con codificación UTF-8.
5. Cuenta las entidades de la cuadrícula.

El número de celdas se obtiene de:

```python
len(datos["features"])
```

Finalmente se informa al usuario de que el archivo se ha generado.

---

## 24. Uso de hilos y comunicación con Tkinter

El módulo utiliza hilos secundarios para las operaciones que pueden tardar.

Entre ellas:

- Recarga de territorios.
- Cálculo de indicadores.
- Generación de informes.
- Exportación de cuadrículas.

La razón es evitar que las consultas y cálculos bloqueen la ventana.

El patrón general es:

```text
Hilo principal
     |
     | Acción del usuario
     v
Método de la pestaña
     |
     v
Hilo secundario
     |
     | Consultas y cálculos
     v
Resultados
     |
     v
ctx.en_principal()
     |
     v
Hilo principal
     |
     v
Actualización de Tkinter
```

El contexto compartido proporciona el mecanismo:

```python
self.ctx.en_principal()
```

para ejecutar las actualizaciones gráficas desde el hilo principal.

---

## 25. Ejemplo completo de ejecución

Imaginemos que queremos analizar el volumen de registros de biodiversidad en España y Portugal.

### Paso 1. El usuario abre Indicadores

La ventana principal activa la pestaña.

Se selecciona automáticamente el tema:

```text
Volumen
```

### Paso 2. Se configuran los filtros

El país inicial es:

```text
ES + PT
```

El usuario puede mantenerlo o modificarlo.

También puede seleccionar una familia, especies concretas y un intervalo de fechas.

### Paso 3. Se preparan los controles

Se ejecuta:

```python
_controles()
```

Se obtiene un objeto `ControlesIndicador`.

### Paso 4. Se construye el filtro

Se ejecuta:

```python
filtro_kpi()
```

El resultado es un objeto `FiltroKpi`.

### Paso 5. Se selecciona el tema

La clave del tema es:

```text
volumen
```

### Paso 6. Se inicia el cálculo

Se ejecuta:

```python
calcular_indicadores()
```

Se crea un hilo secundario y se abre una sesión SQLAlchemy.

### Paso 7. Se preparan los datos

Se ejecuta:

```python
filas_indicador()
```

Se obtienen los nodos que formarán la tabla.

### Paso 8. Se generan los gráficos

Se ejecuta:

```python
figuras_indicador()
```

Se obtienen las figuras de Matplotlib.

### Paso 9. Se actualiza la interfaz

Los resultados vuelven al hilo principal.

Se actualiza la tabla y se muestran los gráficos.

### Paso 10. El usuario explora los resultados

Puede cambiar de tema, modificar los filtros, comparar especies, generar informes o exportar una cuadrícula espacial.

---

## 26. Diferencia entre los tres módulos principales

Es importante saber explicar qué responsabilidad tiene cada módulo.

| Archivo | Responsabilidad | Resultado |
|---|---|---|
| `gui/pestana_indicadores.py` | Coordina la interfaz y los cálculos. | Presentación en Tkinter. |
| `kpis/vista.py` | Prepara los datos de la tabla. | Lista de `NodoIndicador`. |
| `kpis/grafico.py` | Construye los gráficos. | Lista de figuras Matplotlib. |

Podemos resumirlo de esta manera:

- La pestaña recibe las acciones del usuario.
- La vista prepara la información textual y numérica.
- El módulo de gráficos prepara las representaciones visuales.

Esta separación facilita el mantenimiento y permite modificar los gráficos sin tener que reconstruir toda la interfaz.

---

## 27. Conceptos de programación utilizados

| Concepto | Aplicación |
|---|---|
| Programación orientada a objetos | Clase `PestanaIndicadores`. |
| Dataclasses | `ControlesIndicador`, `FiltroKpi` y `NodoIndicador`. |
| Inmutabilidad | Uso de `frozen=True`. |
| Diccionarios | Asociación entre temas y funciones de cálculo. |
| Recursividad | Inserción de nodos jerárquicos. |
| Tkinter | Construcción de la interfaz. |
| Treeview | Representación jerárquica de los indicadores. |
| Matplotlib | Construcción de gráficos. |
| FigureCanvasTkAgg | Integración de Matplotlib con Tkinter. |
| SQLAlchemy | Acceso a los datos mediante sesiones. |
| Patrón repositorio | Reutilización de las consultas de la base de datos. |
| Hilos | Ejecución de operaciones en segundo plano. |
| JSON | Exportación de la cuadrícula GeoJSON. |
| Separación de responsabilidades | División entre interfaz, vista y gráficos. |

---

## 28. Guion para explicar el módulo al profesor

La pestaña Indicadores permite analizar los registros almacenados en la base de datos desde once perspectivas diferentes, como volumen, territorio, calidad, taxonomía, diversidad o tendencias.

La clase principal es `PestanaIndicadores`, que se encarga de coordinar la interfaz gráfica.

Los filtros se construyen en otro módulo, `gui/filtros.py`, y los valores seleccionados se agrupan en un objeto `ControlesIndicador`.

Después, la función `filtro_kpi()` transforma esos valores en un objeto `FiltroKpi`, que contiene las condiciones que se aplicarán a los cálculos.

Cuando el usuario selecciona un tema y pulsa Calcular, se ejecuta `calcular_indicadores()`. Este método inicia un hilo secundario para que las consultas no bloqueen la interfaz.

En ese hilo se abre una sesión SQLAlchemy y se ejecutan dos funciones diferentes.

La primera es `filas_indicador()`, del módulo `kpis/vista.py`, que prepara los datos que aparecerán en la tabla mediante objetos `NodoIndicador`.

La segunda es `figuras_indicador()`, del módulo `kpis/grafico.py`, que genera los gráficos utilizando Matplotlib.

Cuando termina el cálculo, los resultados vuelven al hilo principal de Tkinter, donde se actualizan la tabla y los gráficos.

Además, la pestaña permite generar informes HTML y exportar cuadrículas geográficas en formato GeoJSON.

Una ventaja importante de esta arquitectura es que cada módulo tiene una responsabilidad concreta y los cálculos se pueden mantener separados de la interfaz gráfica.

---

## 29. Resumen final

El módulo `pestana_indicadores.py` es el componente encargado de ofrecer una interfaz de análisis de los datos almacenados en la base de datos.

Sus principales responsabilidades son:

1. Mostrar los once temas de análisis.
2. Gestionar los filtros geográficos y taxonómicos.
3. Preparar el objeto `FiltroKpi`.
4. Ejecutar los cálculos en segundo plano.
5. Preparar la tabla de indicadores.
6. Mostrar gráficos de Matplotlib.
7. Permitir comparar especies.
8. Generar informes HTML.
9. Exportar cuadrículas GeoJSON.
10. Mantener la interfaz fluida mediante hilos.

**Idea clave para recordar:** `pestana_indicadores.py` coordina el análisis, pero delega los cálculos y las representaciones en módulos especializados. `kpis/vista.py` prepara los datos de la tabla y `kpis/grafico.py` genera los gráficos.

También es fundamental recordar que el número de registros representa actividad de publicación y observación, no necesariamente abundancia real de las especies.
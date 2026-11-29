"""Filtros, tabla e hilo de la ventana, sin crear Tk."""

from __future__ import annotations

import threading
import time
from datetime import date
from types import SimpleNamespace

import pytest

from gui.comun import (
    TAXON_LOBO,
    ControlesConsulta,
    ControlesIndicador,
    anadir_codigo_pais,
    aviso_ficha,
    especie_exportacion,
    etiqueta_conectada,
    fecha_registro,
    filtro_gbif,
    filtro_kpi,
    filtro_lobo_visible,
    filas_visibles,
    intervalo,
    leer_cota,
    leer_limite,
    maximo_por_pais,
    nombres_de_familia,
    opciones_familias,
    paises_ingesta,
    paises_seleccionados,
    parametros_consulta,
    siguiente_orden,
    tabla_exportacion,
    texto_ficha,
    texto_marcas,
    texto_resultados,
)
from gui.hilos import TareaEnSegundoPlano

MAPA = {"Canis lupus": TAXON_LOBO, "Vulpes vulpes": 5219243, "Canis lupus familiaris": 5219200}


def _consulta(**cambios) -> ControlesConsulta:
    base = dict(
        especie="Todas las especies",
        pais="ES + PT",
        desde="2020",
        hasta="",
        comunidad="Todas las comunidades",
        provincia="Todas las provincias",
        localidad="",
        limite="200",
        solo_lobo=False,
        mapa_taxones=MAPA,
    )
    base.update(cambios)
    return ControlesConsulta(**base)


def _indicador(**cambios) -> ControlesIndicador:
    base = dict(
        pais="Todos",
        desde="",
        hasta="",
        comunidad="Todas las comunidades",
        provincia="Todas las provincias",
        familia="Todas las familias",
        especies=(),
        solo_lobo=False,
        mapa_taxones=MAPA,
    )
    base.update(cambios)
    return ControlesIndicador(**base)


def _occ(**cambios):
    base = dict(
        occurrence_key=10,
        scientific_name="Canis lupus",
        country_code="ES",
        year=2024,
        month=3,
        day=2,
        comunidad_gadm="Andalucía",
        provincia_gadm="Almería",
        basis_of_record="HUMAN_OBSERVATION",
        vitality="ALIVE",
        decimal_latitude=36.8,
        decimal_longitude=-2.4,
        url_primera_imagen="https://foto",
        gbif_url=None,
        dataset=SimpleNamespace(title="iNat"),
        organizacion=SimpleNamespace(title="iNaturalist"),
        specific_epithet="lupus",
        infraspecific_epithet=None,
        locality="Cabo",
        habitat_json=None,
    )
    base.update(cambios)
    return SimpleNamespace(**base)


def test_leer_cota_acepta_anio_y_fecha_y_rechaza_el_resto():
    assert leer_cota("  ", "Desde") is None
    assert leer_cota("2018", "Desde") == (date(2018, 1, 1), True)
    assert leer_cota("2018-03-01", "Hasta") == (date(2018, 3, 1), False)
    with pytest.raises(ValueError, match="1500"):
        leer_cota("1499", "Desde")
    with pytest.raises(ValueError, match="2018-03-01"):
        leer_cota("marzo", "Hasta")


def test_intervalo_de_anios_no_se_mezcla_con_fechas():
    assert intervalo("2020", "2024") == {
        "anio_min": 2020,
        "anio_max": 2024,
        "fecha_desde": None,
        "fecha_hasta": None,
    }
    assert intervalo("", "")["anio_min"] is None
    mixto = intervalo("2018", "2018-06-01")
    assert mixto["anio_min"] is None
    assert mixto["fecha_desde"] == date(2018, 1, 1)
    assert mixto["fecha_hasta"] == date(2018, 6, 1)
    with pytest.raises(ValueError, match="posterior"):
        intervalo("2024", "2020")


def test_filtro_gbif_usa_year_o_event_date():
    assert filtro_gbif("", "") == {}
    assert filtro_gbif("2024", "2024") == {"year": "2024"}
    assert filtro_gbif("2020", "2024") == {"year": "2020,2024"}
    assert filtro_gbif("2020-03-01", "2020-03-02") == {"eventDate": "2020-03-01,2020-03-02"}


def test_paises_de_consulta_y_de_descarga():
    assert paises_seleccionados("Todos") is None
    assert paises_seleccionados("ES + PT") == ("ES", "PT")
    assert paises_seleccionados("pt, es") == ("ES", "PT")
    assert paises_seleccionados("fr") == ("FR",)
    assert paises_seleccionados("ES, ES, FR") == ("ES", "FR")
    with pytest.raises(ValueError, match="dos letras"):
        paises_seleccionados("España")
    assert paises_ingesta("es, pt") == ["ES", "PT"]
    with pytest.raises(ValueError, match="al menos un código"):
        paises_ingesta("  ")
    with pytest.raises(ValueError, match="dos letras"):
        paises_ingesta("ES, Portugal")
    assert anadir_codigo_pais("ES,PT", "FR") == "ES,PT,FR"
    assert anadir_codigo_pais("ES,FR", "FR") == "ES,FR"


def test_parametros_de_consulta_y_el_tope_de_la_tabla():
    parametros = parametros_consulta(
        _consulta(
            solo_lobo=True,
            comunidad="Andalucía",
            provincia="Almería",
            localidad="Níjar",
            limite="50",
        )
    )
    assert parametros["paises"] == ("ES", "PT")
    assert parametros["solo_lobo_silvestre"] is True
    assert parametros["comunidad"] == "Andalucía"
    assert parametros["provincia"] == "Almería"
    assert parametros["localidad"] == "Níjar"
    assert parametros["taxon_key"] is None
    assert parametros["limite"] == 50
    assert parametros["anio_min"] == 2020
    vacio = parametros_consulta(_consulta())
    assert vacio["provincia"] is None
    assert vacio["localidad"] is None
    zorro = parametros_consulta(_consulta(especie="Vulpes vulpes", solo_lobo=True))
    assert zorro["taxon_key"] == 5219243
    assert zorro["solo_lobo_silvestre"] is False
    with pytest.raises(ValueError, match="mayor que cero"):
        leer_limite("0")
    assert maximo_por_pais("") == 20000
    assert maximo_por_pais("300") == 300
    with pytest.raises(ValueError, match="número entero"):
        maximo_por_pais("cero")
    with pytest.raises(ValueError, match="100"):
        maximo_por_pais("100001")


def test_filtro_kpi_marca_especies_y_suelta_la_familia():
    filtro = filtro_kpi(
        _indicador(
            pais="ES",
            desde="2024",
            hasta="2024",
            comunidad="Andalucía",
            provincia="Almería",
            familia="Canidae",
            especies=("Canis lupus", "Vulpes vulpes"),
            solo_lobo=True,
        )
    )
    assert filtro.paises == ("ES",)
    assert filtro.anio_min == 2024 and filtro.anio_max == 2024
    assert filtro.comunidad == "Andalucía"
    assert filtro.provincia == "Almería"
    assert filtro.taxon_keys == (TAXON_LOBO, 5219243)
    assert filtro.familia is None
    assert filtro.solo_lobo_silvestre is False
    solo_familia = filtro_kpi(_indicador(familia="Canidae", solo_lobo=True))
    assert solo_familia.familia == "Canidae"
    assert solo_familia.taxon_keys is None
    assert solo_familia.solo_lobo_silvestre is True
    assert filtro_lobo_visible(["Canis lupus"], "Canidae", MAPA) is True
    assert filtro_lobo_visible(["Vulpes vulpes"], "Canidae", MAPA) is False
    assert texto_marcas(0) == "Ninguna marcada"
    assert texto_marcas(2) == "2 marcadas"


def test_familias_y_especies_del_catalogo():
    taxones = [(1, "Canis lupus", "Canidae"), (2, "Quercus ilex", None)]
    assert opciones_familias(taxones) == ["Todas las familias", "Canidae", "Sin familia"]
    assert nombres_de_familia(taxones, "Sin familia") == ["Quercus ilex"]
    assert nombres_de_familia(taxones, "Todas las familias") == ["Canis lupus", "Quercus ilex"]


def test_tabla_ordena_filtra_y_prepara_el_csv():
    lobo = _occ()
    perro = _occ(
        occurrence_key=11,
        scientific_name="Canis familiaris",
        year=2020,
        month=1,
        day=1,
        comunidad_gadm="Madrid",
        provincia_gadm="Madrid",
        url_primera_imagen=None,
        specific_epithet="familiaris",
        dataset=None,
        organizacion=None,
        locality="",
    )
    assert fecha_registro(_occ(year=None, month=None, day=None)) == "fecha desconocida"
    assert aviso_ficha(perro).startswith("Perro doméstico")
    assert aviso_ficha(lobo) == ""
    assert "Con fotografía" in texto_ficha(lobo)
    assert "Dataset no cargado" in texto_ficha(perro)
    assert siguiente_orden("anio", True, "anio") == ("anio", False)
    assert siguiente_orden("anio", True, "pais") == ("pais", False)
    assert siguiente_orden("anio", True, "foto") == ("foto", True)
    visibles = filas_visibles([perro, lobo], "almería", "anio", True)
    assert [fila.occurrence_key for fila in visibles] == [10]
    tabla = tabla_exportacion([lobo], "", "anio", True)
    assert list(tabla.columns)[:3] == ["occurrence_key", "scientificName", "countryCode"]
    assert tabla.loc[0, "gbif_url"] == "https://www.gbif.org/occurrence/10"
    assert tabla.loc[0, "url_imagen"] == "https://foto"
    assert especie_exportacion("Todas las especies") is None
    assert especie_exportacion("Canis lupus") == "Canis lupus"


def test_el_contador_avisa_si_el_pais_no_esta_en_la_base():
    destino = "MySQL · gbif_biodiversidad"
    assert texto_resultados(
        visibles=0, cargados=0, total=0, hay_texto=False, paises=("FR",), paises_en_bd={"ES"}, destino=destino
    ) == f"0 de 0 con estos filtros. FR no está en {destino}: descárgalo en Traer datos de GBIF."
    assert "Sube el máximo" in texto_resultados(
        visibles=200, cargados=200, total=300, hay_texto=False, paises=("ES",), paises_en_bd={"ES"}, destino=destino
    )
    assert texto_resultados(
        visibles=300, cargados=300, total=300, hay_texto=False, paises=("ES",), paises_en_bd={"ES"}, destino=destino
    ) == "300 registros con estos filtros."


def test_la_ficha_muestra_los_issues_y_los_filtros_los_pueden_excluir():
    lobo = _occ()
    lobo.issues = "ZERO_COORDINATE,COORDINATE_ROUNDED"
    texto = texto_ficha(lobo)
    assert "Coordenada en el punto cero (grave)" in texto
    assert "Coordenada redondeada (aviso)" in texto
    parametros = parametros_consulta(_consulta(excluir_graves=True, excluir_duplicados=True))
    assert parametros["excluir_graves"] is True
    assert parametros["excluir_duplicados"] is True
    filtro = filtro_kpi(_indicador(excluir_graves=True, excluir_duplicados=True))
    assert filtro.excluir_graves is True
    assert filtro.excluir_duplicados is True


def test_etiqueta_conectada_nombra_el_dialecto_sin_credenciales():
    mysql = "mysql+mysqlconnector://root:p%40ss%3Aword%2F@localhost:3306/gbif_biodiversidad?charset=utf8mb4"
    sqlite = "sqlite:///C:/Users/chuwi/Documents/biodiversidad/datos/prueba_fase1.sqlite"
    assert etiqueta_conectada(mysql, 300, 8) == "MySQL · gbif_biodiversidad · 300 ocurrencias · 8 datasets"
    assert etiqueta_conectada(sqlite, 300, 8) == "SQLite · prueba_fase1.sqlite · 300 ocurrencias · 8 datasets"
    texto = etiqueta_conectada(mysql, 1, 1)
    assert "root" not in texto
    assert "p@ss" not in texto
    assert "p%40" not in texto


def test_la_tarea_publica_el_progreso_en_la_cola_y_se_cancela():
    cola: list = []

    class _Cola:
        def en_principal(self, accion) -> None:
            cola.append(accion)

    tarea = TareaEnSegundoPlano(_Cola())
    terminada = threading.Event()
    vistos: list[str] = []

    def trabajo() -> None:
        tarea.publicar_progreso(2, 10, "ES: 2 de 10", lambda valor, maximo, texto: vistos.append(texto))
        while not tarea.cancelada():
            time.sleep(0.01)
        terminada.set()

    tarea.iniciar(trabajo)
    time.sleep(0.05)
    assert cola, "el progreso tiene que entrar en la cola, no tocar la ventana"
    cola[0]()
    assert vistos == ["ES: 2 de 10"]
    tarea.cancelacion.set()
    assert terminada.wait(1)
    assert tarea.cancelada()

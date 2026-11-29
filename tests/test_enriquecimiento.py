"""Categoría UICN y nombres comunes, con HTTP simulado. No abre la red."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
import responses
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.pool import StaticPool

from exportacion_gbif import exportar_mapa_html
from gbif_cliente import ClienteGbif, codigo_iucn, elegir_nombre_comun_es
from gui.comun import etiqueta_especie
from gui.uicn import categoria_heredada
from kpis.filtros import FiltroKpi
from kpis.taxonomia import por_categoria_uicn
from models import NombreVernaculo, Taxon
from repository import BiodiversidadRepository

_MIGRACION = Path(__file__).resolve().parents[1] / "migraciones" / "003_iucn_vernaculos.py"
_CLAVE = 5219173
_IUCN = f"https://api.gbif.org/v1/species/{_CLAVE}/iucnRedListCategory"
_NOMBRES = f"https://api.gbif.org/v1/species/{_CLAVE}/vernacularNames"


def test_codigo_vacio_o_desconocido_es_ne():
    assert codigo_iucn(None) == "NE"
    assert codigo_iucn({}) == "NE"
    assert codigo_iucn({"code": "RE"}) == "NE"
    assert codigo_iucn({"code": "NA", "category": "NOT_APPLICABLE"}) == "NE"
    assert codigo_iucn({"category": "LEAST_CONCERN"}) == "LC"
    assert codigo_iucn({"code": "CR", "category": "CRITICALLY_ENDANGERED"}) == "CR"


def test_el_preferido_gana_aunque_otro_nombre_tenga_mas_fuentes():
    nombres = [
        {"vernacularName": "lobo", "language": "spa", "source": "A"},
        {"vernacularName": "lobo", "language": "spa", "source": "B"},
        {"vernacularName": "lobo ibérico", "language": "spa", "source": "C", "preferred": True},
        {"vernacularName": "llop", "language": "cat", "source": "D", "preferred": True},
    ]
    assert elegir_nombre_comun_es(nombres) == "Lobo ibérico"


def test_sin_preferido_se_queda_el_nombre_mas_repetido():
    nombres = [
        {"vernacularName": "lobo gris", "language": "spa", "source": "Una"},
        {"vernacularName": "lobo", "language": "spa", "source": "Dos"},
        {"vernacularName": "lobo", "language": "spa", "source": "Dos"},
        {"vernacularName": "lobo", "language": "spa", "source": "Tres"},
        {"vernacularName": "wolf", "language": "eng", "source": "EN"},
    ]
    assert elegir_nombre_comun_es(nombres) == "Lobo"
    assert elegir_nombre_comun_es([{"vernacularName": "lobo", "language": "eng"}]) is None


def test_la_grafia_agrupa_tildes_y_mayusculas():
    assert (
        elegir_nombre_comun_es(
            [
                {"vernacularName": "Lince iberico", "language": "spa", "source": "Catalogue of Life"},
                {"vernacularName": "Lince ibérico", "language": "spa", "source": "UICN"},
            ]
        )
        == "Lince ibérico"
    )
    assert (
        elegir_nombre_comun_es([{"vernacularName": "Paloma Torcaz", "language": "spa", "source": "EUNIS"}])
        == "Paloma torcaz"
    )
    assert (
        elegir_nombre_comun_es([{"vernacularName": "Liebre Europea", "language": "spa", "source": "Catalogue of Life"}])
        == "Liebre europea"
    )
    conejo = elegir_nombre_comun_es(
        [
            {"vernacularName": "Conejo", "language": "spa", "source": "A"},
            {"vernacularName": "Conejo", "language": "spa", "source": "B"},
            {"vernacularName": "Conejo común", "language": "spa", "source": "C"},
        ]
    )
    assert conejo == "Conejo"


def test_recalcular_nombres_no_cambia_lo_guardado_en_vernaculos(sesion):
    repo = BiodiversidadRepository(sesion)
    repo.upsert_taxon(
        {
            "usageKey": 2435261,
            "scientificName": "Lynx pardinus",
            "canonicalName": "Lynx pardinus",
            "rank": "SPECIES",
            "status": "ACCEPTED",
        }
    )
    sesion.add(NombreVernaculo(taxon_key=2435261, nombre="Lince iberico", idioma="spa", fuente="ITIS"))
    sesion.add(NombreVernaculo(taxon_key=2435261, nombre="Lince ibérico", idioma="spa", fuente="UICN"))
    taxon = sesion.get(Taxon, 2435261)
    assert taxon is not None
    taxon.nombre_comun_es = "Lince iberico"
    sesion.flush()
    assert repo.recalcular_nombres_comunes() == 1
    assert taxon.nombre_comun_es == "Lince ibérico"
    guardados = sorted(
        sesion.scalars(select(NombreVernaculo.nombre).where(NombreVernaculo.taxon_key == 2435261))
    )
    assert guardados == ["Lince iberico", "Lince ibérico"]


def test_la_etiqueta_une_el_nombre_comun():
    assert etiqueta_especie("Canis lupus", "lobo") == "Canis lupus — lobo"
    assert etiqueta_especie("Canis lupus", None) == "Canis lupus"
    assert etiqueta_especie("Canis lupus", "  ") == "Canis lupus"


def test_un_sinonimo_hereda_la_categoria_de_su_especie():
    fichas = {5219173: ("Canis lupus", "lobo", "LC")}
    assert categoria_heredada(5219173, 5219200, fichas) == "LC"
    assert categoria_heredada(5219173, 6164210, fichas) == "LC"
    assert categoria_heredada(None, 5219200, fichas) is None


@responses.activate
def test_iucn_404_o_cuerpo_vacio_devuelve_ne():
    responses.add(responses.GET, _IUCN, status=404)
    assert ClienteGbif().iucn(_CLAVE) == "NE"
    responses.add(responses.GET, _IUCN, body="  ", status=200)
    assert ClienteGbif().iucn(_CLAVE) == "NE"


def _pagina_vernaculos(request):
    offset = int(parse_qs(urlparse(request.url).query).get("offset", ["0"])[0])
    if offset == 0:
        cuerpo = {
            "endOfRecords": False,
            "limit": 300,
            "results": [
                {"vernacularName": "lobo", "language": "spa", "source": "Fuente A", "preferred": True},
                {"vernacularName": "wolf", "language": "eng", "source": "en"},
                {"vernacularName": "llop", "language": "cat", "source": "IEC"},
            ],
        }
    else:
        cuerpo = {
            "endOfRecords": True,
            "limit": 300,
            "results": [
                {"vernacularName": "lobo", "language": "glg", "source": "RAG"},
                {"vernacularName": "otsoa", "language": "eus", "source": "Euskaltzaindia"},
                {"vernacularName": "lobo", "language": "por", "source": "Brasil"},
                {"vernacularName": "loup", "language": "fra", "source": "fr"},
                {"vernacularName": "   ", "language": "spa", "source": "vacio"},
            ],
        }
    return (200, {"Content-Type": "application/json"}, json.dumps(cuerpo))


@responses.activate
def test_vernaculos_pagina_y_se_queda_con_cinco_idiomas():
    responses.add_callback(responses.GET, _NOMBRES, callback=_pagina_vernaculos)
    guardados = ClienteGbif().vernaculos(_CLAVE)
    idiomas = {fila["language"] for fila in guardados}
    assert idiomas == {"spa", "cat", "glg", "eus", "por"}
    assert len(guardados) == 5


@responses.activate
def test_enriquecer_guarda_y_no_repite_antes_de_30_dias(repo, sesion):
    responses.add(responses.GET, _IUCN, json={"code": "LC", "category": "LEAST_CONCERN"}, status=200)
    responses.add_callback(responses.GET, _NOMBRES, callback=_pagina_vernaculos)
    cliente = ClienteGbif()
    assert repo.enriquecer_taxon(_CLAVE, cliente) is True
    sesion.flush()
    taxon = sesion.get(Taxon, _CLAVE)
    assert taxon is not None
    assert taxon.iucn_categoria == "LC"
    assert taxon.nombre_comun_es == "Lobo"
    assert taxon.enriquecido_en is not None
    idiomas = set(sesion.scalars(select(NombreVernaculo.idioma).where(NombreVernaculo.taxon_key == _CLAVE)))
    assert idiomas == {"spa", "cat", "glg", "eus", "por"}

    responses.reset()
    assert repo.enriquecer_taxon(_CLAVE, cliente) is False
    assert taxon.iucn_categoria == "LC"

    responses.add(responses.GET, _IUCN, json={"code": "CR"}, status=200)
    responses.add(responses.GET, _NOMBRES, json={"endOfRecords": True, "results": []}, status=200)
    assert repo.enriquecer_taxon(_CLAVE, cliente, forzar=True) is True
    assert taxon.iucn_categoria == "CR"
    assert taxon.nombre_comun_es is None
    assert sesion.scalars(select(NombreVernaculo).where(NombreVernaculo.taxon_key == _CLAVE)).all() == []


def test_solo_amenazadas_deja_cr_en_y_vu(repo, sesion):
    base = repo.contar_ocurrencias(paises=None, solo_lobo_silvestre=False)
    taxon = sesion.get(Taxon, _CLAVE)
    assert taxon is not None
    assert base > 0
    for categoria, esperadas in (("LC", 0), ("NT", 0), ("VU", base), ("EN", base), ("CR", base)):
        taxon.iucn_categoria = categoria
        sesion.flush()
        assert repo.contar_ocurrencias(paises=None, solo_lobo_silvestre=False, solo_amenazadas=True) == esperadas
    filas = por_categoria_uicn(sesion, FiltroKpi())
    assert any(fila.categoria == "CR" and fila.registros == base and fila.especies >= 1 for fila in filas)


def test_sin_enriquecer_la_categoria_no_se_inventa(repo, sesion):
    filas = por_categoria_uicn(sesion, FiltroKpi())
    assert any(fila.categoria == "Sin categoría" and fila.registros > 0 for fila in filas)
    assert all(fila.categoria != "NE" for fila in filas)


def test_el_popup_incluye_la_categoria_global(tmp_path):
    tabla = pd.DataFrame(
        [
            {
                "occurrence_key": 1,
                "scientificName": "Canis lupus",
                "countryCode": "ES",
                "year": 2024,
                "comunidad_gadm": "Madrid",
                "basisOfRecord": "HUMAN_OBSERVATION",
                "decimalLatitude": 40.4,
                "decimalLongitude": -3.7,
                "url_imagen": None,
                "gbif_url": "https://www.gbif.org/occurrence/1",
                "categoria_iucn": "VU",
            }
        ]
    )
    destino, puntos, _recortado = exportar_mapa_html(tabla, tmp_path / "mapa.html")
    html = destino.read_text(encoding="utf-8")
    assert puntos == 1
    assert "UICN global: VU" in html
    assert "Catálogo Español" in html
    sin_categoria = tabla.drop(columns=["categoria_iucn"])
    plano, _, _ = exportar_mapa_html(sin_categoria, tmp_path / "plano.html")
    assert "UICN global" not in plano.read_text(encoding="utf-8")


class _ClienteQueCuenta:
    def __init__(self) -> None:
        self.claves: list[int] = []

    def iucn(self, taxon_key: int) -> str:
        self.claves.append(int(taxon_key))
        return "LC"

    def vernaculos(self, taxon_key: int) -> list[dict]:
        self.claves.append(int(taxon_key))
        return [{"vernacularName": "lobo", "language": "spa", "source": "A", "preferred": True}]


def _registro_canis(**cambios: object) -> dict:
    base = {
        "kingdom": "Animalia",
        "family": "Canidae",
        "genus": "Canis",
        "species": "Canis lupus",
        "speciesKey": 5219173,
        "countryCode": "ES",
        "year": 2024,
        "decimalLatitude": 40.4,
        "decimalLongitude": -3.7,
    }
    base.update(cambios)
    return base


def test_el_enriquecimiento_solo_llama_para_canis_lupus(sesion):
    repo = BiodiversidadRepository(sesion)
    repo.upsert_taxon(
        {
            "usageKey": 5219173,
            "scientificName": "Canis lupus",
            "canonicalName": "Canis lupus",
            "rank": "SPECIES",
            "status": "ACCEPTED",
            "species": "Canis lupus",
        }
    )
    repo.upsert_ocurrencias(
        [
            _registro_canis(
                key=1,
                taxonKey=5219173,
                scientificName="Canis lupus",
                taxonRank="SPECIES",
                taxonomicStatus="ACCEPTED",
                specificEpithet="lupus",
            ),
            _registro_canis(
                key=2,
                taxonKey=5219200,
                scientificName="Canis familiaris",
                taxonRank="SPECIES",
                taxonomicStatus="SYNONYM",
                specificEpithet="familiaris",
            ),
            _registro_canis(
                key=3,
                taxonKey=6164210,
                scientificName="Canis lupus familiaris",
                taxonRank="SUBSPECIES",
                taxonomicStatus="ACCEPTED",
                specificEpithet="lupus",
                infraspecificEpithet="familiaris",
            ),
        ]
    )
    sesion.expire_all()
    assert repo.listar_claves_a_enriquecer() == [5219173]
    cliente = _ClienteQueCuenta()
    for clave in (5219173, 5219200, 6164210):
        repo.enriquecer_taxon(clave, cliente)
    assert cliente.claves == [5219173, 5219173]
    sesion.flush()
    assert repo.categorias_de_ocurrencias([2, 3]) == {2: "LC", 3: "LC"}
    sinonimo = sesion.get(Taxon, 5219200)
    subespecie = sesion.get(Taxon, 6164210)
    assert sinonimo is not None and sinonimo.iucn_categoria is None
    assert subespecie is not None and subespecie.iucn_categoria is None


def test_la_migracion_003_se_puede_ejecutar_dos_veces():
    spec = importlib.util.spec_from_file_location("migracion_iucn", _MIGRACION)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with motor.begin() as conexion:
        conexion.execute(text("CREATE TABLE taxones (taxon_key INTEGER PRIMARY KEY, scientific_name TEXT)"))
    assert modulo.aplicar(motor) == 4
    inspector = inspect(motor)
    columnas = {columna["name"] for columna in inspector.get_columns("taxones")}
    assert {"iucn_categoria", "nombre_comun_es", "enriquecido_en"} <= columnas
    assert "nombres_vernaculos" in inspector.get_table_names()
    assert modulo.aplicar(motor) == 0

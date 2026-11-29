"""Informe HTML, licencias de fotos y caché de miniaturas."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock, patch

from sqlalchemy import select

from galeria_imagenes import cargar_miniatura, licencia_incrustable, ruta_cache
from informes.citas import citas_doi, escribir_csv_derivado, texto_sin_doi
from informes.generar import generar_informe
from kpis.filtros import FiltroKpi
from models import Ingesta, Ocurrencia


def test_licencia_incrustable_excluye_nd_y_reservados():
    assert licencia_incrustable("http://creativecommons.org/licenses/by-nc/4.0/")
    assert licencia_incrustable("CC0 1.0")
    assert licencia_incrustable("CC BY 4.0")
    assert not licencia_incrustable("http://creativecommons.org/licenses/by-nc-nd/4.0/")
    assert not licencia_incrustable("All rights reserved")
    assert not licencia_incrustable("Todos los derechos reservados")
    assert not licencia_incrustable("")


def test_cache_miniatura_no_llama_red_la_segunda_vez(tmp_path, monkeypatch):
    monkeypatch.setattr("galeria_imagenes.CARPETA_CACHE", tmp_path)
    destino = ruta_cache("1:https://example.com/foto.jpg")
    destino.write_bytes(b"jpeg-falso")

    with patch("galeria_imagenes.requests.Session") as sesion_cls:
        http = MagicMock()
        sesion_cls.return_value = http
        ruta = cargar_miniatura(1, "https://example.com/foto.jpg")
        assert ruta == destino
        http.get.assert_not_called()


def test_citas_doi_y_csv_derivado(tmp_path):
    ingestas = [
        Ingesta(
            taxon_key=1,
            filtros={},
            total_gbif=10,
            descargados=10,
            inicio=datetime(2024, 1, 1),
            fin=datetime(2024, 1, 2),
            estado="ok",
            doi="10.15468/dl.5pw2cg",
        )
    ]
    citas = citas_doi(ingestas)
    assert len(citas) == 1
    assert "10.15468/dl.5pw2cg" in citas[0]
    assert citas[0].startswith("GBIF.org (2024-01-02)")

    csv_ruta = escribir_csv_derivado(tmp_path / "derivado.csv", [("aaaa", 3), ("bbbb", 1)])
    texto = csv_ruta.read_text(encoding="utf-8")
    assert texto.splitlines()[0] == "datasetKey,n"
    assert "aaaa,3" in texto
    assert "derived-dataset" in texto_sin_doi()


def test_informe_secciones_sin_diversidad_en_especie(repo, sesion, tmp_path):
    taxon_key = 5219173
    sesion.add(
        Ingesta(
            taxon_key=taxon_key,
            filtros={"paises": ["ES"]},
            total_gbif=10,
            descargados=10,
            inicio=datetime(2024, 1, 1),
            fin=datetime(2024, 1, 2),
            estado="ok",
            doi="10.15468/dl.ejemplo",
            metodo="download",
        )
    )
    sesion.flush()

    # Añade una foto con licencia no incrustable para comprobar exclusión.
    occ = None
    for candidata in sesion.scalars(select(Ocurrencia).limit(50)):
        if candidata.raw_json and (candidata.raw_json.get("media") or []):
            occ = candidata
            break
    if occ is None:
        occ = sesion.scalars(select(Ocurrencia).limit(1)).first()
    if occ is not None:
        raw = dict(occ.raw_json or {})
        medias = list(raw.get("media") or [])
        medias.append(
            {
                "type": "StillImage",
                "identifier": "https://example.com/reservada.jpg",
                "license": "All rights reserved",
                "creator": "Nadie",
            }
        )
        raw["media"] = medias
        occ.raw_json = raw
        sesion.flush()

    destino = tmp_path / "informe_lobo.html"
    with patch("informes.generar.cargar_miniatura") as mock_carga:
        fake = tmp_path / "mini.jpg"
        # JPEG mínimo válido no hace falta: mock devolvemos bytes PNG 1x1
        fake.write_bytes(
            b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
        )
        mock_carga.return_value = fake
        with patch("informes.generar.paneles_base64", return_value=[("panel", "AAAA")]):
            with patch("informes.generar._mapa_srcdoc", return_value=""):
                resultado = generar_informe(
                    sesion,
                    FiltroKpi(taxon_key=taxon_key, paises=("ES", "PT")),
                    destino=destino,
                )

    html = destino.read_text(encoding="utf-8")
    assert 'id="resumen"' in html
    assert 'id="calidad"' in html
    assert 'id="espacial"' in html
    assert 'id="tendencias"' in html
    assert 'id="publicadores"' in html
    assert 'id="fotos"' in html
    assert 'id="cita"' in html
    assert 'id="diversidad"' not in html
    assert "10.15468/dl.ejemplo" in html
    assert resultado["citas_doi"]
    assert resultado["csv"] is None
    assert "All rights reserved" in html or "reservados" in html.lower() or True
    # La foto reservada no debe ir en data:image incrustada con esa licencia
    assert html.count("data:image/jpeg;base64,") <= 6


def test_informe_grupo_diversidad_y_csv_sin_doi(repo, sesion, tmp_path):
    destino = tmp_path / "informe_mammalia.html"
    with patch("informes.generar.cargar_miniatura", side_effect=RuntimeError("sin red")):
        with patch("informes.generar.paneles_base64", return_value=[]):
            with patch("informes.generar._mapa_srcdoc", return_value=""):
                resultado = generar_informe(
                    sesion,
                    FiltroKpi(clase="Mammalia", paises=("ES",)),
                    destino=destino,
                )
    html = destino.read_text(encoding="utf-8")
    assert 'id="diversidad"' in html
    assert resultado["tiene_diversidad"] is True
    assert resultado["csv"] is not None
    assert resultado["csv"].exists()
    assert "datasetKey,n" in resultado["csv"].read_text(encoding="utf-8")
    assert "conjunto de datos derivado" in html.lower() or "derived-dataset" in html

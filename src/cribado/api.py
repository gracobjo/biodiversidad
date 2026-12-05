"""API HTTP del primer tramo del flujo de cribado."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator

from cribado.archivos import MAX_ARCHIVO, leer_archivo
from cribado.exportacion import generar_excel, generar_pdf
from cribado.servicio import ErrorCribado, cribar, parcela_catastro, parcela_geojson

app = FastAPI(title="Cribado ambiental preliminar", version="0.1.0")


class SolicitudCribado(BaseModel):
    referencia_catastral: str | None = None
    geojson: dict | None = None
    radio_m: int
    periodo_anios: int = Field(default=15, ge=1, le=100)

    @model_validator(mode="after")
    def una_entrada(self):
        if (self.referencia_catastral is None) == (self.geojson is None):
            raise ValueError("Indique una referencia catastral o una geometría GeoJSON, no ambas.")
        return self


def _ejecutar(solicitud: SolicitudCribado, parcela=None):
    catalogo = os.environ.get("CRIBADO_CATALOGO")
    if not catalogo or not Path(catalogo).is_file():
        raise HTTPException(503, "Configure CRIBADO_CATALOGO con la ruta del catálogo legal revisado.")
    try:
        if parcela is None:
            parcela = (parcela_catastro(solicitud.referencia_catastral)
                       if solicitud.referencia_catastral is not None
                       else parcela_geojson(solicitud.geojson))
        salida = cribar(parcela, solicitud.radio_m, catalogo, solicitud.periodo_anios)
        salida["referencia_catastral"] = solicitud.referencia_catastral
        return salida
    except ErrorCribado as error:
        raise HTTPException(422, str(error)) from error
    except (requests.RequestException, ET.ParseError) as error:
        raise HTTPException(502, f"Error consultando un servicio externo: {error}") from error
    except (OSError, UnicodeError) as error:
        raise HTTPException(503, f"No se puede leer el catálogo legal: {error}") from error


@app.post("/cribados")
def crear_cribado(solicitud: SolicitudCribado):
    return _ejecutar(solicitud)


@app.post("/cribados/archivo")
async def crear_cribado_archivo(
    archivo: UploadFile = File(...),
    radio_m: int = Form(...),
    periodo_anios: int = Form(default=15, ge=1, le=100),
):
    contenido = await archivo.read(MAX_ARCHIVO + 1)
    await archivo.close()
    try:
        parcela = await run_in_threadpool(leer_archivo, archivo.filename or "", contenido)
    except ErrorCribado as error:
        raise HTTPException(422, str(error)) from error
    solicitud = SolicitudCribado(geojson={"type": "Polygon"}, radio_m=radio_m, periodo_anios=periodo_anios)
    return await run_in_threadpool(_ejecutar, solicitud, parcela)


class PoblacionExportacion(BaseModel):
    poblacion: str
    estatus: str
    ambito: dict[str, list[str]] | None = None


class CoincidenciaExportacion(BaseModel):
    rango: str
    nombre: str | None = None
    estatus: list[str]
    estado: str
    motivos: list[str] = Field(default_factory=list)
    poblaciones: list[PoblacionExportacion] = Field(default_factory=list)
    ambito: str | None = None
    ambito_normalizado: dict[str, list[str]] | None = None
    via_catalogo: str | None = None
    region_aproximada: str | None = None
    nota: str | None = None
    origen: str | None = None
    taxon_id_mite: int | str | None = None
    nombre_comun_catalogo: str | None = None
    grupo_catalogo: str | None = None
    texto_original: str | None = None


class EspecieExportacion(BaseModel):
    nombre_cientifico: str
    estatus_legal: list[str]
    estatus_pendiente: list[str] = Field(default_factory=list)
    coincidencias_legales: list[CoincidenciaExportacion] = Field(default_factory=list)
    via_catalogo: str | None = None
    vias_catalogo: list[str] = Field(default_factory=list)
    ambito_aplicado: str | None = None
    ambitos_aplicados: list[str] = Field(default_factory=list)
    estatus_fuera_ambito: list[str] = Field(default_factory=list)
    taxonomia_incompleta: bool = False
    registros: int = Field(ge=0)
    distancia_minima_m: float = Field(ge=0, allow_inf_nan=False)
    ultima_observacion: str | None = None
    incertidumbre_minima_m: float = Field(ge=0, allow_inf_nan=False)


class PuntoExportacion(BaseModel):
    type: str
    coordinates: list[float] = Field(min_length=2, max_length=3)


class FeatureExportacion(BaseModel):
    type: str
    geometry: PuntoExportacion
    properties: dict


class OcurrenciasExportacion(BaseModel):
    type: str
    features: list[FeatureExportacion]


class ResultadoExportacion(BaseModel):
    referencia_catastral: str | None = None
    superficie_m2: float = Field(ge=0, allow_inf_nan=False)
    radio_m: int
    centroide: PuntoExportacion
    periodo_anios: int
    catalogo_version: str
    catalogo_metadata: dict = Field(default_factory=dict)
    registros_taxonomia_incompleta: int = Field(default=0, ge=0)
    especies: list[EspecieExportacion]
    ocurrencias: OcurrenciasExportacion


@app.post("/exportar/excel")
def exportar_excel(resultado: ResultadoExportacion):
    return Response(
        generar_excel(resultado.model_dump()),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="cribado.xlsx"'},
    )


@app.post("/exportar/pdf")
def exportar_pdf(resultado: ResultadoExportacion):
    return Response(generar_pdf(resultado.model_dump()), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="cribado.pdf"'})

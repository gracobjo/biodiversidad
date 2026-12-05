"""Exportaciones del resultado recibido, sin volver a consultar GBIF."""

from collections import Counter, defaultdict
from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _texto(valor):
    """Evita que datos de terceros se interpreten como fórmulas de Excel."""
    texto = str(valor or "")
    return "'" + texto if texto.lstrip().startswith(("=", "+", "-", "@")) else texto


def _atribucion(resultado):
    return Counter(
        str(p.get("datasetKey") or "SIN DATASETKEY")
        for f in resultado["ocurrencias"]["features"]
        for p in [f["properties"]]
    )


def _detalle_coincidencias(especie):
    detalles = []
    for coincidencia in especie.get("coincidencias_legales", []):
        estado = {
            "pendiente_revision": "pendiente de revisión",
            "aplicada": "coincidencia aplicada",
            "fuera_ambito": "fuera de ámbito",
            "excepcion": "excluida por excepción",
        }.get(coincidencia["estado"], f"estado: {coincidencia['estado']}")
        partes = [
            f"{coincidencia['rango']} {coincidencia.get('nombre') or ''}",
            ", ".join(coincidencia["estatus"]),
            estado,
        ]
        partes.extend(coincidencia.get("motivos", []))
        for campo, etiqueta in (("ambito", "Ámbito"), ("nota", "Nota"), ("origen", "Origen"),
                               ("taxon_id_mite", "ID MITECO"), ("nombre_comun_catalogo", "Nombre común"),
                               ("grupo_catalogo", "Grupo"), ("texto_original", "Texto original"),
                               ("region_aproximada", "Región aproximada")):
            if coincidencia.get(campo):
                partes.append(f"{etiqueta}: {coincidencia[campo]}")
        poblaciones = coincidencia.get("poblaciones", [])
        if poblaciones:
            partes.append("Poblaciones: " + "; ".join(
                f"{p['poblacion']} ({p['estatus']})" for p in poblaciones
            ))
        detalles.append(" | ".join(partes))
    return "\n".join(detalles)


def generar_excel(resultado):
    libro = Workbook()
    resumen = libro.active
    resumen.title = "Resumen_Especies"
    resumen.append(["Nombre científico", "Estatus legal", "Nº citas", "Distancia mínima (m)",
                    "Último año", "Incertidumbre mínima (m)", "Estatus pendiente de revisión",
                    "Coincidencias y ámbito", "Taxonomía GBIF incompleta",
                    "via_catalogo", "ambito_aplicado", "estatus_fuera_ambito"])
    for especie in resultado["especies"]:
        vias = especie.get("vias_catalogo") or ([especie["via_catalogo"]] if especie.get("via_catalogo") else [])
        ambitos = especie.get("ambitos_aplicados") or (
            [especie["ambito_aplicado"]] if especie.get("ambito_aplicado") else [])
        resumen.append([_texto(especie["nombre_cientifico"]), _texto(", ".join(especie["estatus_legal"])),
                        especie["registros"], especie["distancia_minima_m"],
                        _texto(str(especie.get("ultima_observacion") or "")[:4]),
                        especie["incertidumbre_minima_m"],
                        _texto(", ".join(especie.get("estatus_pendiente", []))),
                        _texto(_detalle_coincidencias(especie)),
                        "Sí" if especie.get("taxonomia_incompleta") else "No",
                        _texto(", ".join(vias)), _texto(", ".join(ambitos)),
                        _texto(", ".join(especie.get("estatus_fuera_ambito", [])))])
    detalle = libro.create_sheet("Registros_Detalle")
    detalle.append(["Longitud", "Latitud", "Fecha", "Licencia", "datasetKey", "URL GBIF",
                    "Código de institución", "Nombre del conjunto", "Titular de derechos",
                    "Clave de organización publicadora", "Estatus legal", "Estatus pendiente de revisión",
                    "Coincidencias y ámbito", "Taxonomía GBIF incompleta"])
    for feature in resultado["ocurrencias"]["features"]:
        props = feature["properties"]
        lon, lat = feature["geometry"]["coordinates"][:2]
        detalle.append([lon, lat, _texto(props.get("eventDate") or props.get("year")),
                        _texto(props.get("license")), _texto(props.get("datasetKey")),
                        _texto(props.get("url_gbif")), _texto(props.get("institutionCode")),
                        _texto(props.get("datasetName")), _texto(props.get("rightsHolder")),
                        _texto(props.get("publishingOrgKey")), _texto(", ".join(props.get("estatus_legal", []))),
                        _texto(", ".join(props.get("estatus_pendiente", []))),
                        _texto(_detalle_coincidencias(props)),
                        "Sí" if props.get("taxonomia_incompleta") else "No"])
    atribucion = libro.create_sheet("Atribucion_GBIF")
    atribucion.append(["datasetKey", "Número de registros"])
    for clave, total in sorted(_atribucion(resultado).items()):
        atribucion.append([_texto(clave), total])
    metadatos = resultado.get("catalogo_metadata", {})
    catalogo = libro.create_sheet("Catalogo")
    catalogo.append(["Campo", "Valor"])
    catalogo.append(["Versión", _texto(resultado["catalogo_version"])])
    for campo, etiqueta in (("fuente", "Fuente"), ("generado", "Generado"),
                            ("ultima_norma_en_excel", "Última norma LESRPE/CEEA en el Excel"),
                            ("ultima_norma_ceeei_en_excel", "Última norma CEEEI en el Excel"),
                            ("aviso", "Aviso")):
        if metadatos.get(campo):
            catalogo.append([etiqueta, _texto(metadatos[campo])])
    catalogo.append(["Registros con taxonomía incompleta",
                     resultado.get("registros_taxonomia_incompleta", 0)])
    for hoja in libro:
        hoja.freeze_panes = "A2"
        hoja.auto_filter.ref = hoja.dimensions
        for celda in hoja[1]:
            celda.font = Font(bold=True)
        for columna in hoja.columns:
            hoja.column_dimensions[columna[0].column_letter].width = 23
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def generar_pdf(resultado):
    salida = BytesIO()
    doc = SimpleDocTemplate(salida, pagesize=(210 * mm, 297 * mm),
                            leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm)
    estilos = getSampleStyleSheet()

    def parrafo(texto, estilo="BodyText"):
        return Paragraph(escape(str(texto)), estilos[estilo])

    def pie(canvas, documento):
        metadatos = resultado.get("catalogo_metadata", {})
        texto = (f"Catálogo: {resultado['catalogo_version']} | "
                 f"Generado: {metadatos.get('generado') or 'no disponible'}")
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawString(documento.leftMargin, 8 * mm, texto)
        canvas.restoreState()

    centro = resultado["centroide"]["coordinates"]
    contenido = [
        parrafo("Cribado ambiental preliminar", "Title"),
        Spacer(1, 5 * mm),
        parrafo(f"Referencia catastral: {resultado.get('referencia_catastral') or 'Archivo geográfico'}"),
        parrafo(f"Superficie: {resultado['superficie_m2']:.2f} m². Radio: {resultado['radio_m']} m."),
        parrafo(f"Centroide (longitud, latitud): {centro[0]:.6f}, {centro[1]:.6f}."),
        parrafo(f"Periodo: {resultado['periodo_anios']} años. Catálogo: {resultado['catalogo_version']}."),
        Spacer(1, 5 * mm),
        parrafo("Coincidencias legales y pendientes de revisión", "Heading2"),
    ]
    filas = [[parrafo("Especie"), parrafo("Estatus"), parrafo("Citas"), parrafo("Distancia (m)")]]
    for especie in sorted(resultado["especies"], key=lambda e: e["distancia_minima_m"]):
        pendientes = especie.get("estatus_pendiente", [])
        if especie["estatus_legal"] or pendientes:
            etiqueta = ", ".join(especie["estatus_legal"])
            if pendientes:
                etiqueta += ("; " if etiqueta else "") + "Pendiente: " + ", ".join(pendientes)
            filas.append([parrafo(especie["nombre_cientifico"]), parrafo(etiqueta),
                          parrafo(especie["registros"]), parrafo(f"{especie['distancia_minima_m']:.0f}")])
    if len(filas) == 1:
        contenido.append(parrafo("No hay coincidencias en el catálogo suministrado."))
    else:
        tabla = Table(filas, colWidths=[57 * mm, 45 * mm, 18 * mm, 34 * mm], repeatRows=1)
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
        ]))
        contenido.append(tabla)
    for especie in resultado["especies"]:
        detalle = _detalle_coincidencias(especie)
        if detalle:
            contenido.append(parrafo(f"{especie['nombre_cientifico']}: {detalle}"))
    metadatos = resultado.get("catalogo_metadata", {})
    for campo, etiqueta in (("fuente", "Fuente"), ("generado", "Generado"),
                            ("ultima_norma_en_excel", "Última norma LESRPE/CEEA en el Excel"),
                            ("ultima_norma_ceeei_en_excel", "Última norma CEEEI en el Excel"),
                            ("aviso", "Aviso del catálogo")):
        if metadatos.get(campo):
            contenido.append(parrafo(f"{etiqueta}: {metadatos[campo]}"))
    contenido.extend([
        Spacer(1, 5 * mm),
        parrafo("Aviso: cribado preliminar, requiere revisión experta y no sustituye el trabajo de campo ni una evaluación legal. "
                "Las coincidencias pendientes no son categorías legales confirmadas. "
                "Las regiones calculadas mediante cajas geográficas son aproximadas y requieren comprobación. "
                "La ausencia en el catálogo no implica ausencia de protección; no incluye Directivas europeas, "
                "CITES ni catálogos autonómicos. La ausencia de coincidencias no demuestra ausencia de especies."),
        parrafo(f"Registros con taxonomía GBIF incompleta para el catálogo: "
                f"{resultado.get('registros_taxonomia_incompleta', 0)}."),
        parrafo("Atribución GBIF", "Heading2"),
        parrafo("Datos obtenidos mediante la API de búsqueda de GBIF. No existe DOI de descarga "
                "para esta consulta; registre un conjunto derivado en https://www.gbif.org/derived-dataset. "
                "Consulte el detalle de registros y licencias en el Excel."),
    ])
    por_dataset = defaultdict(list)
    for feature in resultado["ocurrencias"]["features"]:
        registro = feature["properties"]
        por_dataset[str(registro.get("datasetKey") or "SIN DATASETKEY")].append(registro)
    for clave, registros in sorted(por_dataset.items()):
        nombres = sorted({str(r["datasetName"]) for r in registros if r.get("datasetName")})
        licencias = sorted({str(r["license"]) for r in registros if r.get("license")})
        organizaciones = sorted({str(r["publishingOrgKey"]) for r in registros if r.get("publishingOrgKey")})
        enlace = f"https://www.gbif.org/dataset/{clave}" if clave != "SIN DATASETKEY" else "Sin enlace de dataset."
        contenido.append(parrafo(
            f"{', '.join(nombres) or 'Conjunto sin nombre'}; datasetKey: {clave}; "
            f"organización publicadora: {', '.join(organizaciones) or 'no disponible'}; "
            f"licencias: {', '.join(licencias) or 'no disponibles'}; {len(registros)} registros. {enlace}"
        ))
    doc.build(contenido, onFirstPage=pie, onLaterPages=pie)
    return salida.getvalue()

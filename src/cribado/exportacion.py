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


def generar_excel(resultado):
    libro = Workbook()
    resumen = libro.active
    resumen.title = "Resumen_Especies"
    resumen.append(["Nombre científico", "Estatus legal", "Nº citas", "Distancia mínima (m)",
                    "Último año", "Incertidumbre mínima (m)"])
    for especie in resultado["especies"]:
        resumen.append([_texto(especie["nombre_cientifico"]), _texto(", ".join(especie["estatus_legal"])),
                        especie["registros"], especie["distancia_minima_m"],
                        _texto(str(especie.get("ultima_observacion") or "")[:4]),
                        especie["incertidumbre_minima_m"]])
    detalle = libro.create_sheet("Registros_Detalle")
    detalle.append(["Longitud", "Latitud", "Fecha", "Licencia", "datasetKey", "URL GBIF",
                    "Código de institución", "Nombre del conjunto", "Titular de derechos",
                    "Clave de organización publicadora"])
    for feature in resultado["ocurrencias"]["features"]:
        props = feature["properties"]
        lon, lat = feature["geometry"]["coordinates"][:2]
        detalle.append([lon, lat, _texto(props.get("eventDate") or props.get("year")),
                        _texto(props.get("license")), _texto(props.get("datasetKey")),
                        _texto(props.get("url_gbif")), _texto(props.get("institutionCode")),
                        _texto(props.get("datasetName")), _texto(props.get("rightsHolder")),
                        _texto(props.get("publishingOrgKey"))])
    atribucion = libro.create_sheet("Atribucion_GBIF")
    atribucion.append(["datasetKey", "Número de registros"])
    for clave, total in sorted(_atribucion(resultado).items()):
        atribucion.append([_texto(clave), total])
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

    centro = resultado["centroide"]["coordinates"]
    contenido = [
        parrafo("Cribado ambiental preliminar", "Title"),
        Spacer(1, 5 * mm),
        parrafo(f"Referencia catastral: {resultado.get('referencia_catastral') or 'Archivo geográfico'}"),
        parrafo(f"Superficie: {resultado['superficie_m2']:.2f} m². Radio: {resultado['radio_m']} m."),
        parrafo(f"Centroide (longitud, latitud): {centro[0]:.6f}, {centro[1]:.6f}."),
        parrafo(f"Periodo: {resultado['periodo_anios']} años. Catálogo: {resultado['catalogo_version']}."),
        Spacer(1, 5 * mm),
        parrafo("Especies protegidas e invasoras", "Heading2"),
    ]
    filas = [[parrafo("Especie"), parrafo("Estatus"), parrafo("Citas"), parrafo("Distancia (m)")]]
    for especie in sorted(resultado["especies"], key=lambda e: e["distancia_minima_m"]):
        if especie["estatus_legal"]:
            filas.append([parrafo(especie["nombre_cientifico"]), parrafo(", ".join(especie["estatus_legal"])),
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
    contenido.extend([
        Spacer(1, 5 * mm),
        parrafo("Aviso: cribado preliminar, no sustituye el trabajo de campo ni una evaluación legal. "
                "La ausencia de coincidencias no demuestra ausencia de especies o protección."),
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
    doc.build(contenido)
    return salida.getvalue()

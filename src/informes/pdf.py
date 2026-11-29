"""PDF opcional con WeasyPrint. En Windows necesita GTK; si falta, no falla."""

from __future__ import annotations

from pathlib import Path


def intentar_pdf(html_ruta: Path) -> Path | None:
    """Si WeasyPrint está disponible, escribe un PDF al lado del HTML."""
    try:
        from weasyprint import HTML
    except Exception:
        print(
            "WeasyPrint no está disponible (en Windows suele faltar GTK). "
            "Abre el HTML en el navegador e imprímelo a PDF (Ctrl+P)."
        )
        return None
    destino = html_ruta.with_suffix(".pdf")
    try:
        HTML(filename=str(html_ruta)).write_pdf(str(destino))
    except Exception as exc:  # noqa: BLE001
        print(f"No se pudo generar el PDF con WeasyPrint: {exc}")
        print("Abre el HTML en el navegador e imprímelo a PDF (Ctrl+P).")
        return None
    return destino

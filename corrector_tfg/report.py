"""Generacion del informe de cambios (.xlsx o .csv) y del resumen."""

from __future__ import annotations

import csv
import logging
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .io_utils import ruta_disponible
from .models import APLICADO, Hallazgo, Limitacion

LOG = logging.getLogger("corrector_tfg.informe")

COLUMNAS = [
    "seccion", "ambito", "ubicacion", "indice_parrafo", "tabla", "celda",
    "offset", "texto_original", "texto_corregido", "categoria", "motivo",
    "regla", "estado", "contexto",
]
COLUMNAS_FORMATO = ["seccion", "ubicacion", "clase", "atributo", "antes", "despues", "estado"]


def _fila_formato(c: Dict[str, Any], estado: str) -> List[Any]:
    u = c["ubicacion"]
    return [u.seccion or "(sin titulo)", u.como_texto(), c["clase"], c["atributo"],
            "" if c["antes"] is None else c["antes"],
            "" if c["despues"] is None else c["despues"], estado]


def resumen_texto(
    hallazgos: List[Hallazgo],
    cambios_formato: List[Dict[str, Any]],
    limitaciones: List[Limitacion],
    dry_run: bool,
) -> str:
    aplicados = [h for h in hallazgos if h.estado == APLICADO]
    revision = [h for h in hallazgos if h.estado != APLICADO]
    por_cat_apl = Counter(h.categoria for h in aplicados)
    por_cat_rev = Counter(h.categoria for h in revision)
    por_attr = Counter(c["atributo"] for c in cambios_formato)

    lineas: List[str] = []
    lineas.append("=" * 66)
    lineas.append("RESUMEN DE CORRECCION" + ("  [MODO ANALISIS - sin cambios]" if dry_run else ""))
    lineas.append(f"Generado: {datetime.now():%Y-%m-%d %H:%M:%S}")
    lineas.append("=" * 66)
    lineas.append("")
    lineas.append(f"Correcciones aplicadas .......... {len(aplicados)}")
    for cat, n in sorted(por_cat_apl.items(), key=lambda x: -x[1]):
        lineas.append(f"    - {cat:<32} {n}")
    lineas.append(f"Sugerencias (requiere revision) . {len(revision)}")
    for cat, n in sorted(por_cat_rev.items(), key=lambda x: -x[1]):
        lineas.append(f"    - {cat:<32} {n}")
    lineas.append(f"Ajustes de formato .............. {len(cambios_formato)}")
    for attr, n in sorted(por_attr.items(), key=lambda x: -x[1]):
        lineas.append(f"    - {attr:<32} {n}")
    lineas.append("")
    lineas.append("LIMITACIONES Y OBSERVACIONES")
    if limitaciones:
        for l in limitaciones:
            lineas.append(f"  * [{l.ambito}] {l.descripcion}")
    else:
        lineas.append("  * Sin limitaciones registradas.")
    lineas.append("")
    lineas.append("NOTA: la herramienta no verifica paginacion; las ubicaciones se")
    lineas.append("expresan por seccion, indice de parrafo y tabla/celda, no por pagina.")
    lineas.append("Toda salida es un borrador de apoyo: requiere validacion humana.")
    return "\n".join(lineas)


def escribir_informe(
    ruta: Path,
    hallazgos: List[Hallazgo],
    cambios_formato: List[Dict[str, Any]],
    limitaciones: List[Limitacion],
    perfiles: Dict[str, Dict[str, Any]],
    dry_run: bool,
) -> Path:
    """Escribe .xlsx si openpyxl esta disponible; si no, .csv."""
    estado_fmt = "requiere revision" if dry_run else APLICADO
    try:
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill
    except ImportError:  # pragma: no cover
        return _escribir_csv(ruta.with_suffix(".csv"), hallazgos, cambios_formato,
                             limitaciones, dry_run)

    wb = openpyxl.Workbook()
    cabecera_fill = PatternFill("solid", fgColor="1F3864")
    cabecera_font = Font(color="FFFFFF", bold=True)

    ws = wb.active
    ws.title = "Cambios"
    ws.append([c.upper() for c in COLUMNAS])
    for h in hallazgos:
        fila = h.como_fila()
        ws.append([fila[c] for c in COLUMNAS])
    _formatear_hoja(ws, cabecera_fill, cabecera_font,
                    anchos={"H": 55, "I": 55, "K": 60, "C": 32, "A": 26, "N": 50})

    ws2 = wb.create_sheet("Formato")
    ws2.append([c.upper() for c in COLUMNAS_FORMATO])
    for c in cambios_formato:
        ws2.append(_fila_formato(c, estado_fmt))
    _formatear_hoja(ws2, cabecera_fill, cabecera_font,
                    anchos={"A": 26, "B": 34, "C": 16, "D": 28, "E": 16, "F": 16})

    ws3 = wb.create_sheet("Perfiles de formato")
    ws3.append(["CLASE", "ATRIBUTO", "VALOR DE REFERENCIA"])
    for clase, perfil in sorted(perfiles.items()):
        for attr, val in perfil.items():
            ws3.append([clase, attr, val])
    _formatear_hoja(ws3, cabecera_fill, cabecera_font, anchos={"A": 18, "B": 30, "C": 24})

    ws4 = wb.create_sheet("Resumen")
    for linea in resumen_texto(hallazgos, cambios_formato, limitaciones, dry_run).split("\n"):
        ws4.append([linea])
    ws4.column_dimensions["A"].width = 90

    ruta = ruta_disponible(ruta.with_suffix(".xlsx"))
    wb.save(ruta)
    return ruta


def _formatear_hoja(ws, fill, font, anchos: Dict[str, int]) -> None:
    from openpyxl.styles import Alignment
    for celda in ws[1]:
        celda.fill = fill
        celda.font = font
        celda.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"
    for col, ancho in anchos.items():
        ws.column_dimensions[col].width = ancho
    for fila in ws.iter_rows(min_row=2):
        for celda in fila:
            celda.alignment = Alignment(wrap_text=True, vertical="top")


def _escribir_csv(ruta: Path, hallazgos, cambios_formato, limitaciones, dry_run) -> Path:
    ruta = ruta_disponible(ruta)
    with ruta.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow([c.upper() for c in COLUMNAS])
        for h in hallazgos:
            fila = h.como_fila()
            w.writerow([fila[c] for c in COLUMNAS])
        w.writerow([])
        w.writerow([c.upper() for c in COLUMNAS_FORMATO])
        estado_fmt = "requiere revision" if dry_run else APLICADO
        for c in cambios_formato:
            w.writerow(_fila_formato(c, estado_fmt))
    return ruta

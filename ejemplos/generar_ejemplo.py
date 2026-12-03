"""Genera un .docx de prueba con los defectos tipicos de un trabajo de grado.

Uso:
    python ejemplos/generar_ejemplo.py ejemplos/trabajo_ejemplo.docx
"""

from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt


def _run(p, texto, bold=False, italic=False, fuente=None, tam=None):
    r = p.add_run(texto)
    r.bold = bold
    r.italic = italic
    if fuente:
        r.font.name = fuente
    if tam:
        r.font.size = Pt(tam)
    return r


def _campo_cita(p, texto_visible: str) -> None:
    """Simula un campo de Mendeley/Zotero (fldChar begin..end)."""
    r1 = p.add_run()._element
    fld = r1.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "begin"})
    r1.append(fld)

    r2 = p.add_run()._element
    instr = r2.makeelement(qn("w:instrText"), {qn("xml:space"): "preserve"})
    instr.text = ' ADDIN CSL_CITATION {"citationItems":[]} '
    r2.append(instr)

    r3 = p.add_run()._element
    r3.append(r3.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "separate"}))

    p.add_run(texto_visible)

    r5 = p.add_run()._element
    r5.append(r5.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "end"}))


def _hipervinculo(p, texto: str, url: str) -> None:
    part = p.part
    r_id = part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    link = p._p.makeelement(qn("w:hyperlink"), {qn("r:id"): r_id})
    run = p._p.makeelement(qn("w:r"), {})
    t = p._p.makeelement(qn("w:t"), {})
    t.text = texto
    run.append(t)
    link.append(run)
    p._p.append(link)


def construir(ruta: Path) -> Path:
    doc = Document()

    doc.add_heading("Resumen", level=1)
    p = doc.add_paragraph()
    _run(p, "Este trabajo propone un framework de gobernanza para el uso de "
            "inteligencia artificial generativa (IAG) en equipos agiles. ")
    _run(p, "El estudio demuestra la viabilidad del framework en entornos reales de "
            "desarrollo de software. El estudio demuestra la viabilidad del framework")

    doc.add_heading("1. Introduccion", level=1)
    # Parrafo con formato divergente (fuente y alineacion distintas del resto)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(0)
    _run(p, "Herramientas como GitHub Copilot, ChatGPT, Claude y otros asistentes "
            "de programacion son utilizan de forma cotidiana en el SDLC.",
         fuente="Arial", tam=11)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Cm(1.25)
    _run(p, "Esta practica dificulta la trazabilidad de la IAG y generar riesgos "
            "de cumplimiento. ", fuente="Calibri", tam=12)
    _run(p, "Con base a ", fuente="Calibri", tam=12)
    _run(p, "la evidencia recogida, el analisis se realizo sobre un proceso donde "
            "participaron equipos agiles ", fuente="Calibri", tam=12)
    _campo_cita(p, "(Garcia & Lopez, 2023)")
    _run(p, ".", fuente="Calibri", tam=12)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Cm(1.25)
    # coincidencia repartida entre varios runs + negrita que debe conservarse
    _run(p, "La propuesta ", fuente="Calibri", tam=12)
    _run(p, "apor", fuente="Calibri", tam=12)
    _run(p, "te", fuente="Calibri", tam=12)
    _run(p, " una sintesis estructurada de las practicas ", fuente="Calibri", tam=12)
    _run(p, "relacionadas a", bold=True, fuente="Calibri", tam=12)
    _run(p, " la gobernanza de la IAG, y tambien recoge recomendaciones "
            "relacionadas con el SDLC.", fuente="Calibri", tam=12)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Cm(1.25)
    _run(p, "El equipo busca que la propuesta aporte valor, y el framework permite "
            "documentar las decisiones y generar evidencia auditable. Mas "
            "informacion en ", fuente="Calibri", tam=12)
    _hipervinculo(p, "la guia tambien disponible en linea", "https://example.org/guia")
    _run(p, ". Ademas, el proceso se evaluo en  dos  organizaciones , con un 45,5 % "
            "de adopcion.", fuente="Calibri", tam=12)

    doc.add_heading("2. Metodologia", level=1)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Cm(1.25)
    _run(p, "Se aplico un diseno mixto. Hoy en dia la propuesta aporte evidencia "
            "parcial, por lo que los resultados se interpretan con cautela.",
         fuente="Calibri", tam=12)

    doc.add_paragraph("Los objetivos especificos son los siguientes:")
    doc.add_paragraph("Identificar las practicas relacionadas a la IAG.",
                      style="List Number")
    doc.add_paragraph("Validar el framework en equipos agiles.", style="List Number")

    doc.add_heading("3. Resultados", level=1)
    tabla = doc.add_table(rows=2, cols=2)
    tabla.style = "Table Grid"
    tabla.cell(0, 0).text = "Dimension"
    tabla.cell(0, 1).text = "Hallazgo"
    tabla.cell(1, 0).text = "Trazabilidad"
    pc = tabla.cell(1, 1).paragraphs[0]
    _run(pc, "La herramienta tambien registra el uso de la IAG en el el repositorio.")

    doc.add_paragraph("Figura 1. Arquitectura del framework propuesto.")

    doc.add_heading("Referencias", level=1)
    doc.add_paragraph(
        "Garcia, M., & Lopez, R. (2023). Gobernanza de la IAG en equipos agiles. "
        "Revista de Ingenieria de Software, 12(3), 45-67.")

    ruta.parent.mkdir(parents=True, exist_ok=True)
    doc.save(ruta)
    return ruta


if __name__ == "__main__":
    destino = Path(sys.argv[1] if len(sys.argv) > 1 else "ejemplos/trabajo_ejemplo.docx")
    print("Generado:", construir(destino))

"""Analisis y uniformidad de formato.

Enfoque: NO se impone ninguna norma de presentacion externa. El perfil de
referencia de cada clase de parrafo se deduce del propio documento (valor
dominante) o lo entrega el usuario en la configuracion. Las diferencias
legitimas entre clases (cuerpo, titulos, citas, listas, tablas, pies de
figura, referencias) se conservan porque cada clase se normaliza por separado.
"""

from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Length, Pt
from docx.text.paragraph import Paragraph

from .config import Config, PerfilFormato
from .docx_model import ParrafoEditable

LOG = logging.getLogger("corrector_tfg.formato")

ATRIBUTOS = (
    "fuente", "tamano_pt", "alineacion", "sangria_primera_linea_cm",
    "sangria_izquierda_cm", "interlineado", "espacio_antes_pt", "espacio_despues_pt",
)

_ALINEACIONES = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
}
_ALINEACIONES_INV = {v: k for k, v in _ALINEACIONES.items()}

_RE_PIE_FIGURA = re.compile(
    r"^\s*(figura|tabla|grafico|gráfico|cuadro|ilustracion|ilustración|anexo)\s+\d+",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
@dataclass
class EstadoFormato:
    clase: str
    valores: Dict[str, Any]


def _redondear(valor: Optional[float], dec: int = 2) -> Optional[float]:
    return None if valor is None else round(float(valor), dec)


def _cadena_estilo(style) -> List[Any]:
    cadena = []
    actual = style
    vistos = set()
    while actual is not None and id(actual) not in vistos:
        vistos.add(id(actual))
        cadena.append(actual)
        actual = getattr(actual, "base_style", None)
    return cadena


def leer_formato(parrafo: ParrafoEditable, document) -> EstadoFormato:
    p = Paragraph(parrafo.elemento, document)
    pf = p.paragraph_format

    def _de_estilo(nombre_attr):
        for st in _cadena_estilo(p.style):
            pf_st = getattr(st, "paragraph_format", None)
            if pf_st is None:
                continue
            v = getattr(pf_st, nombre_attr, None)
            if v is not None:
                return v
        return None

    def _fuente_de_estilo(attr):
        for st in _cadena_estilo(p.style):
            f = getattr(st, "font", None)
            if f is None:
                continue
            v = getattr(f, attr, None)
            if v is not None:
                return v
        return None

    runs_editables = _runs_editables(parrafo)
    fuentes = Counter(r.font.name for r in runs_editables if r.font.name)
    tamanos = Counter(r.font.size.pt for r in runs_editables if r.font.size)

    fuente = fuentes.most_common(1)[0][0] if fuentes else _fuente_de_estilo("name")
    tam_estilo = _fuente_de_estilo("size")
    tamano = (tamanos.most_common(1)[0][0] if tamanos
              else (tam_estilo.pt if tam_estilo else None))

    alineacion = pf.alignment if pf.alignment is not None else _de_estilo("alignment")
    sangria_1 = pf.first_line_indent if pf.first_line_indent is not None else _de_estilo("first_line_indent")
    sangria_izq = pf.left_indent if pf.left_indent is not None else _de_estilo("left_indent")
    interlineado = pf.line_spacing if pf.line_spacing is not None else _de_estilo("line_spacing")
    antes = pf.space_before if pf.space_before is not None else _de_estilo("space_before")
    despues = pf.space_after if pf.space_after is not None else _de_estilo("space_after")

    valores = {
        "fuente": fuente,
        "tamano_pt": _redondear(tamano, 1),
        "alineacion": _ALINEACIONES_INV.get(alineacion),
        "sangria_primera_linea_cm": _redondear(sangria_1.cm) if isinstance(sangria_1, Length) else None,
        "sangria_izquierda_cm": _redondear(sangria_izq.cm) if isinstance(sangria_izq, Length) else None,
        "interlineado": _redondear(interlineado if not isinstance(interlineado, Length)
                                   else interlineado.pt / 12.0),
        "espacio_antes_pt": _redondear(antes.pt, 1) if isinstance(antes, Length) else None,
        "espacio_despues_pt": _redondear(despues.pt, 1) if isinstance(despues, Length) else None,
    }
    return EstadoFormato(clasificar(parrafo, p), valores)


def _runs_editables(parrafo: ParrafoEditable) -> List[Any]:
    from docx.text.run import Run
    vistos = []
    for seg in parrafo.segmentos:
        if seg.editable and seg.run is not None and seg.run not in vistos:
            vistos.append(seg.run)
    return [Run(r, None) for r in vistos]


# ---------------------------------------------------------------------------
def clasificar(parrafo: ParrafoEditable, p: Optional[Paragraph] = None) -> str:
    estilo = (parrafo.estilo or "Normal").strip().lower()
    ambito = parrafo.ubicacion.ambito
    if ambito in ("encabezado", "pie", "nota"):
        return ambito
    if ambito == "tabla":
        return "tabla"
    m = re.match(r"(?:heading|t[ií]tulo)\s*(\d)", estilo)
    if m:
        return f"titulo_{m.group(1)}"
    if estilo.startswith(("bibliograph", "referencia")):
        return "referencia"
    pPr = parrafo.elemento.find(qn("w:pPr"))
    if pPr is not None and pPr.find(qn("w:numPr")) is not None:
        return "lista"
    if "list" in estilo or "lista" in estilo or "viñeta" in estilo:
        return "lista"
    if "quote" in estilo or "cita" in estilo:
        return "cita"
    if "caption" in estilo or "epigrafe" in estilo or "epígrafe" in estilo:
        return "pie_figura"
    if _RE_PIE_FIGURA.match(parrafo.texto.strip()):
        return "pie_figura"
    if not parrafo.texto.strip():
        return "vacio"
    return "cuerpo"


# ---------------------------------------------------------------------------
def perfiles_de_referencia(
    estados: List[EstadoFormato], cfg: Config
) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    """Deduce el valor dominante por clase y atributo."""
    por_clase: Dict[str, List[EstadoFormato]] = defaultdict(list)
    for e in estados:
        por_clase[e.clase].append(e)

    perfiles: Dict[str, Dict[str, Any]] = {}
    notas: List[str] = []
    for clase, lista in por_clase.items():
        if clase == "vacio":
            continue
        perfil: Dict[str, Any] = {}
        for attr in ATRIBUTOS:
            valores = [e.valores.get(attr) for e in lista if e.valores.get(attr) is not None]
            if len(lista) < 3 or not valores:
                continue
            comunes = Counter(valores).most_common()
            dominante, veces = comunes[0]
            cuota = veces / len(valores)
            if cuota >= cfg.umbral_dominancia_formato and len(comunes) > 1:
                perfil[attr] = dominante
            elif len(comunes) > 1:
                notas.append(
                    f"Clase '{clase}', atributo '{attr}': sin valor dominante "
                    f"({cuota:.0%} del maximo); no se uniforma."
                )
        if perfil:
            perfiles[clase] = perfil

    # Overrides del usuario
    for clase, perfil_usuario in cfg.perfiles_formato.items():
        destino = perfiles.setdefault(clase, {})
        for attr in ATRIBUTOS:
            v = getattr(perfil_usuario, attr, None)
            if v is not None:
                destino[attr] = v
    return perfiles, notas


# ---------------------------------------------------------------------------
def aplicar_formato(
    parrafo: ParrafoEditable, estado: EstadoFormato, perfil: Dict[str, Any],
    document, dry_run: bool,
) -> List[Dict[str, Any]]:
    """Ajusta solo los atributos divergentes. Devuelve la lista de cambios."""
    cambios: List[Dict[str, Any]] = []
    p = Paragraph(parrafo.elemento, document)
    pf = p.paragraph_format

    for attr, objetivo in perfil.items():
        actual = estado.valores.get(attr)
        if actual == objetivo:
            continue
        if actual is None and attr in ("sangria_primera_linea_cm", "sangria_izquierda_cm") \
                and objetivo in (0, 0.0):
            continue
        cambios.append({
            "ubicacion": parrafo.ubicacion,
            "clase": estado.clase,
            "atributo": attr,
            "antes": actual,
            "despues": objetivo,
        })
        if dry_run:
            continue
        if attr == "alineacion":
            pf.alignment = _ALINEACIONES.get(objetivo)
        elif attr == "sangria_primera_linea_cm":
            pf.first_line_indent = Cm(objetivo)
        elif attr == "sangria_izquierda_cm":
            pf.left_indent = Cm(objetivo)
        elif attr == "interlineado":
            pf.line_spacing = objetivo
        elif attr == "espacio_antes_pt":
            pf.space_before = Pt(objetivo)
        elif attr == "espacio_despues_pt":
            pf.space_after = Pt(objetivo)
        elif attr == "fuente":
            for run in _runs_editables(parrafo):
                run.font.name = objetivo
                _fijar_fuente_completa(run, objetivo)
        elif attr == "tamano_pt":
            for run in _runs_editables(parrafo):
                run.font.size = Pt(objetivo)
    return cambios


def _fijar_fuente_completa(run, nombre: str) -> None:
    """Asegura ascii/hAnsi/eastAsia/cs para que Word no muestre otra fuente."""
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = rPr.makeelement(qn("w:rFonts"), {})
        rPr.insert(0, rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rFonts.set(qn(attr), nombre)


# ---------------------------------------------------------------------------
def normalizar_formato(parrafos: List[ParrafoEditable], document, cfg: Config):
    """Analiza y (si procede) uniforma el formato. Devuelve (cambios, notas)."""
    estados = [leer_formato(p, document) for p in parrafos]
    perfiles, notas = perfiles_de_referencia(estados, cfg)

    cambios: List[Dict[str, Any]] = []
    for parrafo, estado in zip(parrafos, estados):
        perfil = perfiles.get(estado.clase)
        if not perfil or estado.clase == "vacio":
            continue
        if not parrafo.texto.strip():
            continue
        cambios.extend(
            aplicar_formato(parrafo, estado, perfil, document, cfg.dry_run)
        )
    return cambios, perfiles, notas

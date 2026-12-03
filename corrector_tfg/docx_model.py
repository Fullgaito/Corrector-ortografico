"""Lectura del .docx y edicion segura a nivel de runs.

Principio central: NUNCA se asigna ``paragraph.text = ...`` (eso destruye
negritas, cursivas, hipervinculos, campos y notas). En su lugar se construye un
mapa de caracteres -> elementos ``<w:t>`` y se modifican solo los fragmentos
afectados, respetando coincidencias repartidas entre varios runs.

Elementos marcados como NO editables (su texto se ve, pero no se toca):
    * hipervinculos (``w:hyperlink``)
    * campos simples y complejos (``w:fldSimple``, ``w:instrText``,
      rangos ``w:fldChar`` begin..end) -> citas de Mendeley / Zotero,
      referencias cruzadas, numeracion de figuras, TOC
    * controles de contenido (``w:sdt``)
    * saltos y tabulaciones
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

from docx import Document as _Document
from docx.document import Document as DocumentType
from docx.oxml.ns import qn

LOG = logging.getLogger("corrector_tfg.docx")

_TAG_NO_EDITABLE = {
    qn("w:hyperlink"),
    qn("w:fldSimple"),
    qn("w:sdt"),
    qn("w:smartTag"),
}


# ---------------------------------------------------------------------------
# Ubicacion
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Ubicacion:
    ambito: str                      # cuerpo | tabla | encabezado | pie | nota
    indice_parrafo: int              # indice global dentro del ambito
    seccion: str = ""                # titulo de la seccion vigente
    tabla: Optional[int] = None
    fila: Optional[int] = None
    columna: Optional[int] = None
    detalle: str = ""                # p. ej. "seccion 2", "nota al pie 3"

    def como_texto(self) -> str:
        partes = [self.ambito]
        if self.tabla is not None:
            partes.append(f"tabla {self.tabla + 1}")
            if self.fila is not None:
                partes.append(f"fila {self.fila + 1}")
            if self.columna is not None:
                partes.append(f"col {self.columna + 1}")
        partes.append(f"parrafo {self.indice_parrafo}")
        if self.detalle:
            partes.append(self.detalle)
        return " / ".join(partes)


# ---------------------------------------------------------------------------
# Segmentos
# ---------------------------------------------------------------------------
@dataclass
class Segmento:
    inicio: int
    fin: int
    texto: str
    editable: bool
    elemento: object = None          # <w:t> cuando editable
    run: object = None               # <w:r> contenedor (para formato)


class ParrafoEditable:
    """Envuelve un ``<w:p>`` y permite reemplazos seguros por offsets."""

    def __init__(self, p_element, ubicacion: Ubicacion, estilo: str = ""):
        self._p = p_element
        self.ubicacion = ubicacion
        self.estilo = estilo
        self._segmentos: List[Segmento] = []
        self._texto: str = ""
        self._reconstruir()

    # -- construccion -------------------------------------------------
    def _reconstruir(self) -> None:
        segmentos: List[Segmento] = []
        pos = 0
        en_campo = False

        def add(texto: str, editable: bool, elemento=None, run=None) -> None:
            nonlocal pos
            if texto == "":
                return
            segmentos.append(Segmento(pos, pos + len(texto), texto, editable, elemento, run))
            pos += len(texto)

        for hijo in self._p:
            tag = hijo.tag
            if tag == qn("w:r"):
                # Deteccion de campos complejos
                es_campo_run = False
                for fld in hijo.findall(qn("w:fldChar")):
                    tipo = fld.get(qn("w:fldCharType"))
                    if tipo == "begin":
                        en_campo = True
                    elif tipo == "end":
                        en_campo = False
                    es_campo_run = True
                if hijo.find(qn("w:instrText")) is not None:
                    es_campo_run = True
                editable = not (en_campo or es_campo_run)
                for sub in hijo:
                    st = sub.tag
                    if st == qn("w:t"):
                        add(sub.text or "", editable, sub, hijo)
                    elif st == qn("w:tab"):
                        add("\t", False, sub, hijo)
                    elif st in (qn("w:br"), qn("w:cr")):
                        add("\n", False, sub, hijo)
                    elif st == qn("w:noBreakHyphen"):
                        add("-", False, sub, hijo)
                    elif st == qn("w:softHyphen"):
                        add("­", False, sub, hijo)
            elif tag in _TAG_NO_EDITABLE:
                texto = "".join(t.text or "" for t in hijo.iter(qn("w:t")))
                add(texto, False, hijo)
            else:
                # bookmarks, propiedades, comentarios... sin texto visible
                texto = "".join(t.text or "" for t in hijo.iter(qn("w:t")))
                if texto:
                    add(texto, False, hijo)

        self._segmentos = segmentos
        self._texto = "".join(s.texto for s in segmentos)

    # -- lectura ------------------------------------------------------
    @property
    def texto(self) -> str:
        return self._texto

    @property
    def elemento(self):
        return self._p

    @property
    def segmentos(self) -> List[Segmento]:
        return list(self._segmentos)

    def rangos_no_editables(self) -> List[Tuple[int, int]]:
        return [(s.inicio, s.fin) for s in self._segmentos if not s.editable]

    def es_editable(self, inicio: int, fin: int) -> bool:
        """True si [inicio, fin) cae integramente en segmentos editables."""
        if inicio >= fin or inicio < 0 or fin > len(self._texto):
            return False
        for s in self._segmentos:
            if s.fin <= inicio or s.inicio >= fin:
                continue
            if not s.editable:
                return False
        return True

    # -- escritura ----------------------------------------------------
    def reemplazar(self, inicio: int, fin: int, nuevo: str) -> bool:
        """Sustituye ``texto[inicio:fin]`` por ``nuevo`` respetando los runs.

        Devuelve False (sin tocar nada) si el rango invade zonas protegidas.
        Si la coincidencia abarca varios ``<w:t>``, el texto nuevo se escribe
        completo en el primero y se vacia la porcion de los siguientes, con lo
        que se conserva el formato del inicio de la coincidencia.
        """
        if not self.es_editable(inicio, fin):
            return False

        afectados = [s for s in self._segmentos if s.fin > inicio and s.inicio < fin]
        if not afectados:
            return False

        # Se procesa de derecha a izquierda para no invalidar offsets locales.
        for idx, seg in enumerate(reversed(afectados)):
            ini_local = max(inicio, seg.inicio) - seg.inicio
            fin_local = min(fin, seg.fin) - seg.inicio
            es_primero = idx == len(afectados) - 1
            sustituto = nuevo if es_primero else ""
            texto_actual = seg.elemento.text or ""
            texto_nuevo = texto_actual[:ini_local] + sustituto + texto_actual[fin_local:]
            _set_text(seg.elemento, texto_nuevo)

        self._reconstruir()
        return True

    def aplicar_reemplazos(self, cambios: List[Tuple[int, int, str]]) -> List[bool]:
        """Aplica varios reemplazos (orden descendente, sin solaparse)."""
        resultados: List[bool] = []
        for inicio, fin, nuevo in sorted(cambios, key=lambda c: c[0], reverse=True):
            resultados.append(self.reemplazar(inicio, fin, nuevo))
        return list(reversed(resultados))

    # -- formato ------------------------------------------------------
    def runs(self) -> List[object]:
        vistos = []
        for s in self._segmentos:
            if s.run is not None and s.run not in vistos:
                vistos.append(s.run)
        return vistos


def _set_text(elemento_t, texto: str) -> None:
    elemento_t.text = texto
    if texto != texto.strip():
        elemento_t.set(qn("xml:space"), "preserve")


# ---------------------------------------------------------------------------
# Recorrido del documento
# ---------------------------------------------------------------------------
_RE_NUM_SECCION = re.compile(r"^\s*(\d+(?:\.\d+)*)[.)]?\s+(.+)$")


def _nombre_estilo(p_element, document: DocumentType) -> str:
    pPr = p_element.find(qn("w:pPr"))
    if pPr is None:
        return "Normal"
    pStyle = pPr.find(qn("w:pStyle"))
    if pStyle is None:
        return "Normal"
    style_id = pStyle.get(qn("w:val"))
    try:
        return document.styles.element.xpath(
            f'.//w:style[@w:styleId="{style_id}"]/w:name/@w:val'
        )[0]
    except Exception:  # pragma: no cover - estilos exoticos
        return style_id or "Normal"


def _es_titulo(estilo: str) -> bool:
    e = (estilo or "").strip().lower()
    return e.startswith("heading") or e.startswith("titulo") or e.startswith("título")


def _texto_plano(p_element) -> str:
    return "".join(t.text or "" for t in p_element.iter(qn("w:t")))


def recorrer_documento(document: DocumentType) -> List[ParrafoEditable]:
    """Devuelve todos los parrafos editables del documento, en orden."""
    parrafos: List[ParrafoEditable] = []
    seccion_actual = ""
    indice = 0
    body = document.element.body

    def procesar_bloque(elem, tabla_idx: Optional[int] = None,
                        fila: Optional[int] = None, col: Optional[int] = None,
                        contador_tablas: Optional[List[int]] = None) -> None:
        nonlocal seccion_actual, indice
        if elem.tag == qn("w:p"):
            estilo = _nombre_estilo(elem, document)
            texto = _texto_plano(elem)
            if tabla_idx is None and _es_titulo(estilo) and texto.strip():
                seccion_actual = texto.strip()
            ub = Ubicacion(
                ambito="tabla" if tabla_idx is not None else "cuerpo",
                indice_parrafo=indice,
                seccion=seccion_actual,
                tabla=tabla_idx,
                fila=fila,
                columna=col,
            )
            parrafos.append(ParrafoEditable(elem, ub, estilo))
            indice += 1
        elif elem.tag == qn("w:tbl"):
            assert contador_tablas is not None
            t_idx = contador_tablas[0]
            contador_tablas[0] += 1
            for f, tr in enumerate(elem.findall(qn("w:tr"))):
                for c, tc in enumerate(tr.findall(qn("w:tc"))):
                    for sub in tc:
                        if sub.tag in (qn("w:p"), qn("w:tbl")):
                            procesar_bloque(sub, t_idx, f, c, contador_tablas)

    contador = [0]
    for elem in body:
        if elem.tag in (qn("w:p"), qn("w:tbl")):
            procesar_bloque(elem, contador_tablas=contador)

    # Encabezados y pies
    for s_idx, section in enumerate(document.sections):
        for ambito, parte in (("encabezado", section.header), ("pie", section.footer)):
            try:
                elementos = list(parte._element.iter(qn("w:p")))
            except Exception:  # pragma: no cover
                continue
            for i, p in enumerate(elementos):
                ub = Ubicacion(
                    ambito=ambito,
                    indice_parrafo=i,
                    seccion=f"{ambito} seccion {s_idx + 1}",
                    detalle=f"seccion {s_idx + 1}",
                )
                parrafos.append(ParrafoEditable(p, ub, _nombre_estilo(p, document)))

    # Notas al pie y notas al final (python-docx no las expone: via XML part)
    for nombre, ambito in (("footnotes.xml", "nota"), ("endnotes.xml", "nota")):
        parte = _buscar_parte(document, nombre)
        if parte is None:
            continue
        try:
            raiz = parte.element if hasattr(parte, "element") else parte._element
        except Exception:  # pragma: no cover
            continue
        for i, p in enumerate(raiz.iter(qn("w:p"))):
            if not _texto_plano(p).strip():
                continue
            ub = Ubicacion(
                ambito=ambito,
                indice_parrafo=i,
                seccion=nombre.replace(".xml", ""),
                detalle=nombre.replace(".xml", ""),
            )
            parrafos.append(ParrafoEditable(p, ub, _nombre_estilo(p, document)))

    return parrafos


def _buscar_parte(document: DocumentType, nombre: str):
    try:
        for parte in document.part.package.iter_parts():
            if str(parte.partname).endswith(nombre):
                return parte
    except Exception:  # pragma: no cover
        return None
    return None


def abrir_documento(ruta: str) -> DocumentType:
    return _Document(ruta)


def guardar_documento(document: DocumentType, ruta: str) -> None:
    document.save(ruta)

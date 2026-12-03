"""Deteccion de repeticiones de fragmentos y revision del resumen.

Reglas de seguridad:
  * Solo se ELIMINA una formulacion cuando es duplicada **y** truncada
    respecto de otra que si esta completa en el documento.
  * Si ambas versiones estan incompletas, no se inventa nada: se registra una
    observacion para revision manual.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from typing import Iterable, List, Optional, Tuple

from .docx_model import ParrafoEditable
from .style import segmentar_oraciones

_RE_TOKEN = re.compile(r"[\wÀ-ÿ]+", re.UNICODE)


def _tokens(texto: str) -> List[str]:
    base = unicodedata.normalize("NFD", texto.lower())
    base = "".join(c for c in base if unicodedata.category(c) != "Mn")
    return _RE_TOKEN.findall(base)


def _similitud(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return difflib.SequenceMatcher(None, ta, tb).ratio()


def _esta_completa(fragmento: str) -> bool:
    """Heuristica: termina en signo de cierre y tiene verbo aparente."""
    f = fragmento.strip()
    if not f.endswith((".", "!", "?", "»", '"')):
        return False
    if len(_tokens(f)) < 5:
        return False
    return True


def _es_truncamiento(corta: str, larga: str) -> bool:
    """True si ``corta`` es el principio (truncado) de ``larga``."""
    tc, tl = _tokens(corta), _tokens(larga)
    if len(tc) >= len(tl) or len(tc) < 3:
        return False
    return tl[: len(tc)] == tc or difflib.SequenceMatcher(None, tc, tl[: len(tc)]).ratio() > 0.9


# ---------------------------------------------------------------------------
# Repeticion de fragmentos dentro de un mismo parrafo
# ---------------------------------------------------------------------------
def detectar_repeticiones(parrafo: ParrafoEditable, umbral: float = 0.85):
    """Genera (inicio, fin, nuevo, aplicable, motivo) por fragmento repetido."""
    texto = parrafo.texto
    oraciones = segmentar_oraciones(texto)
    if len(oraciones) < 2:
        return
    usados: List[int] = []
    for i in range(len(oraciones)):
        for j in range(i + 1, len(oraciones)):
            if j in usados:
                continue
            a = texto[oraciones[i][0]:oraciones[i][1]].strip()
            b = texto[oraciones[j][0]:oraciones[j][1]].strip()
            if len(_tokens(a)) < 4 or len(_tokens(b)) < 4:
                continue
            sim = _similitud(a, b)
            truncada = _es_truncamiento(b, a) or _es_truncamiento(a, b)
            if sim < umbral and not truncada:
                continue
            completa_a, completa_b = _esta_completa(a), _esta_completa(b)
            if completa_a and not completa_b and _es_truncamiento(b, a):
                ini, fin = oraciones[j]
                usados.append(j)
                yield (ini, fin, "", True,
                       "Frase duplicada e incompleta: se elimina la version truncada "
                       "y se conserva la formulacion completa del propio documento")
            elif completa_b and not completa_a and _es_truncamiento(a, b):
                ini, fin = oraciones[i]
                usados.append(i)
                yield (ini, fin, "", True,
                       "Frase duplicada e incompleta: se elimina la version truncada "
                       "y se conserva la formulacion completa del propio documento")
            elif completa_a and completa_b and sim > 0.95:
                ini, fin = oraciones[j]
                usados.append(j)
                yield (ini, fin, "", False,
                       f"Oracion practicamente identica a otra del mismo parrafo "
                       f"(similitud {sim:.0%}): confirmar cual conservar")
            else:
                yield (oraciones[j][0], oraciones[j][1], "", False,
                       f"Formulacion duplicada e incompleta (similitud {sim:.0%}); "
                       f"falta informacion para reconstruirla con certeza: revision manual")


# ---------------------------------------------------------------------------
# Resumen / abstract
# ---------------------------------------------------------------------------
_RE_RESUMEN = re.compile(r"^\s*(resumen|abstract|sintesis|síntesis)\b", re.IGNORECASE)


def parrafos_del_resumen(parrafos: Iterable[ParrafoEditable]) -> List[ParrafoEditable]:
    salida = []
    for p in parrafos:
        seccion = re.sub(r"^\d+(\.\d+)*[.)]?\s*", "", (p.ubicacion.seccion or "")).strip()
        if _RE_RESUMEN.match(seccion) and not _RE_RESUMEN.match(p.texto.strip()):
            salida.append(p)
    return salida


def revisar_resumen(parrafos: List[ParrafoEditable], umbral: float = 0.82):
    """Genera (parrafo, inicio, fin, nuevo, aplicable, motivo)."""
    bloque = parrafos_del_resumen(parrafos)
    if not bloque:
        return

    # 1) repeticiones internas de cada parrafo del resumen
    for p in bloque:
        for ini, fin, nuevo, aplicable, motivo in detectar_repeticiones(p, umbral):
            yield p, ini, fin, nuevo, aplicable, motivo

    # 2) repeticiones entre parrafos del resumen
    oraciones: List[Tuple[ParrafoEditable, int, int, str]] = []
    for p in bloque:
        for ini, fin in segmentar_oraciones(p.texto):
            oraciones.append((p, ini, fin, p.texto[ini:fin].strip()))

    marcados = set()
    for i in range(len(oraciones)):
        for j in range(i + 1, len(oraciones)):
            if oraciones[i][0] is oraciones[j][0] or j in marcados:
                continue
            a, b = oraciones[i][3], oraciones[j][3]
            if len(_tokens(a)) < 4 or len(_tokens(b)) < 4:
                continue
            sim = _similitud(a, b)
            truncada = _es_truncamiento(b, a) or _es_truncamiento(a, b)
            if sim < umbral and not truncada:
                continue
            marcados.add(j)
            p_j, ini_j, fin_j, _ = oraciones[j]
            if _esta_completa(a) and not _esta_completa(b) and _es_truncamiento(b, a):
                yield (p_j, ini_j, fin_j, "", True,
                       "Resumen: frase duplicada e incompleta; se conserva la version "
                       "completa ya presente en el documento")
            else:
                yield (p_j, ini_j, fin_j, "", False,
                       f"Resumen: formulacion repetida (similitud {sim:.0%}). No se "
                       f"modifica porque reconstruirla exigiria informacion ausente")

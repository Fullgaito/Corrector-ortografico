"""Proteccion de contenido que no debe reescribirse.

Dos niveles:
  1. Parrafo completo  -> ``clasificar_parrafo`` (bibliografia, secciones
     sensibles, pies de figura, etc.).
  2. Fragmento interno -> ``rangos_protegidos`` (citas textuales, citas
     bibliograficas en texto, cifras, URL/DOI, terminologia protegida).
"""

from __future__ import annotations

import re
import unicodedata
from typing import List, Sequence, Tuple

from .config import Config, ESTILOS_BIBLIOGRAFIA
from .docx_model import ParrafoEditable

Rango = Tuple[int, int]

# Citas textuales: comillas latinas, inglesas y rectas.
_RE_CITAS = [
    re.compile(r"«[^»]{0,2000}»"),
    re.compile(r"“[^”]{0,2000}”"),
    re.compile(r'"[^"]{3,2000}"'),
]
# Citas bibliograficas en texto: (Autor, 2021), (Autor et al., 2021, p. 45)
_RE_CITA_PARENTESIS = re.compile(
    r"\([^()]{0,160}?\b(19|20)\d{2}[a-z]?\b[^()]{0,80}?\)"
)
_RE_CITA_NARRATIVA = re.compile(r"\b[A-ZÁÉÍÓÚÑ][\wÀ-ɏ.'-]+\s+(?:et\s+al\.\s*)?\((19|20)\d{2}[a-z]?\)")
# Cifras, porcentajes, rangos, versiones
_RE_NUMEROS = re.compile(r"\d+(?:[.,]\d+)*\s*%?")
_RE_URL = re.compile(r"(?:https?://|www\.|doi:\s*10\.)\S+", re.IGNORECASE)
_RE_ETIQUETA_FIG = re.compile(
    r"^\s*(figura|tabla|grafico|gráfico|ilustracion|ilustración|anexo|cuadro|ecuacion|ecuación)\s+\d+",
    re.IGNORECASE,
)


def _normalizar(texto: str) -> str:
    sin_tilde = "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sin_tilde).strip()


# ---------------------------------------------------------------------------
# Nivel parrafo
# ---------------------------------------------------------------------------
def clasificar_parrafo(parrafo: ParrafoEditable, cfg: Config) -> str:
    """Devuelve 'excluido' | 'solo_ortografia' | 'completo'."""
    estilo = (parrafo.estilo or "").lower()
    if any(estilo.startswith(p) for p in ESTILOS_BIBLIOGRAFIA):
        return "excluido"

    seccion = _normalizar(parrafo.ubicacion.seccion)
    seccion_sin_num = re.sub(r"^\d+(\.\d+)*[.)]?\s*", "", seccion)
    for excl in cfg.secciones_excluidas:
        if seccion_sin_num.startswith(_normalizar(excl)):
            return "excluido"

    texto = parrafo.texto.strip()
    # Entrada de bibliografia suelta: empieza por "Apellido, N. (2020)."
    if re.match(r"^[A-ZÁÉÍÓÚÑ][\wÀ-ɏ'-]+,\s+[A-ZÁÉÍÓÚÑ]\.", texto) and re.search(
        r"\((19|20)\d{2}[a-z]?\)", texto
    ):
        return "excluido"

    for solo in cfg.secciones_solo_ortografia:
        if seccion_sin_num.startswith(_normalizar(solo)):
            return "solo_ortografia"

    if _RE_ETIQUETA_FIG.match(texto):
        return "solo_ortografia"

    return "completo"


# ---------------------------------------------------------------------------
# Nivel fragmento
# ---------------------------------------------------------------------------
def rangos_protegidos(texto: str, cfg: Config, incluir_terminos: bool = True) -> List[Rango]:
    """Rangos que no deben modificarse.

    ``incluir_terminos=False`` deja fuera la terminologia protegida: se usa al
    ELIMINAR un fragmento duplicado completo, donde la presencia del termino no
    implica que se este alterando.
    """
    rangos: List[Rango] = []

    for patron in _RE_CITAS:
        for m in patron.finditer(texto):
            # Solo se protege como cita textual si tiene longitud de cita
            if len(m.group(0).split()) >= 3:
                rangos.append((m.start(), m.end()))

    for patron in (_RE_CITA_PARENTESIS, _RE_CITA_NARRATIVA, _RE_NUMEROS, _RE_URL):
        for m in patron.finditer(texto):
            rangos.append((m.start(), m.end()))

    for termino in (cfg.terminos_protegidos + cfg.nombres_propios) if incluir_terminos else []:
        if not termino.strip():
            continue
        for m in re.finditer(re.escape(termino), texto, flags=re.IGNORECASE):
            rangos.append((m.start(), m.end()))

    return fusionar(rangos)


def fusionar(rangos: Sequence[Rango]) -> List[Rango]:
    if not rangos:
        return []
    ordenados = sorted(rangos)
    salida = [list(ordenados[0])]
    for ini, fin in ordenados[1:]:
        if ini <= salida[-1][1]:
            salida[-1][1] = max(salida[-1][1], fin)
        else:
            salida.append([ini, fin])
    return [(a, b) for a, b in salida]


def solapa(rango: Rango, protegidos: Sequence[Rango]) -> bool:
    ini, fin = rango
    for p_ini, p_fin in protegidos:
        if ini < p_fin and p_ini < fin:
            return True
    return False


# ---------------------------------------------------------------------------
# Validacion de un cambio propuesto
# ---------------------------------------------------------------------------
_RE_DIGITOS = re.compile(r"\d")


def cambio_seguro(original: str, nuevo: str) -> Tuple[bool, str]:
    """Comprueba invariantes minimas de cualquier correccion automatica."""
    if _RE_DIGITOS.findall(original) != _RE_DIGITOS.findall(nuevo):
        return False, "modificaria cifras"
    if len(nuevo) > max(len(original) * 3 + 40, 120):
        return False, "reescritura demasiado extensa"
    return True, ""

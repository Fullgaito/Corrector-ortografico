"""Redaccion y estilo academico.

Incluye:
  * uso de "donde" como conector relativo con antecedente no locativo
  * deteccion y division conservadora de oraciones excesivamente largas
"""

from __future__ import annotations

import re
from typing import Iterator, List, Tuple

from .rules import Regla, conservar_caja

# ---------------------------------------------------------------------------
# 1. "donde" con antecedente no locativo
# ---------------------------------------------------------------------------
# Antecedentes de alta confianza: sustantivos abstractos que exigen
# "en el/la/los/las que". Los lugares reales (ciudad, pais, region...) NO
# estan aqui a proposito: con ellos "donde" es correcto.
_ANTECEDENTES = {
    # masculino singular
    "proceso": "en el que", "modelo": "en el que", "framework": "en el que",
    "estudio": "en el que", "contexto": "en el que", "caso": "en el que",
    "enfoque": "en el que", "documento": "en el que", "apartado": "en el que",
    "capitulo": "en el que", "capítulo": "en el que", "escenario": "en el que",
    "trabajo": "en el que", "proyecto": "en el que", "sistema": "en el que",
    "ambito": "en el que", "ámbito": "en el que", "periodo": "en el que",
    "momento": "en el que", "punto": "en el que", "ciclo": "en el que",
    "flujo": "en el que", "analisis": "en el que", "análisis": "en el que",
    # femenino singular
    "etapa": "en la que", "fase": "en la que", "situacion": "en la que",
    "situación": "en la que", "investigacion": "en la que",
    "investigación": "en la que", "seccion": "en la que",
    "sección": "en la que", "tabla": "en la que", "figura": "en la que",
    "propuesta": "en la que", "metodologia": "en la que",
    "metodología": "en la que", "practica": "en la que",
    "práctica": "en la que", "forma": "en la que", "manera": "en la que",
    "medida": "en la que", "actividad": "en la que", "etapa_": "en la que",
    "revision": "en la que", "revisión": "en la que",
    # plural
    "procesos": "en los que", "modelos": "en los que", "casos": "en los que",
    "escenarios": "en los que", "equipos": "en los que",
    "proyectos": "en los que", "sistemas": "en los que",
    "etapas": "en las que", "fases": "en las que",
    "situaciones": "en las que", "secciones": "en las que",
    "practicas": "en las que", "prácticas": "en las que",
    "organizaciones": "en las que", "actividades": "en las que",
}

_RE_DONDE = re.compile(
    r"\b([a-zà-ÿ]{3,})(\s*,?\s+)(donde)\b",
    re.IGNORECASE,
)


def _guard_donde(m: re.Match, texto: str) -> bool:
    if m.group(1).lower() not in _ANTECEDENTES:
        return False
    # "en donde", "de donde", "por donde", "hacia donde", "hasta donde"
    previo = texto[max(0, m.start(3) - 12):m.start(3)].lower()
    if re.search(r"\b(en|de|por|hacia|hasta|desde|a)\s*$", previo):
        return False
    return True


def _repl_donde(m: re.Match) -> str:
    return conservar_caja(m.group(3), _ANTECEDENTES[m.group(1).lower()])


REGLA_DONDE = Regla(
    "EST-001", "conector 'donde'",
    _RE_DONDE,
    _repl_donde,
    "Antecedente no locativo: 'donde' se sustituye por la forma relativa adecuada",
    nivel="estilo",
    confianza="alta",
    guard=_guard_donde,
    grupo=3,
)

# "donde" con antecedente desconocido -> sugerencia para revision manual
_RE_DONDE_GENERICO = re.compile(r"\b([a-zà-ÿ]{3,})(\s*,?\s+)(donde)\b", re.IGNORECASE)


def _guard_donde_sugerencia(m: re.Match, texto: str) -> bool:
    palabra = m.group(1).lower()
    if palabra in _ANTECEDENTES:
        return False
    if palabra in {"lugar", "lugares", "pais", "país", "paises", "países",
                   "ciudad", "ciudades", "region", "región", "regiones",
                   "zona", "zonas", "sitio", "sitios", "espacio", "espacios",
                   "entorno", "entornos", "y", "o", "en", "de"}:
        return False
    previo = texto[max(0, m.start(3) - 12):m.start(3)].lower()
    if re.search(r"\b(en|de|por|hacia|hasta|desde|a)\s*$", previo):
        return False
    return True


REGLA_DONDE_SUGERENCIA = Regla(
    "EST-002", "conector 'donde'",
    _RE_DONDE_GENERICO,
    lambda m: None,
    "Uso de 'donde' con antecedente no verificado: revisar si procede 'en el/la que' o reformular",
    nivel="estilo",
    confianza="media",
    guard=_guard_donde_sugerencia,
    grupo=3,
    solo_deteccion=True,
)


# ---------------------------------------------------------------------------
# 2. Oraciones excesivamente largas
# ---------------------------------------------------------------------------
_ABREVIATURAS = {"p", "pp", "fig", "tab", "etc", "vs", "cf", "ed", "eds",
                 "dr", "dra", "sr", "sra", "ej", "núm", "num", "vol", "art"}

_RE_FIN_ORACION = re.compile(r"[.;!?](?=\s+[\"'«¿¡(]?[A-ZÁÉÍÓÚÑ0-9])|[.!?]$")


def segmentar_oraciones(texto: str) -> List[Tuple[int, int]]:
    """Devuelve los rangos (inicio, fin) de cada oracion del parrafo."""
    oraciones: List[Tuple[int, int]] = []
    inicio = 0
    for m in _RE_FIN_ORACION.finditer(texto):
        fin = m.end()
        palabra_previa = re.search(r"([A-Za-zÀ-ÿ]+)\.?$", texto[inicio:m.start() + 1])
        if palabra_previa and palabra_previa.group(1).lower() in _ABREVIATURAS:
            continue
        if fin - inicio > 1:
            oraciones.append((inicio, fin))
        inicio = fin
    if inicio < len(texto) and texto[inicio:].strip():
        oraciones.append((inicio, len(texto)))
    return oraciones


# Conectores con los que la division en dos oraciones no altera la relacion
# logica (son adverbios de enlace, no subordinantes).
_CONECTORES_DIVISIBLES = [
    "sin embargo", "no obstante", "por lo tanto", "por tanto",
    "en consecuencia", "ademas", "además", "asimismo", "por consiguiente",
    "de este modo", "de esta manera", "en contraste", "por el contrario",
]
_RE_CONECTOR = re.compile(
    r",\s+(" + "|".join(_CONECTORES_DIVISIBLES) + r"),\s+",
    re.IGNORECASE,
)


def dividir_oraciones_largas(texto: str, max_palabras: int):
    """Genera (inicio, fin, nuevo, aplicable, motivo) para oraciones largas."""
    for ini, fin in segmentar_oraciones(texto):
        fragmento = texto[ini:fin]
        n_palabras = len(re.findall(r"\b[\wÀ-ÿ]+\b", fragmento))
        if n_palabras <= max_palabras:
            continue
        candidato = None
        for m in _RE_CONECTOR.finditer(fragmento):
            izq = len(re.findall(r"\b[\wÀ-ÿ]+\b", fragmento[:m.start()]))
            der = len(re.findall(r"\b[\wÀ-ÿ]+\b", fragmento[m.end():]))
            if izq >= 8 and der >= 8:
                candidato = m
                break
        if candidato:
            conector = candidato.group(1)
            nuevo = ". " + conector[0].upper() + conector[1:].lower() + ", "
            yield (
                ini + candidato.start(), ini + candidato.end(), nuevo, True,
                f"Oracion de {n_palabras} palabras: se divide en el conector '{conector}' "
                f"(no altera la relacion logica)",
            )
        else:
            yield (
                ini, fin, "", False,
                f"Oracion de {n_palabras} palabras (limite {max_palabras}): "
                f"revisar division manual; no se hallo un punto de corte seguro",
            )


def reglas_estilo() -> List[Regla]:
    return [REGLA_DONDE, REGLA_DONDE_SUGERENCIA]

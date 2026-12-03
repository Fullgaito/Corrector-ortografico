"""Reglas linguisticas locales (sin servicios externos).

Cada regla es una expresion regular con contexto + una funcion de reemplazo y
un *guard* opcional que puede vetar la coincidencia. Ninguna regla hace
sustitucion global ciega: todas exigen contexto gramatical.

Niveles:
    ``ortografia``  -> se aplica incluso en secciones sensibles (objetivos,
                       metodologia, resultados, conclusiones).
    ``gramatica``   -> solo en secciones no sensibles.
    ``estilo``      -> ver ``style.py``.

Confianza:
    ``alta``  -> se aplica automaticamente.
    ``media`` -> se registra como sugerencia (estado "requiere revision").
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Callable, List, Optional, Pattern

VOCALES_TILDE = {"a": "á", "e": "é", "i": "í", "o": "ó", "u": "ú"}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def conservar_caja(original: str, nuevo: str) -> str:
    """Aplica la capitalizacion del original al texto nuevo."""
    if original.isupper() and len(original) > 1:
        return nuevo.upper()
    if original[:1].isupper():
        return nuevo[:1].upper() + nuevo[1:]
    return nuevo


def sin_tildes(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )


@dataclass
class Regla:
    id: str
    categoria: str
    patron: Pattern
    reemplazo: Callable[[re.Match], Optional[str]]
    motivo: str
    nivel: str = "gramatica"        # ortografia | gramatica | estilo
    confianza: str = "alta"         # alta | media
    guard: Optional[Callable[[re.Match, str], bool]] = None
    grupo: int = 0                  # grupo del match que se sustituye
    solo_deteccion: bool = False    # no propone texto, solo marca para revision

    def aplicar(self, texto: str):
        for m in self.patron.finditer(texto):
            if self.guard and not self.guard(m, texto):
                continue
            ini, fin = m.span(self.grupo)
            if self.solo_deteccion:
                yield ini, fin, ""
                continue
            nuevo = self.reemplazo(m)
            if nuevo is None:
                continue
            if texto[ini:fin] == nuevo:
                continue
            yield ini, fin, nuevo


# ---------------------------------------------------------------------------
# 1. Ortografia: tildes y erratas frecuentes
# ---------------------------------------------------------------------------
TILDES = {
    "ademas": "además", "analisis": "análisis", "aplicacion": "aplicación",
    "aplicaciones": "aplicaciones", "aqui": "aquí", "asi": "así",
    "automatico": "automático", "automatica": "automática",
    "automaticos": "automáticos", "automaticas": "automáticas",
    "basico": "básico", "basica": "básica", "cientifico": "científico",
    "cientifica": "científica", "codigo": "código", "comun": "común",
    "contexto": None, "critico": "crítico", "critica": "crítica",
    "deberia": "debería", "deberian": "deberían", "despues": "después",
    "dia": "día", "dias": "días", "documentacion": "documentación",
    "economico": "económico", "especifico": "específico",
    "especifica": "específica", "especificos": "específicos",
    "especificas": "específicas", "estandar": "estándar",
    "estandares": "estándares", "evaluacion": "evaluación",
    "generacion": "generación", "gestion": "gestión", "grafico": "gráfico",
    "implementacion": "implementación", "informacion": "información",
    "ingenieria": "ingeniería", "integracion": "integración",
    "interaccion": "interacción", "limitacion": "limitación",
    "logico": "lógico", "metodo": "método", "metodologia": "metodología",
    "metrica": "métrica", "metricas": "métricas", "mision": "misión",
    "numero": "número", "organizacion": "organización",
    "parametro": "parámetro", "parametros": "parámetros",
    "pequeno": "pequeño", "podria": "podría", "podrian": "podrían",
    "politica": "política", "practica": None, "produccion": "producción",
    "programacion": "programación", "rapido": "rápido", "razon": "razón",
    "revision": "revisión", "segun": "según", "sintesis": "síntesis",
    "tambien": "también", "tecnico": "técnico", "tecnica": "técnica",
    "tecnicos": "técnicos", "tecnicas": "técnicas", "tecnologia": "tecnología",
    "tecnologias": "tecnologías", "teoria": "teoría", "trazabilidad": None,
    "ultimo": "último", "ultima": "última", "unico": "único", "unica": "única",
    "validacion": "validación", "version": "versión", "versiones": None,
}
_TILDES_ACTIVAS = {k: v for k, v in TILDES.items() if v}

ERRATAS = {
    "sinembargo": "sin embargo",
    "osea": "o sea",
    "atravez": "a través",
    "aveces": "a veces",
    "enfoncar": "enfocar",
    "porsupuesto": "por supuesto",
    "talvez": "tal vez",
    "apartir": "a partir",
    "sobretodo": "sobre todo",
    "atraves": "a través",
    "concecuencia": "consecuencia",
    "desarollo": "desarrollo",
    "desarrolo": "desarrollo",
    "echo": None,          # ambiguo (hecho / echo): no se corrige
    "implementancion": "implementación",
    "sofware": "software",
    "softwares": None,
    "problematica": "problemática",
}
_ERRATAS_ACTIVAS = {k: v for k, v in ERRATAS.items() if v}


def _regla_diccionario(id_: str, mapa: dict, motivo: str, categoria: str) -> Regla:
    patron = re.compile(
        r"\b(" + "|".join(sorted(map(re.escape, mapa), key=len, reverse=True)) + r")\b",
        re.IGNORECASE,
    )

    def repl(m: re.Match) -> Optional[str]:
        destino = mapa.get(m.group(1).lower())
        if not destino:
            return None
        return conservar_caja(m.group(1), destino)

    return Regla(id_, categoria, patron, repl, motivo, nivel="ortografia")


# ---------------------------------------------------------------------------
# 2. Puntuacion y espacios
# ---------------------------------------------------------------------------
def _reglas_espaciado() -> List[Regla]:
    return [
        Regla(
            "ESP-001", "espacios",
            re.compile(r"(?<=\S)[ \t]{2,}(?=\S)"),
            lambda m: " ",
            "Espacios multiples entre palabras",
            nivel="ortografia",
        ),
        Regla(
            "ESP-002", "puntuacion",
            re.compile(r"\s+([,;:.!?])(?=\s|$)"),
            lambda m: m.group(1),
            "Espacio sobrante antes de signo de puntuacion",
            nivel="ortografia",
        ),
        Regla(
            "ESP-003", "puntuacion",
            re.compile(r"(?<=[A-Za-zÀ-ÿ])([,;])(?=[A-Za-zÀ-ÿ])"),
            lambda m: m.group(1) + " ",
            "Falta espacio despues del signo de puntuacion",
            nivel="ortografia",
        ),
        Regla(
            "ESP-004", "puntuacion",
            re.compile(r"(?<=[a-zà-ÿ]{3})\.(?=[A-ZÀ-Þ][a-zà-ÿ]{2})"),
            lambda m: ". ",
            "Falta espacio despues del punto",
            nivel="ortografia",
        ),
        Regla(
            "ESP-005", "puntuacion",
            re.compile(r"([,;:])\1+"),
            lambda m: m.group(1),
            "Signo de puntuacion duplicado",
            nivel="ortografia",
        ),
        Regla(
            "ESP-006", "puntuacion",
            re.compile(r"\s+$"),
            lambda m: "",
            "Espacios al final del parrafo",
            nivel="ortografia",
        ),
    ]


# ---------------------------------------------------------------------------
# 3. Repeticiones accidentales
# ---------------------------------------------------------------------------
_PALABRAS_REPETIBLES = {"no", "si", "sí", "muy", "que"}


def _regla_repeticion(palabras_validas: List[str]) -> Regla:
    validas = {p.lower() for p in palabras_validas}

    patron = re.compile(r"\b([A-Za-zÀ-ÿ]{2,})(\s+)(\1)\b", re.IGNORECASE)

    def guard(m: re.Match, texto: str) -> bool:
        palabra = m.group(1).lower()
        if palabra in validas:
            return False
        # "que que" es error; "muy muy" se deja al revisor
        if palabra in _PALABRAS_REPETIBLES - {"que"}:
            return False
        return True

    return Regla(
        "REP-001", "repeticion", patron,
        lambda m: m.group(1),
        "Palabra repetida de forma accidental",
        nivel="ortografia", guard=guard,
    )


# ---------------------------------------------------------------------------
# 4. Concordancia y construcciones verbales
# ---------------------------------------------------------------------------
# 4.1  "son utilizan" -> "se utilizan"
_VERBOS_3PL = (
    "utilizan|usan|emplean|aplican|permiten|generan|requieren|presentan|"
    "incorporan|adoptan|integran|ejecutan|desarrollan|consideran|analizan"
)
_REGLA_SON_VERBO = Regla(
    "GRA-001", "concordancia",
    re.compile(r"\b(son)\s+(" + _VERBOS_3PL + r")\b", re.IGNORECASE),
    lambda m: conservar_caja(m.group(1), "se") + " " + m.group(2),
    "Construccion verbal incorrecta: 'son + verbo conjugado' -> pasiva refleja 'se + verbo'",
)

# 4.2  coordinacion verbo conjugado + infinitivo
_INFINITIVOS = {
    "generar": "genera", "aportar": "aporta", "crear": "crea",
    "producir": "produce", "ocasionar": "ocasiona", "implicar": "implica",
    "conllevar": "conlleva", "suponer": "supone", "limitar": "limita",
    "dificultar": "dificulta", "afectar": "afecta", "comprometer": "compromete",
    "incrementar": "incrementa", "reducir": "reduce", "aumentar": "aumenta",
    "debilitar": "debilita", "obstaculizar": "obstaculiza",
    "introducir": "introduce", "favorecer": "favorece",
}
# Verbos finitos que NO rigen infinitivo (evita falsos positivos como
# "permite ... y generar", donde el infinitivo es correcto).
_FINITOS_NO_RIGEN_INF = (
    "dificulta|dificultan|genera|generan|aporta|aportan|limita|limitan|"
    "incrementa|incrementan|reduce|reducen|aumenta|aumentan|afecta|afectan|"
    "compromete|comprometen|debilita|debilitan|obstaculiza|obstaculizan|"
    "ocasiona|ocasionan|produce|producen"
)
_RE_CUALQUIER_INFINITIVO = re.compile(r"\b\w{3,}(?:ar|er|ir)\b", re.IGNORECASE)


def _repl_infinitivo(m: re.Match) -> Optional[str]:
    finito = m.group(1)
    inf = m.group(3)
    base = _INFINITIVOS.get(inf.lower())
    if not base:
        return None
    if finito.lower().endswith("n"):      # sujeto plural
        base += "n"
    return conservar_caja(inf, base)


def _guard_infinitivo(m: re.Match, texto: str) -> bool:
    medio = m.group(2)
    # Si ya hay otro infinitivo entre el verbo finito y la "y", la
    # coordinacion de infinitivos es legitima.
    if _RE_CUALQUIER_INFINITIVO.search(medio):
        return False
    # Preposiciones que rigen infinitivo justo antes de la "y"
    if re.search(r"\b(para|sin|al|de|tras|antes de|despues de|después de)\s*$", medio, re.I):
        return False
    return True


_REGLA_COORD_INFINITIVO = Regla(
    "GRA-002", "concordancia",
    re.compile(
        r"\b(" + _FINITOS_NO_RIGEN_INF + r")\b([^.;:!?]{0,90}?)\sy\s("
        + "|".join(_INFINITIVOS) + r")\b",
        re.IGNORECASE,
    ),
    _repl_infinitivo,
    "Coordinacion incorrecta: el segundo verbo debe ir conjugado como el primero",
    guard=_guard_infinitivo,
    grupo=3,
)

# 4.3  subjuntivo indebido en oracion principal
_SUBJUNTIVO = {
    "aporte": "aporta", "genere": "genera", "permita": "permite",
    "busque": "busca", "plantee": "plantea", "ofrezca": "ofrece",
    "contribuya": "contribuye", "demuestre": "demuestra",
    "proponga": "propone", "establezca": "establece", "integre": "integra",
}
_SUJETOS = (
    "propuesta|investigacion|investigación|trabajo|estudio|framework|modelo|"
    "documento|articulo|artículo|proyecto|metodologia|metodología|tesis|analisis|análisis"
)
_DISPARADORES_SUBJ = re.compile(
    r"\b(que|para|aunque|cuando|si|ojala|ojalá|espera|esperan|busca|buscan|"
    r"pretende|pretenden|sugiere|sugieren|recomienda|recomiendan|exige|exigen|"
    r"requiere|requieren|necesario|posible|importante|deseable|fin de|"
    r"siempre|mientras|cualquiera|quien|quienes)\s*$",
    re.IGNORECASE,
)


def _guard_subjuntivo(m: re.Match, texto: str) -> bool:
    previo = texto[max(0, m.start() - 70):m.start()]
    if _DISPARADORES_SUBJ.search(previo.rstrip()):
        return False
    # "que" en cualquier punto del fragmento inmediatamente anterior
    if re.search(r"\bque\b[^.;:!?]{0,40}$", previo, re.IGNORECASE):
        return False
    return True


_REGLA_SUBJUNTIVO = Regla(
    "GRA-003", "modo verbal",
    re.compile(
        r"\b(la|el|esta|este|esa|ese|dicha|dicho)\s+(" + _SUJETOS + r")\s+("
        + "|".join(_SUBJUNTIVO) + r")\b",
        re.IGNORECASE,
    ),
    lambda m: conservar_caja(m.group(3), _SUBJUNTIVO[m.group(3).lower()]),
    "Modo verbal: la oracion principal enunciativa exige indicativo, no subjuntivo",
    guard=_guard_subjuntivo,
    grupo=3,
)

# 4.4  concordancia de genero articulo + sustantivo
_FEMENINOS = (
    "herramienta|herramientas|propuesta|propuestas|practica|práctica|"
    "practicas|prácticas|gestion|gestión|metodologia|metodología|evidencia|"
    "evidencias|revision|revisión|trazabilidad|calidad|seguridad|"
    "documentacion|documentación|adopcion|adopción|integracion|integración"
)
_MASCULINOS = (
    "framework|frameworks|proceso|procesos|modelo|modelos|enfoque|enfoques|"
    "riesgo|riesgos|objetivo|objetivos|resultado|resultados|equipo|equipos|"
    "desarrollo|desarrollos|codigo|código|analisis|análisis"
)
_ART_M2F = {"el": "la", "los": "las", "un": "una", "unos": "unas",
            "del": "de la", "este": "esta", "estos": "estas",
            "dicho": "dicha", "dichos": "dichas"}
_ART_F2M = {"la": "el", "las": "los", "una": "un", "unas": "unos",
            "esta": "este", "estas": "estos", "dicha": "dicho",
            "dichas": "dichos"}

_REGLA_GENERO_M2F = Regla(
    "GRA-004", "concordancia",
    re.compile(r"\b(" + "|".join(_ART_M2F) + r")\s+(" + _FEMENINOS + r")\b", re.IGNORECASE),
    lambda m: conservar_caja(m.group(1), _ART_M2F[m.group(1).lower()]),
    "Concordancia de genero entre determinante y sustantivo femenino",
    grupo=1,
)
_REGLA_GENERO_F2M = Regla(
    "GRA-005", "concordancia",
    re.compile(r"\b(" + "|".join(_ART_F2M) + r")\s+(" + _MASCULINOS + r")\b", re.IGNORECASE),
    lambda m: conservar_caja(m.group(1), _ART_F2M[m.group(1).lower()]),
    "Concordancia de genero entre determinante y sustantivo masculino",
    grupo=1,
)

# 4.5  numero: "los X" + verbo singular frecuente
_REGLA_NUMERO = Regla(
    "GRA-006", "concordancia",
    re.compile(
        r"\b(los|las)\s+([a-zà-ÿ]{3,})s\s+(es|era|fue|ha|tiene|permite|genera|aporta)\b",
        re.IGNORECASE,
    ),
    lambda m: None,
    "Posible discordancia de numero entre sujeto plural y verbo singular",
    confianza="media",
    solo_deteccion=True,
)


# ---------------------------------------------------------------------------
# 5. Regimen preposicional
# ---------------------------------------------------------------------------
def _reglas_preposiciones() -> List[Regla]:
    reglas = [
        Regla(
            "PRE-001", "regimen preposicional",
            re.compile(r"\b(con|en)\s+base\s+a\b", re.IGNORECASE),
            lambda m: conservar_caja(m.group(0), "con base en"),
            "'Con base a' / 'en base a' -> 'con base en'",
            nivel="ortografia",
        ),
        Regla(
            "PRE-002", "regimen preposicional",
            re.compile(r"\bde\s+acuerdo\s+a\b(?!\s*l\b)", re.IGNORECASE),
            lambda m: conservar_caja(m.group(0), "de acuerdo con"),
            "'De acuerdo a' -> 'de acuerdo con'",
            nivel="ortografia",
        ),
        Regla(
            "PRE-003", "regimen preposicional",
            re.compile(r"\ben\s+relaci([oó])n\s+a\b(?!\s*l\b)", re.IGNORECASE),
            lambda m: conservar_caja(m.group(0), f"en relaci{m.group(1)}n con"),
            "'En relacion a' -> 'en relacion con' ('con relacion a' ya es correcto)",
            nivel="ortografia",
        ),
        # "relacionadas a" -> "relacionadas con" (solo ante sintagma nominal)
        Regla(
            "PRE-004", "regimen preposicional",
            re.compile(
                r"\b(relacionad[oa]s?)\s+(a)\s+(?=(la|las|el|los|un|una|unos|unas|"
                r"su|sus|este|esta|estos|estas|dicho|dicha|[a-zà-ÿ]{3,}))",
                re.IGNORECASE,
            ),
            lambda m: "con",
            "'Relacionado a' -> 'relacionado con' (regimen del participio)",
            nivel="ortografia",
            grupo=2,
        ),
        # "relacionado al" -> ambiguo: se sugiere, no se aplica
        Regla(
            "PRE-005", "regimen preposicional",
            re.compile(r"\b(relacionad[oa]s?)\s+al\b", re.IGNORECASE),
            lambda m: f"{m.group(1)} con el",
            "'Relacionado al' suele corresponder a 'relacionado con el'; revisar el contexto",
            confianza="media",
        ),
        Regla(
            "PRE-006", "regimen preposicional",
            re.compile(r"\bdiferente\s+a\b(?!\s*l\b)", re.IGNORECASE),
            lambda m: conservar_caja(m.group(0), "diferente de"),
            "'Diferente a' -> 'diferente de' en registro formal",
            confianza="media",
        ),
    ]
    return reglas


# ---------------------------------------------------------------------------
# 6. Registro academico (sugerencias)
# ---------------------------------------------------------------------------
_COLOQUIALES = {
    r"\bhoy\s+en\s+d[ií]a\b": "en la actualidad",
    r"\bun\s+mont[oó]n\s+de\b": "un numero considerable de",
    r"\bmuchisim[oa]s?\b": "numerosos",
    r"\bcosas?\b": "elementos / aspectos",
    r"\bse\s+puede\s+ver\s+que\b": "se observa que",
    r"\bpor\s+ende\b": "por lo tanto",
    r"\ba\s+nivel\s+de\b": "en el ambito de",
    r"\ben\s+mi\s+opini[oó]n\b": "a juicio del autor",
    r"\byo\s+(creo|pienso|considero)\b": "se considera",
    r"\bcreo\s+que\b": "se considera que",
    r"\bbastante\b": "considerablemente",
    r"\betc\.": "entre otros",
}


def _reglas_registro() -> List[Regla]:
    reglas: List[Regla] = []
    for i, (patron, alternativa) in enumerate(_COLOQUIALES.items(), start=1):
        reglas.append(
            Regla(
                f"REG-{i:03d}", "registro academico",
                re.compile(patron, re.IGNORECASE),
                (lambda alt: lambda m: alt)(alternativa),
                f"Expresion poco apropiada para la redaccion academica; alternativa: '{alternativa}'",
                nivel="estilo",
                confianza="media",
            )
        )
    return reglas


# ---------------------------------------------------------------------------
# Catalogo
# ---------------------------------------------------------------------------
def construir_reglas(cfg) -> List[Regla]:
    reglas: List[Regla] = []
    reglas.append(_regla_diccionario("ORT-001", _TILDES_ACTIVAS,
                                     "Falta la tilde", "ortografia"))
    reglas.append(_regla_diccionario("ORT-002", _ERRATAS_ACTIVAS,
                                     "Errata frecuente", "ortografia"))
    reglas.extend(_reglas_espaciado())
    reglas.append(_regla_repeticion(cfg.palabras_repetidas_validas))
    reglas.extend([
        _REGLA_SON_VERBO,
        _REGLA_COORD_INFINITIVO,
        _REGLA_SUBJUNTIVO,
        _REGLA_GENERO_M2F,
        _REGLA_GENERO_F2M,
        _REGLA_NUMERO,
    ])
    reglas.extend(_reglas_preposiciones())
    reglas.extend(_reglas_registro())

    desactivadas = set(cfg.reglas_desactivadas)
    solo_sug = set(cfg.reglas_solo_sugerencia)
    salida = []
    for r in reglas:
        if r.id in desactivadas:
            continue
        if r.id in solo_sug:
            r = Regla(r.id, r.categoria, r.patron, r.reemplazo, r.motivo,
                      r.nivel, "media", r.guard, r.grupo, r.solo_deteccion)
        salida.append(r)
    return salida

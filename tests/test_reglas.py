"""Pruebas de las reglas linguisticas sobre texto plano."""

import pytest

from corrector_tfg.config import Config
from corrector_tfg.rules import construir_reglas
from corrector_tfg.style import (dividir_oraciones_largas, reglas_estilo,
                                 segmentar_oraciones)

CFG = Config()
REGLAS = construir_reglas(CFG) + reglas_estilo()


def aplicar(texto: str, solo_auto: bool = True) -> str:
    """Aplica las reglas de alta confianza, de derecha a izquierda."""
    cambios = []
    for regla in REGLAS:
        if solo_auto and (regla.confianza != "alta" or regla.solo_deteccion):
            continue
        for ini, fin, nuevo in regla.aplicar(texto):
            cambios.append((ini, fin, nuevo))
    ocupados = []
    salida = texto
    for ini, fin, nuevo in sorted(cambios, key=lambda c: (c[0], -(c[1] - c[0]))):
        if any(ini < b and a < fin for a, b in ocupados):
            continue
        ocupados.append((ini, fin))
    for ini, fin, nuevo in sorted(
        [c for c in cambios if (c[0], c[1]) in ocupados], reverse=True
    ):
        salida = salida[:ini] + nuevo + salida[fin:]
    return salida


def sugerencias(texto: str):
    out = []
    for regla in REGLAS:
        if regla.confianza == "alta" and not regla.solo_deteccion:
            continue
        for ini, fin, nuevo in regla.aplicar(texto):
            out.append((regla.id, texto[ini:fin], nuevo))
    return out


# ---------------------------------------------------------------------------
# Casos de prueba exigidos
# ---------------------------------------------------------------------------
def test_son_utilizan():
    t = ("Herramientas como GitHub Copilot, ChatGPT, Claude y otros asistentes "
         "de programacion son utilizan de forma cotidiana.")
    assert "se utilizan de forma cotidiana" in aplicar(t)
    assert "son utilizan" not in aplicar(t)


def test_coordinacion_infinitivo():
    t = "Esta practica dificulta la trazabilidad de la IAG y generar riesgos."
    assert "y genera riesgos" in aplicar(t)


def test_coordinacion_infinitivo_plural():
    t = "Estas practicas dificultan la trazabilidad y generar riesgos."
    assert "y generan riesgos" in aplicar(t)


def test_subjuntivo_a_indicativo():
    t = "La propuesta aporte una sintesis estructurada de las practicas."
    assert "La propuesta aporta una" in aplicar(t)


def test_con_base_a():
    assert "Con base en la evidencia" in aplicar("Con base a la evidencia recogida.")
    assert "con base en los datos" in aplicar("en base a los datos obtenidos.")


def test_relacionadas_a():
    t = "practicas relacionadas a la gobernanza de la IAG"
    assert "relacionadas con la gobernanza" in aplicar(t)


# ---------------------------------------------------------------------------
# Conservacion de usos validos (no sustituir globalmente)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("texto", [
    "El equipo busca que la propuesta aporte valor al proceso.",
    "Es necesario que la propuesta aporte evidencia suficiente.",
    "Se espera que el estudio genere resultados replicables.",
    "Para que la investigacion aporte valor debe documentarse.",
])
def test_subjuntivo_valido_se_conserva(texto):
    assert aplicar(texto) == texto


@pytest.mark.parametrize("texto", [
    "El framework permite documentar decisiones y generar evidencia auditable.",
    "La guia sirve para revisar el repositorio y generar trazabilidad.",
    "El proceso busca ordenar las tareas y generar valor.",
])
def test_infinitivo_valido_se_conserva(texto):
    assert aplicar(texto) == texto


@pytest.mark.parametrize("texto", [
    "recomendaciones relacionadas con el SDLC",
    "Los asistentes son utilizados por los equipos agiles.",
    "Estas herramientas son utiles para la gobernanza.",
])
def test_otros_usos_validos(texto):
    assert aplicar(texto) == texto


def test_donde_locativo_se_conserva():
    t = "Se analizo el pais donde operan los equipos agiles."
    assert aplicar(t) == t


def test_donde_no_locativo_se_sustituye():
    t = "Se analizo el proceso donde participaron los equipos."
    assert "proceso en el que participaron" in aplicar(t)
    t2 = "Se describe la etapa donde se recolectaron los datos."
    assert "etapa en la que se recolectaron" in aplicar(t2)


def test_donde_con_preposicion_previa_se_conserva():
    t = "El modelo en donde se apoya la propuesta es conocido."
    assert aplicar(t) == t


# ---------------------------------------------------------------------------
# Ortografia, espacios y repeticiones
# ---------------------------------------------------------------------------
def test_tildes_y_espacios():
    t = "El  analisis tambien considera la informacion , segun el metodo."
    r = aplicar(t)
    assert "análisis" in r and "también" in r and "información," in r and "según" in r
    assert "  " not in r


def test_repeticion_de_palabra():
    assert aplicar("registra el uso en el el repositorio.") == \
        "registra el uso en el repositorio."


def test_no_altera_cifras():
    t = "El 45,5 % de los equipos adopto la practica en 2023."
    assert "45,5 %" in aplicar(t) and "2023" in aplicar(t)


def test_concordancia_de_genero():
    assert "la herramienta" in aplicar("Se evaluo el herramienta propuesta.")
    assert "el framework" in aplicar("Se evaluo la framework propuesta.")


# ---------------------------------------------------------------------------
# Sugerencias (no se aplican)
# ---------------------------------------------------------------------------
def test_registro_academico_es_sugerencia():
    ids = [s[0] for s in sugerencias("Hoy en dia yo creo que el resultado es bastante bueno.")]
    assert any(i.startswith("REG-") for i in ids)
    # no se aplica automaticamente
    assert "yo creo" in aplicar("Hoy en dia yo creo que el resultado es claro.")


def test_relacionado_al_es_sugerencia():
    t = "riesgos relacionados al uso de la IAG"
    assert aplicar(t) == t
    assert any(s[0] == "PRE-005" for s in sugerencias(t))


# ---------------------------------------------------------------------------
# Oraciones largas
# ---------------------------------------------------------------------------
def test_segmentar_oraciones():
    t = "Primera oracion. Segunda oracion; Tercera parte. Cuarta."
    assert len(segmentar_oraciones(t)) == 4
    # un punto y coma seguido de minuscula NO corta la oracion
    assert len(segmentar_oraciones("Una parte; otra parte de la misma oracion.")) == 1


def test_division_en_conector():
    larga = (
        "El framework propuesto organiza la gobernanza de la inteligencia artificial "
        "generativa dentro del ciclo de vida del software mediante controles "
        "especificos y puntos de verificacion aplicables a cada entrega del equipo, "
        "sin embargo, su adopcion exige una revision detallada de los procesos "
        "internos de cada organizacion participante y una capacitacion sostenida "
        "del personal tecnico involucrado en las distintas fases del trabajo."
    )
    cambios = list(dividir_oraciones_largas(larga, 45))
    assert cambios and cambios[0][3] is True
    ini, fin, nuevo, _, _ = cambios[0]
    resultado = larga[:ini] + nuevo + larga[fin:]
    assert ". Sin embargo, " in resultado


def test_oracion_larga_sin_corte_seguro_es_sugerencia():
    larga = "palabra " * 60
    cambios = list(dividir_oraciones_largas(larga.strip() + ".", 45))
    assert cambios and cambios[0][3] is False


def test_oracion_corta_no_se_toca():
    assert list(dividir_oraciones_largas("Una oracion breve y clara.", 45)) == []

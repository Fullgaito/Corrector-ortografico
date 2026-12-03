"""Pruebas de integracion sobre el .docx completo."""

import hashlib
import shutil

import pytest
from docx import Document
from docx.oxml.ns import qn

from corrector_tfg.config import Config
from corrector_tfg.corrector import Corrector
from corrector_tfg.docx_model import recorrer_documento
from corrector_tfg.models import APLICADO


def _sha(ruta):
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _texto_completo(ruta):
    doc = Document(str(ruta))
    partes = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for fila in t.rows:
            for celda in fila.cells:
                partes.append(celda.text)
    return "\n".join(partes)


@pytest.fixture()
def ejecucion(documento_ejemplo, carpeta_salida):
    original = _sha(documento_ejemplo)
    salida = Corrector(Config()).procesar(str(documento_ejemplo), str(carpeta_salida))
    return salida, documento_ejemplo, original


# ---------------------------------------------------------------------------
def test_original_intacto(ejecucion):
    salida, entrada, sha_inicial = ejecucion
    assert _sha(entrada) == sha_inicial
    assert salida.docx != entrada


def test_salida_se_puede_abrir(ejecucion):
    salida, _, _ = ejecucion
    assert salida.docx.is_file()
    doc = Document(str(salida.docx))          # no debe lanzar excepcion
    assert len(doc.paragraphs) > 5


def test_informe_generado(ejecucion):
    salida, _, _ = ejecucion
    assert salida.informe.is_file()
    assert salida.informe.suffix in (".xlsx", ".csv")
    assert salida.resumen.is_file()
    assert "RESUMEN DE CORRECCION" in salida.resumen.read_text(encoding="utf-8")
    assert salida.hallazgos
    fila = salida.hallazgos[0].como_fila()
    for columna in ("seccion", "ubicacion", "texto_original", "texto_corregido",
                    "categoria", "motivo", "estado"):
        assert columna in fila


def test_correcciones_exigidas(ejecucion):
    salida, _, _ = ejecucion
    texto = _texto_completo(salida.docx)
    assert "se utilizan de forma cotidiana" in texto
    assert "son utilizan" not in texto
    assert "y genera riesgos" in texto
    assert "La propuesta aporta una" in texto
    assert "Con base en la evidencia" in texto
    assert "relacionadas con la gobernanza" in texto
    assert "proceso en el que participaron" in texto


def test_usos_validos_conservados(ejecucion):
    salida, _, _ = ejecucion
    texto = _texto_completo(salida.docx)
    # subjuntivo correcto tras "busca que"
    assert "busca que la propuesta aporte valor" in texto
    # infinitivo correcto tras verbo que lo rige
    assert "documentar las decisiones y generar evidencia" in texto
    # "relacionadas con" ya correcto
    assert "relacionadas con el SDLC" in texto


def test_cifras_y_referencias_intactas(ejecucion):
    salida, _, _ = ejecucion
    texto = _texto_completo(salida.docx)
    assert "45,5 %" in texto
    # La seccion Referencias no se toca (ni siquiera las tildes)
    assert "Revista de Ingenieria de Software, 12(3), 45-67." in texto


def test_resumen_sin_duplicado(ejecucion):
    salida, _, _ = ejecucion
    texto = _texto_completo(salida.docx)
    assert texto.count("El estudio demuestra la viabilidad del framework") == 1
    assert "en entornos reales de desarrollo de software." in texto


def test_seccion_sensible_solo_ortografia(ejecucion):
    """En Metodologia se corrigen tildes pero no se reescribe la redaccion."""
    salida, _, _ = ejecucion
    texto = _texto_completo(salida.docx)
    assert "Hoy en día la propuesta aporte evidencia parcial" in texto


def test_tabla_preservada_y_corregida(ejecucion):
    salida, _, _ = ejecucion
    doc = Document(str(salida.docx))
    assert len(doc.tables) == 1
    tabla = doc.tables[0]
    assert len(tabla.rows) == 2 and len(tabla.columns) == 2
    assert "en el repositorio" in tabla.cell(1, 1).text
    assert "el el" not in tabla.cell(1, 1).text


def test_hipervinculo_preservado(ejecucion):
    salida, _, _ = ejecucion
    doc = Document(str(salida.docx))
    enlaces = doc.element.body.findall(f".//{qn('w:hyperlink')}")
    assert len(enlaces) == 1
    texto_enlace = "".join(t.text or "" for t in enlaces[0].iter(qn("w:t")))
    # El texto del hipervinculo no se modifica (queda como sugerencia)
    assert texto_enlace == "la guia tambien disponible en linea"
    rels = [r for r in doc.part.rels.values() if r.reltype.endswith("hyperlink")]
    assert any("example.org" in r.target_ref for r in rels)


def test_campo_bibliografico_preservado(ejecucion):
    salida, _, _ = ejecucion
    doc = Document(str(salida.docx))
    instr = [t for t in doc.element.body.iter(qn("w:instrText"))]
    assert instr and "CSL_CITATION" in (instr[0].text or "")
    assert "(Garcia & Lopez, 2023)" in _texto_completo(salida.docx)


def test_negrita_y_runs_preservados(ejecucion):
    salida, _, _ = ejecucion
    doc = Document(str(salida.docx))
    negritas = [r.text for p in doc.paragraphs for r in p.runs if r.bold]
    assert any("relacionadas con" in t or t.strip() == "con" for t in negritas)


def test_lista_numerada_preservada(ejecucion):
    salida, _, _ = ejecucion
    doc = Document(str(salida.docx))
    lista = [p for p in doc.paragraphs if "list" in p.style.name.lower()]
    assert len(lista) == 2
    assert "relacionadas con la IAG" in lista[0].text
    # la clase 'lista' se normaliza aparte del cuerpo de texto
    clases = {c["clase"] for c in salida.cambios_formato}
    assert "titulo_1" not in clases or "cuerpo" in clases


def test_titulos_preservados(ejecucion):
    salida, _, _ = ejecucion
    doc = Document(str(salida.docx))
    titulos = [p.text for p in doc.paragraphs if p.style.name.lower().startswith("heading")]
    assert "Resumen" in titulos and "Referencias" in titulos


# ---------------------------------------------------------------------------
def test_idempotencia(documento_ejemplo, tmp_path):
    """Una segunda ejecucion no vuelve a aplicar los mismos cambios."""
    salida1 = Corrector(Config()).procesar(str(documento_ejemplo), str(tmp_path / "s1"))
    aplicados1 = [h for h in salida1.hallazgos if h.estado == APLICADO]
    assert aplicados1

    intermedio = tmp_path / "paso2.docx"
    shutil.copy2(salida1.docx, intermedio)
    salida2 = Corrector(Config()).procesar(str(intermedio), str(tmp_path / "s2"))
    aplicados2 = [h for h in salida2.hallazgos if h.estado == APLICADO]
    assert aplicados2 == [], [h.regla_id + ": " + h.original for h in aplicados2]
    assert salida2.cambios_formato == []
    assert _texto_completo(salida2.docx) == _texto_completo(salida1.docx)


def test_modo_analisis_no_modifica(documento_ejemplo, tmp_path):
    cfg = Config()
    cfg.dry_run = True
    sha = _sha(documento_ejemplo)
    salida = Corrector(cfg).procesar(str(documento_ejemplo), str(tmp_path / "an"))
    assert salida.docx is None
    assert salida.informe.is_file()
    assert _sha(documento_ejemplo) == sha
    assert all(h.estado != APLICADO for h in salida.hallazgos)
    assert salida.hallazgos


def test_formato_uniformado(ejecucion):
    salida, _, _ = ejecucion
    assert salida.cambios_formato, "no se detectaron divergencias de formato"
    atributos = {c["atributo"] for c in salida.cambios_formato}
    assert {"fuente", "alineacion"} & atributos
    # Los titulos conservan su propio perfil (no se igualan al cuerpo)
    clases = {c["clase"] for c in salida.cambios_formato}
    assert "cuerpo" in clases


def test_terminologia_protegida(ejecucion):
    salida, _, _ = ejecucion
    texto = _texto_completo(salida.docx)
    for termino in ("inteligencia artificial generativa", "IAG", "SDLC",
                    "framework", "equipos agiles", "GitHub Copilot", "ChatGPT"):
        assert termino in texto


def test_entrada_invalida(tmp_path):
    with pytest.raises(FileNotFoundError):
        Corrector(Config()).procesar(str(tmp_path / "no_existe.docx"), str(tmp_path))
    falso = tmp_path / "archivo.txt"
    falso.write_text("hola", encoding="utf-8")
    with pytest.raises(ValueError):
        Corrector(Config()).procesar(str(falso), str(tmp_path))

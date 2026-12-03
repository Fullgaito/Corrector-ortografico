"""Motores opcionales: LanguageTool y modelo de lenguaje externo.

Ambos son OPCIONALES y estan desactivados por defecto. El modo por defecto
funciona totalmente en local con las reglas de ``rules.py`` / ``style.py``.

Credenciales: NUNCA se escriben en codigo ni en la configuracion; se leen
exclusivamente de variables de entorno (``Config.llm_variable_entorno``).
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Iterable, List, Optional, Tuple

LOG = logging.getLogger("corrector_tfg.engines")

Propuesta = Tuple[int, int, str, str, str]   # inicio, fin, nuevo, categoria, motivo


# ---------------------------------------------------------------------------
# LanguageTool (local via Java, o servidor publico)
# ---------------------------------------------------------------------------
class MotorLanguageTool:
    """Envoltorio de ``language_tool_python``.

    Limitaciones reales conocidas para espanol:
      * requiere Java 8+ instalado; la primera ejecucion descarga ~200 MB.
      * la cobertura de gramatica en espanol es notablemente menor que en
        ingles: detecta bien ortografia, tildes y concordancia simple, pero
        falla con subordinadas largas y con terminologia tecnica.
      * no entiende el contexto academico: propone cambios que pueden alterar
        el sentido, por eso aqui se registran como SUGERENCIAS salvo que el
        usuario fuerce ``--languagetool-aplicar``.
    """

    def __init__(self, idioma: str = "es"):
        self.disponible = False
        self.motivo_no_disponible = ""
        self._tool = None
        try:
            import language_tool_python  # type: ignore
        except ImportError:
            self.motivo_no_disponible = (
                "language_tool_python no esta instalado (pip install language-tool-python)"
            )
            return
        try:
            self._tool = language_tool_python.LanguageTool(idioma)
            self.disponible = True
        except Exception as exc:  # pragma: no cover - depende del entorno
            self.motivo_no_disponible = f"no se pudo iniciar LanguageTool: {exc}"

    def analizar(self, texto: str) -> List[Propuesta]:
        if not self.disponible or not texto.strip():
            return []
        propuestas: List[Propuesta] = []
        try:
            matches = self._tool.check(texto)
        except Exception as exc:  # pragma: no cover
            LOG.warning("LanguageTool fallo en un parrafo: %s", exc)
            return []
        for m in matches:
            if not m.replacements:
                continue
            ini, fin = m.offset, m.offset + m.errorLength
            nuevo = m.replacements[0]
            if nuevo == texto[ini:fin]:
                continue
            propuestas.append((
                ini, fin, nuevo, "languagetool",
                f"[LanguageTool] {m.ruleId}: {m.message}",
            ))
        return propuestas

    def cerrar(self) -> None:
        try:
            if self._tool is not None:
                self._tool.close()
        except Exception:  # pragma: no cover
            pass


# ---------------------------------------------------------------------------
# Modelo de lenguaje externo (opt-in explicito)
# ---------------------------------------------------------------------------
_PROMPT = """Eres un corrector de estilo academico en espanol. Recibes un parrafo
de un trabajo de grado. Devuelve SOLO un JSON valido con esta forma:

{"correcciones": [{"original": "...", "corregido": "...", "motivo": "..."}]}

Reglas estrictas:
- No cambies cifras, citas bibliograficas, referencias, nombres propios ni
  terminologia tecnica.
- No reformules citas textuales entre comillas.
- No alteres el significado ni agregues informacion.
- Corrige solo ortografia, concordancia, construcciones verbales incorrectas,
  repeticiones y registro academico.
- "original" debe ser una subcadena EXACTA del parrafo.
- Si no hay nada que corregir, devuelve {"correcciones": []}.

Parrafo:
---
%s
---"""


class MotorLLM:
    """Revision asistida por LLM. Desactivada salvo peticion explicita."""

    def __init__(self, modelo: str, var_entorno: str):
        self.disponible = False
        self.motivo_no_disponible = ""
        self.modelo = modelo
        self._cliente = None
        api_key = os.environ.get(var_entorno)
        if not api_key:
            self.motivo_no_disponible = (
                f"no se encontro la variable de entorno {var_entorno}"
            )
            return
        try:
            import anthropic  # type: ignore
        except ImportError:
            self.motivo_no_disponible = "el paquete 'anthropic' no esta instalado"
            return
        try:
            self._cliente = anthropic.Anthropic(api_key=api_key)
            self.disponible = True
        except Exception as exc:  # pragma: no cover
            self.motivo_no_disponible = f"no se pudo crear el cliente: {exc}"

    def analizar(self, texto: str) -> List[Propuesta]:
        if not self.disponible or len(texto.strip()) < 40:
            return []
        try:
            resp = self._cliente.messages.create(
                model=self.modelo,
                max_tokens=1500,
                messages=[{"role": "user", "content": _PROMPT % texto}],
            )
            contenido = "".join(
                b.text for b in resp.content if getattr(b, "type", "") == "text"
            )
        except Exception as exc:  # pragma: no cover
            LOG.warning("Fallo la llamada al LLM: %s", exc)
            return []

        m = re.search(r"\{.*\}", contenido, re.DOTALL)
        if not m:
            return []
        try:
            datos = json.loads(m.group(0))
        except json.JSONDecodeError:
            return []

        propuestas: List[Propuesta] = []
        for item in datos.get("correcciones", []):
            original = item.get("original", "")
            corregido = item.get("corregido", "")
            if not original or original == corregido:
                continue
            idx = texto.find(original)
            if idx < 0:
                continue          # el modelo no cito literalmente: se descarta
            propuestas.append((
                idx, idx + len(original), corregido, "revision asistida (LLM)",
                f"[LLM] {item.get('motivo', 'sugerencia de redaccion')}",
            ))
        return propuestas

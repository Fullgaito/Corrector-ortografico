"""Configuracion del corrector.

Toda la configuracion es opcional: el modo por defecto funciona localmente sin
servicios externos. El usuario puede entregar un JSON (o YAML si PyYAML esta
instalado) con la misma estructura que ``Config.to_dict()``.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

LOG = logging.getLogger("corrector_tfg.config")

# ---------------------------------------------------------------------------
# Terminologia que NUNCA debe tocarse (se protege antes de cualquier regla).
# ---------------------------------------------------------------------------
TERMINOS_PROTEGIDOS_BASE: List[str] = [
    "inteligencia artificial generativa",
    "IAG",
    "SDLC",
    "framework",
    "frameworks",
    "gobernanza",
    "equipos agiles",
    "equipos ágiles",
    "DevOps",
    "DevSecOps",
    "CI/CD",
    "pull request",
    "prompt",
    "prompts",
    "prompting",
    "LLM",
    "LLMs",
    "GitHub Copilot",
    "ChatGPT",
    "Claude",
    "Gemini",
    "Copilot",
    "Scrum",
    "Kanban",
    "sprint",
    "backlog",
    "code review",
    "commit",
    "commits",
    "repositorio",
    "machine learning",
    "deep learning",
    "software",
    "hardware",
    "testing",
    "deployment",
    "rollback",
    "pipeline",
    "tenant",
    "workload",
    "firewall",
    "backup",
]

# Secciones donde solo se permite correccion ortografica / de espaciado
# (no se reescribe redaccion ni estilo): objetivos, metodologia, resultados,
# conclusiones y cualquier afirmacion cientifica.
SECCIONES_SOLO_ORTOGRAFIA_BASE: List[str] = [
    "objetivo",
    "objetivos",
    "objetivo general",
    "objetivos especificos",
    "objetivos específicos",
    "metodologia",
    "metodología",
    "diseno metodologico",
    "diseño metodológico",
    "resultado",
    "resultados",
    "hallazgos",
    "discusion",
    "discusión",
    "conclusion",
    "conclusiones",
    "recomendaciones",
]

# Secciones que se excluyen por completo de la correccion linguistica.
SECCIONES_EXCLUIDAS_BASE: List[str] = [
    "referencias",
    "referencias bibliograficas",
    "referencias bibliográficas",
    "bibliografia",
    "bibliografía",
    "webgrafia",
    "webgrafía",
    "anexos",
    "apendices",
    "apéndices",
]

# Nombres de estilo (prefijos, en minuscula) que indican bibliografia.
ESTILOS_BIBLIOGRAFIA = ("bibliograph", "bibliografía", "bibliografia", "referencia")


@dataclass
class PerfilFormato:
    """Formato objetivo para una clase de parrafo. ``None`` = no imponer."""

    fuente: Optional[str] = None
    tamano_pt: Optional[float] = None
    alineacion: Optional[str] = None          # left|center|right|justify
    sangria_primera_linea_cm: Optional[float] = None
    sangria_izquierda_cm: Optional[float] = None
    interlineado: Optional[float] = None       # multiplo (1.0, 1.5, 2.0)
    espacio_antes_pt: Optional[float] = None
    espacio_despues_pt: Optional[float] = None


@dataclass
class Config:
    # --- comportamiento general ---
    dry_run: bool = False
    corregir_formato: bool = True
    corregir_lenguaje: bool = True
    revisar_resumen: bool = True

    # --- limites de confianza ---
    umbral_dominancia_formato: float = 0.60   # % minimo para fijar un valor de referencia
    max_palabras_oracion: int = 45            # a partir de aqui se evalua division
    umbral_similitud_duplicados: float = 0.82

    # --- diccionarios ---
    terminos_protegidos: List[str] = field(default_factory=lambda: list(TERMINOS_PROTEGIDOS_BASE))
    nombres_propios: List[str] = field(default_factory=list)
    palabras_repetidas_validas: List[str] = field(default_factory=lambda: ["no", "si", "sí"])

    # --- secciones ---
    secciones_solo_ortografia: List[str] = field(
        default_factory=lambda: list(SECCIONES_SOLO_ORTOGRAFIA_BASE)
    )
    secciones_excluidas: List[str] = field(
        default_factory=lambda: list(SECCIONES_EXCLUIDAS_BASE)
    )

    # --- reglas desactivadas por id ---
    reglas_desactivadas: List[str] = field(default_factory=list)
    # reglas forzadas a "sugerencia" (no se aplican, solo se registran)
    reglas_solo_sugerencia: List[str] = field(default_factory=list)

    # --- motores opcionales ---
    usar_languagetool: bool = False
    languagetool_idioma: str = "es"
    usar_llm: bool = False
    llm_modelo: str = "claude-sonnet-5-5"
    llm_variable_entorno: str = "ANTHROPIC_API_KEY"
    llm_max_parrafos: int = 40

    # --- formato objetivo por clase (opcional, lo define el usuario) ---
    perfiles_formato: Dict[str, PerfilFormato] = field(default_factory=dict)

    # ------------------------------------------------------------------
    @classmethod
    def desde_archivo(cls, ruta: Optional[str]) -> "Config":
        if not ruta:
            return cls()
        p = Path(ruta)
        if not p.is_file():
            raise FileNotFoundError(f"No existe el archivo de configuracion: {ruta}")
        texto = p.read_text(encoding="utf-8")
        datos: Dict[str, Any]
        if p.suffix.lower() in (".yaml", ".yml"):
            try:
                import yaml  # type: ignore
            except ImportError as exc:  # pragma: no cover - depende del entorno
                raise RuntimeError(
                    "Para usar configuracion YAML instale PyYAML, o use un archivo .json"
                ) from exc
            datos = yaml.safe_load(texto) or {}
        else:
            datos = json.loads(texto)
        return cls.desde_dict(datos)

    @classmethod
    def desde_dict(cls, datos: Dict[str, Any]) -> "Config":
        cfg = cls()
        perfiles = datos.pop("perfiles_formato", None) or {}
        for clave, valor in datos.items():
            if not hasattr(cfg, clave):
                LOG.warning("Clave de configuracion desconocida, se ignora: %s", clave)
                continue
            setattr(cfg, clave, valor)
        for nombre, valores in perfiles.items():
            cfg.perfiles_formato[nombre] = PerfilFormato(**valores)
        # los terminos del usuario se suman a los base
        cfg.terminos_protegidos = list(
            dict.fromkeys(list(TERMINOS_PROTEGIDOS_BASE) + list(cfg.terminos_protegidos))
        )
        return cfg

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["perfiles_formato"] = {k: asdict(v) for k, v in self.perfiles_formato.items()}
        return d

    # ------------------------------------------------------------------
    def api_key_llm(self) -> Optional[str]:
        """Lee la credencial del LLM SOLO desde variables de entorno."""
        return os.environ.get(self.llm_variable_entorno)

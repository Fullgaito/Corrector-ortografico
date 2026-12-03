"""Estructuras de datos compartidas."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .docx_model import Ubicacion

APLICADO = "aplicado"
REVISION = "requiere revision"


@dataclass
class Hallazgo:
    """Un cambio propuesto o aplicado sobre el documento."""

    ubicacion: Ubicacion
    inicio: int
    fin: int
    original: str
    propuesto: str
    categoria: str
    motivo: str
    regla_id: str
    estado: str = REVISION
    contexto: str = ""

    @property
    def aplicado(self) -> bool:
        return self.estado == APLICADO

    def como_fila(self) -> dict:
        u = self.ubicacion
        return {
            "seccion": u.seccion or "(sin titulo)",
            "ambito": u.ambito,
            "ubicacion": u.como_texto(),
            "indice_parrafo": u.indice_parrafo,
            "tabla": "" if u.tabla is None else u.tabla + 1,
            "celda": "" if u.fila is None else f"{u.fila + 1},{(u.columna or 0) + 1}",
            "offset": self.inicio,
            "texto_original": self.original,
            "texto_corregido": self.propuesto,
            "categoria": self.categoria,
            "motivo": self.motivo,
            "regla": self.regla_id,
            "estado": self.estado,
            "contexto": self.contexto,
        }


@dataclass
class Limitacion:
    ambito: str
    descripcion: str


@dataclass
class Resultado:
    hallazgos: list = field(default_factory=list)
    limitaciones: list = field(default_factory=list)
    cambios_formato: list = field(default_factory=list)

    def agregar_limitacion(self, ambito: str, descripcion: str) -> None:
        if not any(l.ambito == ambito and l.descripcion == descripcion for l in self.limitaciones):
            self.limitaciones.append(Limitacion(ambito, descripcion))

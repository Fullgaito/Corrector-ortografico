"""Orquestacion: lee, protege, corrige, normaliza y reporta."""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import abstract, protect, style as style_mod
from .config import Config
from .docx_model import (ParrafoEditable, abrir_documento, guardar_documento,
                         recorrer_documento)
from .engines import MotorLanguageTool, MotorLLM
from .io_utils import ruta_disponible
from .models import APLICADO, REVISION, Hallazgo, Limitacion
from .report import escribir_informe, resumen_texto
from .rules import construir_reglas
from .formatting import normalizar_formato

LOG = logging.getLogger("corrector_tfg")

# (inicio, fin, nuevo, categoria, motivo, regla_id, automatico)
Candidato = Tuple[int, int, str, str, str, str, bool]


@dataclass
class Salida:
    docx: Optional[Path] = None
    informe: Optional[Path] = None
    resumen: Optional[Path] = None
    hallazgos: List[Hallazgo] = field(default_factory=list)
    cambios_formato: List[Dict[str, Any]] = field(default_factory=list)
    limitaciones: List[Limitacion] = field(default_factory=list)
    perfiles: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    texto_resumen: str = ""


class Corrector:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.reglas = construir_reglas(cfg)
        self.reglas_estilo = style_mod.reglas_estilo()
        self.limitaciones: List[Limitacion] = []
        self.lt: Optional[MotorLanguageTool] = None
        self.llm: Optional[MotorLLM] = None

    # ------------------------------------------------------------------
    def _limitacion(self, ambito: str, descripcion: str) -> None:
        if not any(l.ambito == ambito and l.descripcion == descripcion
                   for l in self.limitaciones):
            self.limitaciones.append(Limitacion(ambito, descripcion))

    def _preparar_motores(self) -> None:
        if self.cfg.usar_languagetool:
            self.lt = MotorLanguageTool(self.cfg.languagetool_idioma)
            if not self.lt.disponible:
                self._limitacion("LanguageTool",
                                 f"No se uso LanguageTool: {self.lt.motivo_no_disponible}")
                self.lt = None
            else:
                self._limitacion(
                    "LanguageTool",
                    "Las propuestas de LanguageTool se registran como sugerencias: su "
                    "cobertura gramatical en espanol es parcial y desconoce el contexto "
                    "academico y la terminologia del trabajo.")
        if self.cfg.usar_llm:
            self.llm = MotorLLM(self.cfg.llm_modelo, self.cfg.llm_variable_entorno)
            if not self.llm.disponible:
                self._limitacion("LLM", f"No se uso el LLM: {self.llm.motivo_no_disponible}")
                self.llm = None
            else:
                self._limitacion(
                    "LLM",
                    "Revision asistida por LLM activada por peticion explicita. Todas sus "
                    "propuestas quedan como 'requiere revision' (validacion humana).")

    # ------------------------------------------------------------------
    def procesar(self, entrada: str, carpeta_salida: str,
                 sufijo: str = "_corregido") -> Salida:
        ruta_entrada = Path(entrada).resolve()
        if not ruta_entrada.is_file():
            raise FileNotFoundError(f"No existe el archivo de entrada: {entrada}")
        if ruta_entrada.suffix.lower() != ".docx":
            raise ValueError("Solo se admiten archivos .docx (no .doc ni .pdf)")

        destino = Path(carpeta_salida).resolve()
        destino.mkdir(parents=True, exist_ok=True)
        ruta_salida = ruta_disponible(destino / f"{ruta_entrada.stem}{sufijo}.docx")

        # El original NUNCA se modifica: se trabaja sobre una copia.
        shutil.copy2(ruta_entrada, ruta_salida)
        LOG.info("Copia de trabajo: %s", ruta_salida)

        documento = abrir_documento(str(ruta_salida))
        parrafos = recorrer_documento(documento)
        LOG.info("Parrafos detectados: %d", len(parrafos))

        self._preparar_motores()
        self._limitacion(
            "Paginacion",
            "python-docx no calcula la paginacion: las ubicaciones se expresan por "
            "seccion, indice de parrafo y tabla/celda, nunca por numero de pagina.")
        if not any(p.ubicacion.ambito == "nota" for p in parrafos):
            self._limitacion("Notas", "El documento no contiene notas al pie o al final accesibles.")

        hallazgos: List[Hallazgo] = []

        # --- resumen (cruza varios parrafos): se calcula antes de editar ---
        extras: Dict[int, List[Candidato]] = {}
        if self.cfg.revisar_resumen and self.cfg.corregir_lenguaje:
            encontrados = list(abstract.revisar_resumen(
                parrafos, self.cfg.umbral_similitud_duplicados))
            if not encontrados and not abstract.parrafos_del_resumen(parrafos):
                self._limitacion(
                    "Resumen",
                    "No se identifico una seccion titulada 'Resumen'/'Abstract' con "
                    "estilo de titulo; no se ejecuto la revision especifica del resumen.")
            for p, ini, fin, nuevo, aplicable, motivo in encontrados:
                extras.setdefault(id(p), []).append(
                    (ini, fin, nuevo, "duplicacion en resumen", motivo,
                     "RES-001", bool(aplicable)))

        # --- correccion linguistica parrafo a parrafo ---
        if self.cfg.corregir_lenguaje:
            for parrafo in parrafos:
                clase = protect.clasificar_parrafo(parrafo, self.cfg)
                if clase == "excluido":
                    continue
                candidatos = self._candidatos(parrafo, clase)
                candidatos.extend(extras.get(id(parrafo), []))
                hallazgos.extend(self._resolver_y_aplicar(parrafo, candidatos))

        # --- uniformidad de formato ---
        cambios_formato: List[Dict[str, Any]] = []
        perfiles: Dict[str, Dict[str, Any]] = {}
        if self.cfg.corregir_formato:
            cambios_formato, perfiles, notas = normalizar_formato(
                parrafos, documento, self.cfg)
            for nota in notas:
                self._limitacion("Formato", nota)

        # --- guardado ---
        if self.cfg.dry_run:
            ruta_salida.unlink(missing_ok=True)
            LOG.info("Modo analisis: no se genero documento corregido.")
            ruta_docx = None
        else:
            guardar_documento(documento, str(ruta_salida))
            ruta_docx = ruta_salida

        if self.lt:
            self.lt.cerrar()

        # --- informe ---
        base = destino / f"{ruta_entrada.stem}_informe_cambios"
        ruta_informe = escribir_informe(base, hallazgos, cambios_formato,
                                        self.limitaciones, perfiles, self.cfg.dry_run)
        texto = resumen_texto(hallazgos, cambios_formato, self.limitaciones,
                              self.cfg.dry_run)
        ruta_resumen = ruta_disponible(destino / f"{ruta_entrada.stem}_resumen.txt")
        ruta_resumen.write_text(texto, encoding="utf-8")

        return Salida(ruta_docx, ruta_informe, ruta_resumen, hallazgos,
                      cambios_formato, self.limitaciones, perfiles, texto)

    # ------------------------------------------------------------------
    def _candidatos(self, parrafo: ParrafoEditable, clase: str) -> List[Candidato]:
        texto = parrafo.texto
        if not texto.strip():
            return []
        candidatos: List[Candidato] = []
        solo_ortografia = clase == "solo_ortografia"

        for regla in self.reglas:
            if solo_ortografia and regla.nivel != "ortografia":
                continue
            for ini, fin, nuevo in regla.aplicar(texto):
                auto = regla.confianza == "alta" and not regla.solo_deteccion
                candidatos.append((ini, fin, nuevo, regla.categoria, regla.motivo,
                                   regla.id, auto))

        if not solo_ortografia:
            for regla in self.reglas_estilo:
                for ini, fin, nuevo in regla.aplicar(texto):
                    auto = regla.confianza == "alta" and not regla.solo_deteccion
                    candidatos.append((ini, fin, nuevo, regla.categoria, regla.motivo,
                                       regla.id, auto))

            for ini, fin, nuevo, aplicable, motivo in style_mod.dividir_oraciones_largas(
                    texto, self.cfg.max_palabras_oracion):
                candidatos.append((ini, fin, nuevo, "oracion extensa", motivo,
                                   "EST-003", bool(aplicable)))

        # repeticiones de fragmentos (en secciones sensibles solo se sugieren)
        for ini, fin, nuevo, aplicable, motivo in abstract.detectar_repeticiones(parrafo):
            candidatos.append((ini, fin, nuevo, "repeticion de fragmento", motivo,
                               "REP-002", bool(aplicable) and not solo_ortografia))

        if self.lt:
            for ini, fin, nuevo, cat, motivo in self.lt.analizar(texto):
                candidatos.append((ini, fin, nuevo, cat, motivo, "LT", False))
        if self.llm and not solo_ortografia:
            for ini, fin, nuevo, cat, motivo in self.llm.analizar(texto):
                candidatos.append((ini, fin, nuevo, cat, motivo, "LLM", False))

        return candidatos

    # ------------------------------------------------------------------
    def _resolver_y_aplicar(self, parrafo: ParrafoEditable,
                            candidatos: List[Candidato]) -> List[Hallazgo]:
        if not candidatos:
            return []
        texto = parrafo.texto
        protegidos = protect.rangos_protegidos(texto, self.cfg)
        # Para eliminar un duplicado completo, la terminologia protegida no
        # bloquea (no se esta alterando el termino, se retira una repeticion).
        protegidos_sin_terminos = protect.rangos_protegidos(
            texto, self.cfg, incluir_terminos=False)

        validos: List[Candidato] = []
        for cand in candidatos:
            ini, fin, nuevo, cat, motivo, regla_id, auto = cand
            if auto:
                activos = (protegidos_sin_terminos
                           if (nuevo == "" and regla_id in ("REP-002", "RES-001"))
                           else protegidos)
                if protect.solapa((ini, fin), activos):
                    validos.append((ini, fin, nuevo, cat,
                                    motivo + " | no se aplica: afecta cita, cifra, "
                                             "referencia o terminologia protegida",
                                    regla_id, False))
                    continue
                if not parrafo.es_editable(ini, fin):
                    validos.append((ini, fin, nuevo, cat,
                                    motivo + " | no se aplica: el fragmento pertenece a un "
                                             "hipervinculo, campo bibliografico o control de "
                                             "contenido",
                                    regla_id, False))
                    continue
                ok, razon = protect.cambio_seguro(texto[ini:fin], nuevo)
                if not ok:
                    validos.append((ini, fin, nuevo, cat, f"{motivo} | no se aplica: {razon}",
                                    regla_id, False))
                    continue
            validos.append(cand)

        # Prioridad: primero los automaticos; sin solapamientos entre si.
        validos.sort(key=lambda c: (not c[6], c[0], -(c[1] - c[0])))
        elegidos: List[Candidato] = []
        ocupados: List[Tuple[int, int]] = []
        for cand in validos:
            if any(cand[0] < b and a < cand[1] for a, b in ocupados):
                continue
            elegidos.append(cand)
            ocupados.append((cand[0], cand[1]))

        hallazgos: List[Hallazgo] = []
        a_aplicar: List[Tuple[int, int, str]] = []
        for ini, fin, nuevo, cat, motivo, regla_id, auto in sorted(elegidos):
            original = texto[ini:fin]
            final_ini, final_fin, final_nuevo = ini, fin, nuevo
            if auto and nuevo == "":
                # Eliminacion: se absorbe el espacio sobrante contiguo.
                while final_fin < len(texto) and texto[final_fin] == " ":
                    final_fin += 1
                if final_fin >= len(texto) and final_ini > 0 and texto[final_ini - 1] == " ":
                    final_ini -= 1
            estado = REVISION
            if auto and not self.cfg.dry_run:
                a_aplicar.append((final_ini, final_fin, final_nuevo))
                estado = APLICADO
            elif auto and self.cfg.dry_run:
                estado = REVISION
                motivo = motivo + " | modo analisis: cambio no aplicado"
            hallazgos.append(Hallazgo(
                ubicacion=parrafo.ubicacion,
                inicio=ini, fin=fin,
                original=original,
                propuesto=nuevo if nuevo != "" else "(se elimina)",
                categoria=cat, motivo=motivo, regla_id=regla_id,
                estado=estado,
                contexto=_contexto(texto, ini, fin),
            ))

        resultados = parrafo.aplicar_reemplazos(a_aplicar)
        fallidos = [r for r in resultados if not r]
        if fallidos:
            LOG.warning("%d cambio(s) no pudieron aplicarse en %s",
                        len(fallidos), parrafo.ubicacion.como_texto())
            pendientes = [h for h in hallazgos if h.estado == APLICADO]
            for h, ok in zip(pendientes, resultados):
                if not ok:
                    h.estado = REVISION
                    h.motivo += " | no se pudo aplicar sobre los runs: revision manual"
        return hallazgos


def _contexto(texto: str, ini: int, fin: int, margen: int = 60) -> str:
    a = max(0, ini - margen)
    b = min(len(texto), fin + margen)
    prefijo = "..." if a > 0 else ""
    sufijo = "..." if b < len(texto) else ""
    return f"{prefijo}{texto[a:ini]}[[{texto[ini:fin]}]]{texto[fin:b]}{sufijo}"

"""Interfaz de linea de comandos."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import Config
from .corrector import Corrector


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="corrector-tfg",
        description=(
            "Revisa y corrige un trabajo de grado en espanol (.docx): ortografia, "
            "gramatica, concordancia, redaccion academica y uniformidad de formato. "
            "El archivo original NUNCA se modifica."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Ejemplos:\n"
            "  corrector-tfg tesis.docx -o salida\n"
            "  corrector-tfg tesis.docx -o salida --analizar\n"
            "  corrector-tfg tesis.docx -o salida --config config.json\n"
            "  corrector-tfg tesis.docx -o salida --sin-formato\n"
            "  corrector-tfg tesis.docx -o salida --languagetool\n"
            "  corrector-tfg tesis.docx -o salida --llm   (requiere ANTHROPIC_API_KEY)\n"
        ),
    )
    p.add_argument("entrada", help="Archivo .docx de entrada")
    p.add_argument("-o", "--salida", default="salida",
                   help="Carpeta de salida (por defecto: ./salida)")
    p.add_argument("--sufijo", default="_corregido",
                   help="Sufijo del documento corregido (por defecto: _corregido)")
    p.add_argument("--config", help="Archivo .json/.yaml con la configuracion")

    p.add_argument("--analizar", "--dry-run", dest="analizar", action="store_true",
                   help="Modo analisis: no modifica nada, solo genera el informe")
    p.add_argument("--sin-formato", action="store_true",
                   help="No uniformar el formato")
    p.add_argument("--sin-lenguaje", action="store_true",
                   help="No aplicar correccion linguistica")
    p.add_argument("--sin-resumen", action="store_true",
                   help="No ejecutar la revision especifica del resumen")

    p.add_argument("--max-palabras-oracion", type=int, default=None,
                   help="Umbral de oracion extensa (por defecto: 45)")
    p.add_argument("--terminos", nargs="*", default=None,
                   help="Terminos o nombres propios adicionales que no deben tocarse")

    p.add_argument("--languagetool", action="store_true",
                   help="Activa LanguageTool (opcional, requiere Java y el paquete "
                        "language-tool-python). Sus propuestas quedan como sugerencias.")
    p.add_argument("--llm", action="store_true",
                   help="Activa revision asistida por LLM (opt-in). La credencial se "
                        "lee de la variable de entorno ANTHROPIC_API_KEY.")
    p.add_argument("--llm-modelo", default=None, help="Modelo del LLM a usar")

    p.add_argument("-v", "--verbose", action="store_true", help="Registro detallado")
    p.add_argument("--log", help="Archivo donde volcar el registro de ejecucion")
    return p


def configurar_logging(verbose: bool, archivo: str | None) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if archivo:
        handlers.append(logging.FileHandler(archivo, encoding="utf-8"))
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    configurar_logging(args.verbose, args.log)
    log = logging.getLogger("corrector_tfg.cli")

    try:
        cfg = Config.desde_archivo(args.config)
    except Exception as exc:
        log.error("Configuracion invalida: %s", exc)
        return 2

    cfg.dry_run = args.analizar or cfg.dry_run
    if args.sin_formato:
        cfg.corregir_formato = False
    if args.sin_lenguaje:
        cfg.corregir_lenguaje = False
    if args.sin_resumen:
        cfg.revisar_resumen = False
    if args.max_palabras_oracion:
        cfg.max_palabras_oracion = args.max_palabras_oracion
    if args.terminos:
        cfg.nombres_propios = list(dict.fromkeys(cfg.nombres_propios + args.terminos))
    if args.languagetool:
        cfg.usar_languagetool = True
    if args.llm:
        cfg.usar_llm = True
        if not cfg.api_key_llm():
            log.error("Se solicito --llm pero no existe la variable de entorno %s. "
                      "Exportela antes de ejecutar; nunca escriba la clave en el codigo "
                      "ni en la configuracion.", cfg.llm_variable_entorno)
            return 2
    if args.llm_modelo:
        cfg.llm_modelo = args.llm_modelo

    try:
        salida = Corrector(cfg).procesar(args.entrada, args.salida, args.sufijo)
    except FileNotFoundError as exc:
        log.error("%s", exc)
        return 2
    except ValueError as exc:
        log.error("%s", exc)
        return 2
    except Exception as exc:  # pragma: no cover
        log.exception("Error inesperado durante el procesamiento: %s", exc)
        return 1

    print()
    print(salida.texto_resumen)
    print()
    print(f"Original intacto ....... {Path(args.entrada).resolve()}")
    if salida.docx:
        print(f"Documento corregido .... {salida.docx}")
    else:
        print("Documento corregido .... (modo analisis: no se genero)")
    print(f"Informe de cambios ..... {salida.informe}")
    print(f"Resumen ................ {salida.resumen}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

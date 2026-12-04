"""EJECUTAR EL CORRECTOR SIN ESCRIBIR COMANDOS LARGOS.

Edite los valores de la ZONA DE CONFIGURACION (abajo), guarde el archivo y
ejecute en PowerShell, desde la carpeta del proyecto:

    python ejecutar.py

No hace falta tocar nada mas abajo de la zona marcada.
"""

from __future__ import annotations

# =============================================================================
#                          ZONA DE CONFIGURACION
#          (lo unico que usted necesita editar en todo el archivo)
# =============================================================================

# -----------------------------------------------------------------------------
# 1. RUTA DEL DOCUMENTO A CORREGIR  <-- PEGUE AQUI LA RUTA DE SU ARCHIVO .docx
# -----------------------------------------------------------------------------
# Truco: en el Explorador, haga clic derecho sobre el archivo > "Copiar como
# ruta de acceso", y pegue entre las comillas. Deje la r antes de la comilla.
#
# Ejemplos validos:
#     ARCHIVO = r"C:\Users\SergioAlejandroGaita\Downloads\tesis.docx"
#     ARCHIVO = r"C:\Users\SergioAlejandroGaita\OneDrive\Tesis\trabajo final.docx"
#     ARCHIVO = r".\entrada\tesis.docx"

ARCHIVO = r"PEGUE_AQUI_LA_RUTA_DE_SU_ARCHIVO.docx"

# -----------------------------------------------------------------------------
# 2. CARPETA DONDE SE GUARDAN LOS RESULTADOS
# -----------------------------------------------------------------------------
# Se crea sola si no existe. Ahi apareceran el .docx corregido, el informe
# .xlsx y el resumen .txt.

CARPETA_SALIDA = r".\salida"

# -----------------------------------------------------------------------------
# 3. MODO DE EJECUCION
# -----------------------------------------------------------------------------
# True  = solo analiza y genera el informe, NO modifica ni crea el documento
#         corregido. Uselo en la primera pasada.
# False = genera el documento corregido (el original nunca se toca).

SOLO_ANALIZAR = True

# -----------------------------------------------------------------------------
# 4. QUE SE CORRIGE
# -----------------------------------------------------------------------------
CORREGIR_LENGUAJE = True    # ortografia, gramatica, concordancia, redaccion
CORREGIR_FORMATO = True     # fuente, tamano, alineacion, sangrias, interlineado
REVISAR_RESUMEN = True      # frases duplicadas o truncadas en el resumen

# -----------------------------------------------------------------------------
# 5. PALABRAS Y NOMBRES QUE NO SE DEBEN TOCAR NUNCA
# -----------------------------------------------------------------------------
# Autores, universidad, nombres de producto, jerga propia del trabajo.

TERMINOS_PROTEGIDOS = [
    # "Universidad Javeriana",
    # "Proyecto Aurora",
    # "Gaitan",
]

# -----------------------------------------------------------------------------
# 6. AJUSTES FINOS (opcionales)
# -----------------------------------------------------------------------------
MAX_PALABRAS_ORACION = 45   # a partir de cuantas palabras se marca una oracion larga

# Ids de reglas que NO quiere aplicar (los ve en la columna "regla" del informe).
# Ejemplo: ["EST-001", "PRE-006"]
REGLAS_DESACTIVADAS = []

# Archivo .json de configuracion avanzada. Deje None si no usa ninguno.
ARCHIVO_CONFIG = None       # p. ej. r".\mi_config.json"

# =============================================================================
#                      FIN DE LA ZONA DE CONFIGURACION
#                   (no es necesario editar nada mas abajo)
# =============================================================================

import logging
import sys
from pathlib import Path

from corrector_tfg.config import Config
from corrector_tfg.corrector import Corrector


def _validar_ruta() -> Path:
    if "PEGUE_AQUI" in ARCHIVO:
        print("\n  [!] Todavia no ha indicado el archivo a corregir.")
        print("      Abra 'ejecutar.py', busque la linea que empieza por ARCHIVO = ")
        print("      y pegue ahi la ruta de su documento .docx.\n")
        raise SystemExit(2)

    # "Copiar como ruta de acceso" de Windows incluye comillas: se limpian.
    texto = ARCHIVO.strip().strip('"').strip("'")
    ruta = Path(texto).expanduser()
    if not ruta.is_absolute():
        ruta = (Path(__file__).parent / ruta).resolve()

    if not ruta.exists():
        print(f"\n  [!] No se encontro el archivo:\n      {ruta}")
        print("\n      Revise la ruta en la variable ARCHIVO de 'ejecutar.py'.")
        print("      En el Explorador: clic derecho sobre el archivo >")
        print("      'Copiar como ruta de acceso', y pegue entre las comillas.\n")
        raise SystemExit(2)

    if ruta.suffix.lower() != ".docx":
        print(f"\n  [!] Solo se admiten archivos .docx. Recibido: {ruta.suffix}")
        print("      Si su archivo es .doc, abralo en Word y use "
              "'Guardar como' > 'Documento de Word (*.docx)'.\n")
        raise SystemExit(2)

    return ruta


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)-8s %(message)s",
    )

    ruta = _validar_ruta()

    if ARCHIVO_CONFIG:
        cfg = Config.desde_archivo(ARCHIVO_CONFIG)
    else:
        cfg = Config()

    cfg.dry_run = SOLO_ANALIZAR
    cfg.corregir_lenguaje = CORREGIR_LENGUAJE
    cfg.corregir_formato = CORREGIR_FORMATO
    cfg.revisar_resumen = REVISAR_RESUMEN
    cfg.max_palabras_oracion = MAX_PALABRAS_ORACION
    if TERMINOS_PROTEGIDOS:
        cfg.nombres_propios = list(
            dict.fromkeys(cfg.nombres_propios + list(TERMINOS_PROTEGIDOS))
        )
    if REGLAS_DESACTIVADAS:
        cfg.reglas_desactivadas = list(
            dict.fromkeys(cfg.reglas_desactivadas + list(REGLAS_DESACTIVADAS))
        )

    print()
    print(f"  Documento ....... {ruta}")
    print(f"  Salida .......... {Path(CARPETA_SALIDA).resolve()}")
    print(f"  Modo ............ {'ANALISIS (no modifica nada)' if SOLO_ANALIZAR else 'CORRECCION'}")
    print()

    salida = Corrector(cfg).procesar(str(ruta), CARPETA_SALIDA)

    print()
    print(salida.texto_resumen)
    print()
    print(f"  Original intacto ....... {ruta}")
    if salida.docx:
        print(f"  Documento corregido .... {salida.docx}")
    else:
        print("  Documento corregido .... (modo analisis: no se genero)")
        print("                           ponga SOLO_ANALIZAR = False para generarlo")
    print(f"  Informe de cambios ..... {salida.informe}")
    print(f"  Resumen ................ {salida.resumen}")
    print()
    print("  Recuerde: la salida es un borrador de apoyo. Revise el informe")
    print("  antes de dar por buena cualquier correccion.")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())

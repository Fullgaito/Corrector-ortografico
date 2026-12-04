"""Utilidades de escritura de archivos.

En Windows, Word y Excel bloquean los archivos que tienen abiertos: cualquier
intento de sobrescribirlos lanza ``PermissionError``. Como es habitual dejar el
informe abierto mientras se vuelve a ejecutar el corrector, aqui se detecta el
bloqueo ANTES de procesar y se usa un nombre alternativo con marca de tiempo.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

LOG = logging.getLogger("corrector_tfg.io")


def archivo_bloqueado(ruta: Path) -> bool:
    """True si el archivo existe y otro programa impide sobrescribirlo."""
    if not ruta.exists():
        return False
    try:
        with ruta.open("ab"):
            return False
    except OSError:
        return True


def ruta_disponible(ruta: Path) -> Path:
    """Devuelve ``ruta``, o una variante con marca de tiempo si esta bloqueada."""
    if not archivo_bloqueado(ruta):
        return ruta
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    alterna = ruta.with_name(f"{ruta.stem}_{marca}{ruta.suffix}")
    LOG.warning(
        "El archivo '%s' esta abierto en otro programa (Word/Excel) y no se "
        "puede sobrescribir. Se escribira en '%s'. Cierrelo para conservar el "
        "nombre habitual.", ruta.name, alterna.name,
    )
    return alterna

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "ejemplos"))

from generar_ejemplo import construir  # noqa: E402


@pytest.fixture()
def documento_ejemplo(tmp_path):
    return construir(tmp_path / "trabajo_ejemplo.docx")


@pytest.fixture()
def carpeta_salida(tmp_path):
    return tmp_path / "salida"

"""Comportamiento cuando el archivo de salida esta abierto en Word o Excel."""

from pathlib import Path

from corrector_tfg import io_utils
from corrector_tfg.io_utils import archivo_bloqueado, ruta_disponible


def test_archivo_inexistente_no_esta_bloqueado(tmp_path):
    assert archivo_bloqueado(tmp_path / "no_existe.xlsx") is False
    destino = tmp_path / "no_existe.xlsx"
    assert ruta_disponible(destino) == destino


def test_archivo_libre_conserva_el_nombre(tmp_path):
    ruta = tmp_path / "informe.xlsx"
    ruta.write_bytes(b"contenido")
    assert archivo_bloqueado(ruta) is False
    assert ruta_disponible(ruta) == ruta
    assert ruta.read_bytes() == b"contenido"   # la comprobacion no altera el archivo


def test_archivo_bloqueado_usa_nombre_alternativo(tmp_path, monkeypatch):
    ruta = tmp_path / "informe.xlsx"
    ruta.write_bytes(b"abierto en Excel")
    monkeypatch.setattr(io_utils, "archivo_bloqueado", lambda p: True)

    alterna = ruta_disponible(ruta)
    assert alterna != ruta
    assert alterna.parent == ruta.parent
    assert alterna.suffix == ".xlsx"
    assert alterna.stem.startswith("informe_")
    assert not alterna.exists()
    assert ruta.read_bytes() == b"abierto en Excel"   # el original no se toca


def test_informe_no_sobrescribe_archivo_bloqueado(tmp_path, monkeypatch, documento_ejemplo):
    """Una ejecucion completa no falla aunque el informe este abierto."""
    from corrector_tfg.config import Config
    from corrector_tfg.corrector import Corrector

    salida = tmp_path / "salida"
    salida.mkdir()
    ocupado = salida / f"{Path(documento_ejemplo).stem}_informe_cambios.xlsx"
    ocupado.write_bytes(b"simulacion de archivo abierto en Excel")

    monkeypatch.setattr(io_utils, "archivo_bloqueado",
                        lambda p: p.name == ocupado.name)

    resultado = Corrector(Config()).procesar(str(documento_ejemplo), str(salida))

    assert resultado.informe.is_file()
    assert resultado.informe != ocupado
    assert ocupado.read_bytes() == b"simulacion de archivo abierto en Excel"
    assert resultado.docx.is_file()

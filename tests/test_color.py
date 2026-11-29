"""Pruebas de ``Color``."""

import pytest

from app.business_logic.entidades.color import Color
from app.business_logic.errors import EntradaInvalidaError


def test_el_contrario_de_cada_color():
    assert Color.BLANCO.contrario is Color.NEGRO
    assert Color.NEGRO.contrario is Color.BLANCO


def test_letra_fen_de_cada_color():
    assert Color.BLANCO.letra_fen == "w"
    assert Color.NEGRO.letra_fen == "b"


def test_nombre_legible_en_plural():
    assert Color.BLANCO.nombre_legible == "Blancas"
    assert Color.NEGRO.nombre_legible == "Negras"


@pytest.mark.parametrize(
    "texto,esperado",
    [
        ("blanco", Color.BLANCO),
        ("blancas", Color.BLANCO),
        ("white", Color.BLANCO),
        ("w", Color.BLANCO),
        (" BLANCO ", Color.BLANCO),
        ("negro", Color.NEGRO),
        ("negras", Color.NEGRO),
        ("black", Color.NEGRO),
        ("B", Color.NEGRO),
    ],
)
def test_desde_texto_acepta_las_formas_usuales(texto, esperado):
    assert Color.desde_texto(texto) is esperado


@pytest.mark.parametrize("texto", ["rojo", "", "  ", "wblanco", None, 5])
def test_desde_texto_rechaza_lo_que_no_es_un_color(texto):
    with pytest.raises(EntradaInvalidaError):
        Color.desde_texto(texto)

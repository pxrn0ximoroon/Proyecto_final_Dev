"""Pruebas del catálogo de aperturas (árbol ECO en memoria)."""

from __future__ import annotations

import pytest

from app.business_logic.aperturas import CatalogoAperturas
from app.business_logic.entidades.apertura import Apertura
from app.business_logic.errors import ErrorDominio, NoEncontradoError

C20 = Apertura("C20", "Apertura del peón rey")
C50 = Apertura("C50", "Apertura italiana", "C20")
C51 = Apertura("C51", "Gambito Evans", "C50")
D00 = Apertura("D00", "Apertura de peón dama")


@pytest.fixture
def catalogo() -> CatalogoAperturas:
    return CatalogoAperturas([C20, C50, C51, D00])


def test_len_y_pertenencia(catalogo):
    assert len(catalogo) == 4
    assert "C50" in catalogo
    assert "c50" in catalogo  # la búsqueda normaliza
    assert "Z99" not in catalogo


def test_obtener_por_eco(catalogo):
    assert catalogo.obtener("c50") == C50
    assert catalogo.obtener("Z99") is None
    assert catalogo.obtener(123) is None  # type: ignore[arg-type]


def test_raices_ordenadas_por_eco(catalogo):
    assert catalogo.raices() == [C20, D00]


def test_hijos_ordenados_por_eco(catalogo):
    assert catalogo.hijos("C20") == [C50]
    assert catalogo.hijos("C50") == [C51]
    assert catalogo.hijos("C51") == []
    assert catalogo.hijos("D00") == []


def test_ruta_de_la_raiz_a_la_hoja(catalogo):
    assert catalogo.ruta("C51") == [C20, C50, C51]
    assert catalogo.ruta("C20") == [C20]


def test_profundidad(catalogo):
    assert catalogo.profundidad("C20") == 0
    assert catalogo.profundidad("C50") == 1
    assert catalogo.profundidad("C51") == 2


def test_todas_ordenadas(catalogo):
    assert [a.eco for a in catalogo.todas()] == ["C20", "C50", "C51", "D00"]


def test_eco_duplicado_falla():
    with pytest.raises(ErrorDominio):
        CatalogoAperturas([C20, Apertura("C20", "Otra con el mismo ECO")])


def test_padre_inexistente_falla():
    with pytest.raises(ErrorDominio):
        CatalogoAperturas([Apertura("C50", "Italiana", "C99")])


def test_ciclo_falla():
    a = Apertura("A1", "A", "A2")
    b = Apertura("A2", "B", "A1")
    with pytest.raises(ErrorDominio):
        CatalogoAperturas([a, b])


def test_solo_admite_aperturas():
    with pytest.raises(ErrorDominio):
        CatalogoAperturas([object()])  # type: ignore[list-item]


def test_ruta_de_eco_inexistente_lanza_no_encontrado(catalogo):
    with pytest.raises(NoEncontradoError):
        catalogo.ruta("Z99")


def test_hijos_de_eco_inexistente_lanza_no_encontrado(catalogo):
    with pytest.raises(NoEncontradoError):
        catalogo.hijos("Z99")


def test_catalogo_vacio():
    catalogo = CatalogoAperturas()
    assert len(catalogo) == 0
    assert catalogo.raices() == []
    assert "C50" not in catalogo

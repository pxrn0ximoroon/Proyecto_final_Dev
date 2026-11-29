"""Pruebas de ``Posicion``: geometría pura, sin reglas del ajedrez."""

import pytest

from app.business_logic.entidades.posicion import CASILLAS, Posicion
from app.business_logic.errors import EntradaInvalidaError, ErrorDominio


def p(texto: str) -> Posicion:
    """Atajo: ``p("e4")`` en vez de ``Posicion.desde_notacion("e4")``."""
    return Posicion.desde_notacion(texto)


@pytest.mark.parametrize(
    "texto,esperada",
    [
        ("a1", (0, 0)),
        ("h8", (7, 7)),
        ("e4", (4, 3)),
        (" E4 ", (4, 3)),
        ("A8", (0, 7)),
    ],
)
def test_desde_notacion(texto, esperada):
    assert p(texto) == Posicion(*esperada)


@pytest.mark.parametrize("texto", ["z9", "e", "e9", "i1", "", "4e", "e44", None, 5])
def test_desde_notacion_rechaza_texto_invalido(texto):
    with pytest.raises(EntradaInvalidaError):
        Posicion.desde_notacion(texto)


def test_notacion_es_la_inversa_de_desde_notacion_en_las_64_casillas():
    for casilla in CASILLAS:
        assert Posicion.desde_notacion(casilla.notacion) == casilla


def test_notacion_de_una_casilla():
    assert Posicion(4, 3).notacion == "e4"
    assert Posicion(0, 0).notacion == "a1"
    assert Posicion(7, 7).notacion == "h8"


def test_desplazar_dentro_del_tablero():
    assert p("e4").desplazar(0, 1) == p("e5")
    assert p("e4").desplazar(1, 0) == p("f4")
    assert p("e4").desplazar(-1, -1) == p("d3")


@pytest.mark.parametrize(
    "origen,columnas,filas",
    [
        ("a1", -1, 0),
        ("h8", 0, 1),
        ("a1", 0, -1),
        ("h1", 1, 0),
        ("e4", 0, 5),
    ],
)
def test_desplazar_fuera_del_tablero_devuelve_none(origen, columnas, filas):
    assert p(origen).desplazar(columnas, filas) is None


def test_desplazar_devuelve_la_casilla_compartida_del_catalogo():
    """No se crean objetos nuevos al desplazarse: se reutiliza el catálogo."""
    assert p("e4").desplazar(0, 1) is CASILLAS[4 * 8 + 4]


def test_las_64_casillas_tienen_hash_distinto_y_sirven_de_clave():
    assert len({hash(casilla) for casilla in CASILLAS}) == 64

    tablero = {casilla: casilla.notacion for casilla in CASILLAS}
    assert tablero[p("e4")] == "e4"


@pytest.mark.parametrize(
    "casilla,oscura",
    [
        ("a1", True),
        ("b1", False),
        ("h1", False),
        ("h8", True),
        ("d4", True),
        ("e4", False),
    ],
)
def test_casillas_oscuras(casilla, oscura):
    assert p(casilla).es_oscura is oscura


@pytest.mark.parametrize("casilla,vecinos", [("a1", 3), ("d4", 8), ("h8", 3), ("a4", 5)])
def test_vecinos_dentro_del_tablero(casilla, vecinos):
    assert len(p(casilla).vecinos()) == vecinos


@pytest.mark.parametrize("columna,fila", [(True, 0), (0, True), (8, 0), (0, -1), ("a", 0), (0, None)])
def test_posicion_fuera_de_rango_o_de_tipo_invalido(columna, fila):
    with pytest.raises(ErrorDominio):
        Posicion(columna, fila)

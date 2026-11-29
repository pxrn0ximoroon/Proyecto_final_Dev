"""Pruebas de ``Movimiento``: validación, propiedades y notación."""

from dataclasses import FrozenInstanceError

import pytest

from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.pieza import Alfil, Caballo, Dama, Peon, Rey, Torre
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import ErrorDominio, JugadaIlegalError


def p(texto: str) -> Posicion:
    return Posicion.desde_notacion(texto)


def test_origen_y_destino_no_pueden_coincidir():
    with pytest.raises(JugadaIlegalError):
        Movimiento(p("e4"), p("e4"))


@pytest.mark.parametrize("origen,destino", [("e4", 5), (None, "e4"), ("e4", None)])
def test_origen_y_destino_deben_ser_posiciones(origen, destino):
    with pytest.raises(ErrorDominio):
        Movimiento(origen, destino)


@pytest.mark.parametrize(
    "origen,destino,enroque",
    [
        ("e1", "g1", True),
        ("e1", "c1", True),
        ("e1", "f1", False),
        ("e1", "g2", False),
        ("e8", "c8", True),
    ],
)
def test_es_enroque(origen, destino, enroque):
    assert Movimiento(p(origen), p(destino)).es_enroque is enroque


@pytest.mark.parametrize(
    "origen,destino,recto",
    [("e2", "e4", True), ("a1", "a8", True), ("e2", "d3", False), ("b1", "c3", False)],
)
def test_es_avance_recto(origen, destino, recto):
    assert Movimiento(p(origen), p(destino)).es_avance_recto is recto


def test_notacion_sin_promocion():
    assert Movimiento(p("e2"), p("e4")).notacion == "e2-e4"


def test_notacion_con_promocion():
    assert Movimiento(p("e7"), p("e8"), Dama).notacion == "e7-e8=Q"
    assert Movimiento(p("e7"), p("e8"), Caballo).notacion == "e7-e8=N"


@pytest.mark.parametrize("clase", [Dama, Torre, Alfil, Caballo])
def test_las_cuatro_promociones_son_validas(clase):
    assert Movimiento(p("e7"), p("e8"), clase).promocion is clase


@pytest.mark.parametrize("clase", [Peon, Rey])
def test_no_se_puede_promocionar_a_peon_ni_a_rey(clase):
    with pytest.raises(JugadaIlegalError):
        Movimiento(p("e7"), p("e8"), clase)


def test_el_movimiento_es_inmutable():
    movimiento = Movimiento(p("e2"), p("e4"))
    with pytest.raises(FrozenInstanceError):
        movimiento.destino = p("e5")  # type: ignore[misc]


def test_igualdad_y_hash_por_valor():
    primero = Movimiento(p("e2"), p("e4"))
    segundo = Movimiento(p("e2"), p("e4"), None)
    tercero = Movimiento(p("d2"), p("d4"))

    assert primero == segundo
    assert hash(primero) == hash(segundo)
    assert len({primero, segundo, tercero}) == 2

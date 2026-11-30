"""Pruebas del motor: evaluaciÃ³n, bÃºsqueda y poda.

Se busca lo que de verdad demuestra que el motor juega: encuentra mate en 1,
toma material gratis, no muta el tablero y evalÃºa de forma simÃ©trica.
"""

from __future__ import annotations

import pytest

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import ErrorDominio
from app.business_logic.motor import MATE, Motor
from tests.apoyo import tablero_desde_fen


def pos(casilla: str) -> Posicion:
    return Posicion.desde_notacion(casilla)


# ----------------------------------------------------------------------
# EvaluaciÃ³n estÃ¡tica
# ----------------------------------------------------------------------
def test_la_posicion_inicial_vale_cero():
    tablero, _ = tablero_desde_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    motor = Motor()
    assert motor.evaluar(tablero, Color.BLANCO) == 0
    assert motor.evaluar(tablero, Color.NEGRO) == 0


def test_la_evaluacion_es_simetrica():
    motor = Motor()
    for fen in (
        "4k3/8/8/3q4/4B3/8/8/4K3 w - - 0 1",
        "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
        "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    ):
        tablero, _ = tablero_desde_fen(fen)
        assert motor.evaluar(tablero, Color.BLANCO) == -motor.evaluar(tablero, Color.NEGRO)


def test_una_dama_de_ventaja_vale_mas_de_ochocientos():
    tablero, _ = tablero_desde_fen("4k3/8/8/8/8/8/8/Q3K3 w - - 0 1")
    assert Motor().evaluar(tablero, Color.BLANCO) > 800


def test_el_material_pesa_mas_que_las_casillas():
    # Un peÃ³n extra en el centro no puede valer mÃ¡s que un peÃ³n.
    tablero, _ = tablero_desde_fen("4k3/8/8/8/3P4/8/8/4K3 w - - 0 1")
    valor = Motor().evaluar(tablero, Color.BLANCO)
    assert 100 <= valor <= 200


# ----------------------------------------------------------------------
# BÃºsqueda
# ----------------------------------------------------------------------
def test_encuentra_mate_en_uno():
    tablero, color = tablero_desde_fen("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1")
    valor, movimiento = Motor().mejor_jugada(tablero, color)

    assert movimiento == Movimiento(pos("a1"), pos("a8"))
    assert valor > MATE - 10


def test_toma_material_gratis():
    tablero, color = tablero_desde_fen("4k3/8/8/3q4/4B3/8/8/4K3 w - - 0 1")
    valor, movimiento = Motor().mejor_jugada(tablero, color)

    assert movimiento == Movimiento(pos("e4"), pos("d5"))
    assert valor > 300


def test_valor_de_jugada_distingue_la_buena_de_la_mala():
    tablero, color = tablero_desde_fen("4k3/8/8/3q4/4B3/8/8/4K3 w - - 0 1")
    motor = Motor()

    captura = motor.valor_de_jugada(tablero, Movimiento(pos("e4"), pos("d5")), color)
    tranquila = motor.valor_de_jugada(tablero, Movimiento(pos("e4"), pos("f3")), color)

    assert captura > tranquila
    assert captura > 300


def test_la_busqueda_no_muta_el_tablero():
    tablero, color = tablero_desde_fen("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4")
    clave = tablero.clave()
    Motor().mejor_jugada(tablero, color)
    assert tablero.clave() == clave


def test_sin_jugadas_legales_por_mate():
    tablero, color = tablero_desde_fen("R5k1/5ppp/8/8/8/8/8/4K3 b - - 0 1")
    valor, movimiento = Motor().mejor_jugada(tablero, color)

    assert movimiento is None
    assert valor <= -MATE + 10


def test_sin_jugadas_legales_por_ahogado():
    tablero, color = tablero_desde_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    valor, movimiento = Motor().mejor_jugada(tablero, color)

    assert movimiento is None
    assert valor == 0


# ----------------------------------------------------------------------
# ConfiguraciÃ³n
# ----------------------------------------------------------------------
@pytest.mark.parametrize("profundidad", [0, 5, -1])
def test_profundidad_invalida(profundidad):
    with pytest.raises(ErrorDominio):
        Motor(profundidad=profundidad)


def test_profundidad_invalida_en_la_llamada():
    tablero, color = tablero_desde_fen("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1")
    with pytest.raises(ErrorDominio):
        Motor().mejor_jugada(tablero, color, profundidad=0)


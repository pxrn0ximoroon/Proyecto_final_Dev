"""Pruebas del clasificador: umbrales, categorías y contrato con el motor."""

from __future__ import annotations

import pytest

from app.business_logic.clasificador import Clasificador, tipo_por_perdida
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.jugada import TipoClasificacion
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import JugadaIlegalError
from tests.apoyo import tablero_desde_fen


def pos(casilla: str) -> Posicion:
    return Posicion.desde_notacion(casilla)


# ----------------------------------------------------------------------
# Umbrales (función pura)
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    ("perdida", "esperado"),
    [
        (0, TipoClasificacion.BUENA),
        (49, TipoClasificacion.BUENA),
        (50, TipoClasificacion.IMPRECISION),
        (99, TipoClasificacion.IMPRECISION),
        (100, TipoClasificacion.ERROR),
        (299, TipoClasificacion.ERROR),
        (300, TipoClasificacion.ERROR_GRAVE),
        (1200, TipoClasificacion.ERROR_GRAVE),
    ],
)
def test_fronteras_de_los_umbrales(perdida, esperado):
    assert tipo_por_perdida(perdida) is esperado


def test_una_perdida_negativa_cuenta_como_buena():
    assert tipo_por_perdida(-10) is TipoClasificacion.BUENA


# ----------------------------------------------------------------------
# Clasificación con el motor real
# ----------------------------------------------------------------------
def test_la_mejor_jugada_es_buena():
    tablero, color = tablero_desde_fen("4k3/8/8/3q4/4B3/8/8/4K3 w - - 0 1")
    clasificacion = Clasificador().clasificar(
        tablero, Movimiento(pos("e4"), pos("d5")), color
    )

    assert clasificacion.tipo is TipoClasificacion.BUENA
    assert clasificacion.perdida == 0
    assert clasificacion.error is None
    assert clasificacion.mejor_jugada is not None


def test_regalar_una_pieza_es_error_grave():
    tablero, color = tablero_desde_fen("4k3/8/8/3q4/4B3/8/8/4K3 w - - 0 1")
    clasificacion = Clasificador().clasificar(
        tablero, Movimiento(pos("e4"), pos("f3")), color
    )

    assert clasificacion.tipo is TipoClasificacion.ERROR_GRAVE
    assert clasificacion.perdida >= 300
    assert clasificacion.error is not None
    assert clasificacion.error.tipo is TipoClasificacion.ERROR_GRAVE
    assert clasificacion.error.perdida == clasificacion.perdida
    assert clasificacion.mejor_jugada == Movimiento(pos("e4"), pos("d5"))


def test_una_jugada_ilegal_no_se_clasifica():
    tablero, color = tablero_desde_fen("4k3/8/8/3q4/4B3/8/8/4K3 w - - 0 1")
    with pytest.raises(JugadaIlegalError):
        Clasificador().clasificar(tablero, Movimiento(pos("e4"), pos("a1")), color)


# ----------------------------------------------------------------------
# Secuencias
# ----------------------------------------------------------------------
def test_analizar_una_secuencia_no_muta_el_tablero():
    tablero = Tablero.posicion_inicial()
    clave = tablero.clave()
    movimientos = [
        Movimiento(pos("e2"), pos("e4")),
        Movimiento(pos("e7"), pos("e5")),
        Movimiento(pos("g1"), pos("f3")),
    ]

    resultados = Clasificador().analizar(tablero, movimientos, Color.BLANCO)

    assert len(resultados) == 3
    assert tablero.clave() == clave

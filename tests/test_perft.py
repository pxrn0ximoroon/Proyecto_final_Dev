"""Perft: la prueba dura de las reglas.

``perft(n)`` cuenta las rutas de ``n`` jugadas legales. Si una sola regla falla
(un enroque de más, una captura al paso que no aparece, una promoción perdida,
una clavada ignorada) el número deja de coincidir. Los valores de referencia
salen de ``python-chess`` y son los mismos que validó el proyecto base.

Además del total, se comprueba que el primer nivel coincide con
``movimientos_legales``: si ``perft(1)`` está bien pero el resto no, el fallo
está en cómo se propaga el estado (derechos, al paso) al aplicar la jugada.
"""

import pytest

from apoyo import POSICIONES_DE_REFERENCIA, perft, tablero_desde_fen
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.tablero import Tablero


@pytest.mark.parametrize("nombre,fen,esperados", POSICIONES_DE_REFERENCIA)
def test_perft_coincide_con_la_referencia(nombre, fen, esperados):
    tablero, color = (Tablero.posicion_inicial(), Color.BLANCO) if fen is None else tablero_desde_fen(fen)

    for nivel, esperado in enumerate(esperados, start=1):
        obtenido = perft(tablero, color, nivel)
        assert obtenido == esperado, f"{nombre}: perft({nivel}) = {obtenido}, se esperaba {esperado}"


@pytest.mark.parametrize("nombre,fen,esperados", POSICIONES_DE_REFERENCIA)
def test_el_primer_nivel_coincide_con_movimientos_legales(nombre, fen, esperados):
    tablero, color = (Tablero.posicion_inicial(), Color.BLANCO) if fen is None else tablero_desde_fen(fen)

    assert len(tablero.movimientos_legales(color)) == esperados[0], nombre

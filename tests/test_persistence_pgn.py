"""Pruebas del exportador PGN (``app/persistence/pgn_io.py``).

Se comprueban las etiquetas obligatorias, el resultado final, el caso de una
posición inicial no estándar (``SetUp``/``FEN``), la numeración cuando empiezan
las negras y el escapado de las etiquetas.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.partida import Partida
from app.business_logic.errors import ErrorDominio
from app.persistence.pgn_io import ANCHO_MAXIMO, exportar_pgn
from tests.apoyo import tablero_desde_fen

FEN_NEGRAS = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1"
FEN_MINIMO = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"


def test_partida_sin_jugadas_incluye_etiquetas_y_resultado():
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))

    pgn = exportar_pgn(partida)

    assert '[Event "ChessLab"]' in pgn
    assert '[Site "ChessLab"]' in pgn
    assert '[Date "2026.11.30"]' in pgn
    assert '[Round "-"]' in pgn
    assert '[White "?"]' in pgn
    assert '[Black "?"]' in pgn
    assert '[Result "*"]' in pgn
    assert pgn.rstrip().endswith("*")


def test_partida_con_jugadas_numera_y_cierra_con_el_resultado():
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    partida.mover("e2", "e4")
    partida.mover("e7", "e5")

    pgn = exportar_pgn(partida)

    assert "1. e4 e5 *" in pgn


def test_resultado_de_abandono_se_escribe_en_el_pgn():
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    partida.abandonar(Color.BLANCO)

    pgn = exportar_pgn(partida)

    assert '[Result "0-1"]' in pgn
    assert pgn.rstrip().endswith("0-1")


def test_apertura_anade_eco_y_opening():
    partida = Partida(
        fecha=datetime(2026, 11, 30, 10, 0),
        apertura=Apertura("C50", "Apertura italiana"),
    )

    pgn = exportar_pgn(partida)

    assert '[ECO "C50"]' in pgn
    assert '[Opening "Apertura italiana"]' in pgn


def test_posicion_inicial_no_estandar_anade_setup_y_fen():
    tablero, _ = tablero_desde_fen(FEN_MINIMO)
    partida = Partida(tablero=tablero, fecha=datetime(2026, 11, 30, 10, 0))

    pgn = exportar_pgn(partida)

    assert '[SetUp "1"]' in pgn
    assert f'[FEN "{FEN_MINIMO}"]' in pgn


def test_si_empiezan_las_negras_se_usa_la_numeracion_con_puntos():
    tablero, turno = tablero_desde_fen(FEN_NEGRAS)
    partida = Partida(
        tablero=tablero,
        turno=turno,
        fecha=datetime(2026, 11, 30, 10, 0),
    )
    partida.mover("e7", "e5")

    pgn = exportar_pgn(partida)

    assert "1... e5 *" in pgn


def test_escapa_comillas_en_las_etiquetas():
    partida = Partida(
        fecha=datetime(2026, 11, 30, 10, 0),
        apertura=Apertura("C50", 'Italiana "clásica"'),
    )

    pgn = exportar_pgn(partida)

    assert '[Opening "Italiana \\"clásica\\""]' in pgn


def test_las_lineas_no_superan_el_ancho_maximo():
    from app.business_logic.entidades.jugada import Jugada
    from app.business_logic.entidades.movimiento import Movimiento
    from app.business_logic.entidades.posicion import Posicion

    movimiento = Movimiento(
        Posicion.desde_notacion("g1"), Posicion.desde_notacion("f3")
    )
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    partida.jugadas = [
        Jugada(numero, Color.BLANCO, movimiento, "Nf3")
        for numero in range(1, 31)
    ]

    lineas = exportar_pgn(partida).splitlines()

    assert max(len(linea) for linea in lineas) <= ANCHO_MAXIMO


def test_solo_admite_partidas():
    with pytest.raises(ErrorDominio):
        exportar_pgn("no es una partida")  # type: ignore[arg-type]

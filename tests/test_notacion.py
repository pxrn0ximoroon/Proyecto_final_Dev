"""Pruebas de la notación SAN (``entidades/notacion.py``).

Se cubren las cinco cosas que se olvidan al escribir SAN: captura, captura al
paso, promoción, enroque y desambiguación; más los sufijos de jaque y mate.
"""

from __future__ import annotations

from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.notacion import a_san
from app.business_logic.entidades.pieza import Caballo, Dama
from app.business_logic.entidades.posicion import Posicion
from tests.apoyo import tablero_desde_fen


def jugada(tablero, origen: str, destino: str, promocion=None) -> str:
    """SAN de un movimiento sobre un tablero ya cargado."""
    movimiento = Movimiento(
        Posicion.desde_notacion(origen),
        Posicion.desde_notacion(destino),
        promocion,
    )
    return a_san(tablero, movimiento)


def test_avance_de_peon():
    tablero, _ = tablero_desde_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    assert jugada(tablero, "e2", "e4") == "e4"


def test_salto_de_caballo_lleva_su_letra():
    tablero, _ = tablero_desde_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    assert jugada(tablero, "g1", "f3") == "Nf3"


def test_captura_de_peon_lleva_la_columna_de_origen():
    tablero, _ = tablero_desde_fen("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1")
    assert jugada(tablero, "e4", "d5") == "exd5"


def test_captura_al_paso_se_escribe_como_captura_normal():
    tablero, _ = tablero_desde_fen("8/8/8/3pP3/8/8/8/4K2k w - d6 0 1")
    assert jugada(tablero, "e5", "d6") == "exd6"


def test_promocion():
    tablero, _ = tablero_desde_fen("8/4P3/8/8/8/8/8/4K2k w - - 0 1")
    assert jugada(tablero, "e7", "e8", Dama) == "e8=Q"


def test_promocion_con_captura():
    tablero, _ = tablero_desde_fen("3n2k1/4P3/8/8/8/8/8/4K3 w - - 0 1")
    assert jugada(tablero, "e7", "d8", Caballo) == "exd8=N"


def test_enroque_corto_y_largo():
    tablero, _ = tablero_desde_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    assert jugada(tablero, "e1", "g1") == "O-O"
    assert jugada(tablero, "e1", "c1") == "O-O-O"


def test_desambiguacion_por_columna():
    tablero, _ = tablero_desde_fen("4k3/8/8/8/8/5N2/8/1N2K3 w - - 0 1")
    assert jugada(tablero, "b1", "d2") == "Nbd2"
    assert jugada(tablero, "f3", "d2") == "Nfd2"


def test_desambiguacion_por_fila():
    tablero, _ = tablero_desde_fen("4k3/8/8/8/8/R7/8/R3K3 w - - 0 1")
    assert jugada(tablero, "a1", "a2") == "R1a2"
    assert jugada(tablero, "a3", "a2") == "R3a2"


def test_desambiguacion_por_columna_y_fila():
    tablero, _ = tablero_desde_fen("6k1/8/8/8/4Q2Q/8/8/K6Q w - - 0 1")
    assert jugada(tablero, "h4", "e1") == "Qh4e1"


def test_sufijo_de_jaque():
    tablero, _ = tablero_desde_fen("4k3/8/8/8/8/8/8/4K2R w - - 0 1")
    assert jugada(tablero, "h1", "h8") == "Rh8+"


def test_sufijo_de_jaque_mate():
    # Mate del loco: 1.f3 e5 2.g4 Qh4#.
    tablero, _ = tablero_desde_fen("rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2")
    assert jugada(tablero, "d8", "h4") == "Qh4#"


def test_alfil_lleva_su_letra():
    tablero, _ = tablero_desde_fen("4k3/8/8/8/8/8/8/2B1K3 w - - 0 1")
    assert jugada(tablero, "c1", "g5") == "Bg5"

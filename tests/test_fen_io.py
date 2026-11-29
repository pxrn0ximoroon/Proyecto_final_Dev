"""Pruebas de lectura y escritura de FEN (``app/persistence/fen_io.py``).

Se usan posiciones conocidas (inicial, Kiwipete, al paso y enroque) y se
comprueba el ida y vuelta: FEN -> Tablero -> FEN -> Tablero. También se cubren
los casos malformados, que deben terminar siempre en ``FenInvalidoError``.
"""

import pytest

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.pieza import Peon
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import FenInvalidoError
from app.persistence.fen_io import escribir_fen, leer_fen


def p(texto: str) -> Posicion:
    return Posicion.desde_notacion(texto)


def test_la_posicion_inicial_va_y_vuelve():
    tablero = Tablero.posicion_inicial()
    texto = escribir_fen(tablero, Color.BLANCO)

    leido, turno = leer_fen(texto)

    assert turno is Color.BLANCO
    assert len(leido) == 32
    assert leido.clave() == tablero.clave()
    assert texto == "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def test_kiwipete_va_y_vuelve_con_derechos_y_turno():
    fen = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"

    tablero, turno = leer_fen(fen)
    texto = escribir_fen(tablero, turno)

    releido, turno_releido = leer_fen(texto)
    assert turno is Color.BLANCO
    assert turno_releido is Color.BLANCO
    assert releido.clave() == tablero.clave()
    assert releido.derechos_enroque == {"K", "Q", "k", "q"}


def test_acepta_fen_de_cuatro_campos():
    tablero, turno = leer_fen("4k3/8/8/8/8/8/8/4K3 w - -")

    assert turno is Color.BLANCO
    assert len(tablero) == 2


def test_lee_y_escribe_la_casilla_al_paso():
    fen = "8/8/8/3pP3/8/8/8/4K2k w - d6 0 1"

    tablero, turno = leer_fen(fen)

    assert Movimiento(p("e5"), p("d6")) in tablero.movimientos_legales(Color.BLANCO)
    assert " d6 " in escribir_fen(tablero, turno)


def test_escribe_al_paso_despues_de_un_avance_doble():
    tablero = Tablero.posicion_inicial()
    tablero.aplicar(Movimiento(p("e2"), p("e4")))

    texto = escribir_fen(tablero, Color.NEGRO)

    assert " b KQkq e3 0 1" in texto
    leido, turno = leer_fen(texto)
    assert turno is Color.NEGRO
    assert leido.ultima_jugada == Movimiento(p("e2"), p("e4"))


def test_ordena_los_derechos_de_enroque():
    tablero, turno = leer_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")

    texto = escribir_fen(tablero, turno)

    assert " w KQkq " in texto


def test_escribir_fen_rechaza_un_turno_que_no_corresponde():
    tablero = Tablero.posicion_inicial()
    tablero.aplicar(Movimiento(p("e2"), p("e4")))

    with pytest.raises(FenInvalidoError):
        escribir_fen(tablero, Color.BLANCO)


def test_conserva_los_contadores_si_se_indican():
    tablero = Tablero.posicion_inicial()

    texto = escribir_fen(tablero, Color.BLANCO, medio_movimientos=5, numero_jugada=12)

    assert texto.endswith(" 5 12")


def test_escribir_un_tablero_sin_reyes_falla():
    tablero = Tablero()
    tablero.colocar(Peon(Color.BLANCO, p("e4")))

    with pytest.raises(FenInvalidoError):
        escribir_fen(tablero, Color.BLANCO)


@pytest.mark.parametrize(
    "fen",
    [
        "8/8/8/8/8/8/8 w - - 0 1",  # 7 filas
        "8/8/8/8/8/8/8/8/8 w - - 0 1",  # 9 filas
        "4k3/8/8/8/8/8/8/4K3 x - - 0 1",  # turno inválido
        "4k3/8/8/8/8/8/8/4K3 w K - 0 1",  # derecho sin torre
        "4k3/8/8/8/8/8/8/8 w - - 0 1",  # falta un rey
        "4k3/8/8/8/8/8/8/P3K3 w - - 0 1",  # peón en la primera fila
        "4k3/8/8/8/8/8/8/4K3 w - e3 0 1",  # al paso en fila incorrecta
        "4k3/8/8/8/8/8/8/4K3 w - - -1 1",  # medio movimiento negativo
        "4k3/8/8/8/8/8/8/4K3 w - - 0 0",  # número de jugada cero
        "4k3/8/8/8/8/8/8/4K3 w - - 0 1 extra",  # demasiados campos
    ],
)
def test_fen_invalido(fen):
    with pytest.raises(FenInvalidoError):
        leer_fen(fen)


def test_rechaza_posicion_donde_el_que_no_mueve_esta_en_jaque():
    # Blancas mueven, pero el rey negro de e8 está amenazado por la torre e2:
    # los negros acaban de mover y dejaron su rey en jaque.
    with pytest.raises(FenInvalidoError):
        leer_fen("4k3/8/8/8/8/8/4R3/4K3 w - - 0 1")


def test_rechaza_texto_que_no_es_fen():
    with pytest.raises(FenInvalidoError):
        leer_fen("esto no es un FEN")

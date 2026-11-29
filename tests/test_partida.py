"""Pruebas de ``Partida``: turno, historial, finales y deshacer."""

from __future__ import annotations

from datetime import datetime

import pytest

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.partida import EstadoPartida, Partida
from app.business_logic.entidades.pieza import Caballo, Dama, Peon
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import (
    EntradaInvalidaError,
    JugadaIlegalError,
    PartidaTerminadaError,
)
from tests.apoyo import tablero_desde_fen


def pos(casilla: str) -> Posicion:
    return Posicion.desde_notacion(casilla)


def partida_desde(fen: str) -> Partida:
    tablero, color = tablero_desde_fen(fen)
    return Partida(tablero=tablero, turno=color)


# ----------------------------------------------------------------------
# Estado inicial
# ----------------------------------------------------------------------
def test_partida_nueva():
    partida = Partida()
    assert partida.turno is Color.BLANCO
    assert partida.estado is EstadoPartida.EN_CURSO
    assert partida.resultado == "*"
    assert partida.jugadas == []
    assert partida.esta_terminada is False
    assert partida.ultima_jugada is None
    assert partida.ganador is None


def test_la_fecha_y_el_id_se_pueden_inyectar():
    fecha = datetime(2026, 12, 2, 10, 30)
    partida = Partida(fecha=fecha, partida_id=7)
    assert partida.fecha == fecha
    assert partida.id == 7


def test_movimientos_disponibles_al_inicio():
    assert len(Partida().movimientos_disponibles()) == 20


# ----------------------------------------------------------------------
# Mover y anotar
# ----------------------------------------------------------------------
def test_mover_anota_san_numero_y_color():
    partida = Partida()
    jugada = partida.mover("e2", "e4")

    assert jugada.san == "e4"
    assert jugada.numero == 1
    assert jugada.color is Color.BLANCO
    assert partida.ultima_jugada is jugada
    assert partida.turno is Color.NEGRO
    assert isinstance(partida.tablero.obtener(pos("e4")), Peon)
    assert partida.tablero.obtener(pos("e2")) is None


def test_las_dos_jugadas_de_un_turno_llevan_el_mismo_numero():
    partida = Partida()
    blanca = partida.mover("e2", "e4")
    negra = partida.mover("e7", "e5")
    tercera = partida.mover("g1", "f3")

    assert blanca.numero == negra.numero == 1
    assert tercera.numero == 2
    assert negra.color is Color.NEGRO


def test_mover_acepta_posiciones_ademas_de_texto():
    partida = Partida()
    jugada = partida.mover(pos("e2"), pos("e4"))
    assert jugada.san == "e4"


def test_jugada_ilegal_no_toca_la_partida():
    partida = Partida()
    with pytest.raises(JugadaIlegalError):
        partida.mover("e2", "e5")

    assert partida.jugadas == []
    assert partida.turno is Color.BLANCO
    assert isinstance(partida.tablero.obtener(pos("e2")), Peon)


def test_no_se_puede_mover_fuera_de_turno():
    partida = Partida()
    partida.mover("e2", "e4")
    with pytest.raises(JugadaIlegalError):
        partida.mover("d2", "d4")


def test_casilla_invalida():
    with pytest.raises(EntradaInvalidaError):
        Partida().mover("z9", "e4")


# ----------------------------------------------------------------------
# Promoción
# ----------------------------------------------------------------------
def test_promocion_por_defecto_es_dama():
    partida = partida_desde("8/4P3/8/8/8/8/8/4K2k w - - 0 1")
    jugada = partida.mover("e7", "e8")

    assert jugada.movimiento.promocion is Dama
    assert isinstance(partida.tablero.obtener(pos("e8")), Dama)
    assert jugada.san == "e8=Q"


def test_promocion_explicita_por_letra():
    partida = partida_desde("8/4P3/8/8/8/8/8/4K2k w - - 0 1")
    jugada = partida.mover("e7", "e8", "n")

    assert jugada.movimiento.promocion is Caballo
    assert isinstance(partida.tablero.obtener(pos("e8")), Caballo)
    assert jugada.san == "e8=N"


def test_promocion_invalida():
    partida = partida_desde("8/4P3/8/8/8/8/8/4K2k w - - 0 1")
    with pytest.raises(EntradaInvalidaError):
        partida.mover("e7", "e8", "k")


# ----------------------------------------------------------------------
# Finales
# ----------------------------------------------------------------------
def test_mate_del_loco():
    partida = Partida()
    partida.mover("f2", "f3")
    partida.mover("e7", "e5")
    partida.mover("g2", "g4")
    ultima = partida.mover("d8", "h4")

    assert ultima.san == "Qh4#"
    assert partida.estado is EstadoPartida.JAQUE_MATE
    assert partida.ganador is Color.NEGRO
    assert partida.resultado == "0-1"
    assert partida.esta_terminada is True


def test_no_se_juega_despues_del_mate():
    partida = Partida()
    for origen, destino in [("f2", "f3"), ("e7", "e5"), ("g2", "g4"), ("d8", "h4")]:
        partida.mover(origen, destino)

    with pytest.raises(PartidaTerminadaError):
        partida.mover("e2", "e4")


def test_ahogado():
    partida = partida_desde("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")

    assert partida.estado is EstadoPartida.AHOGADO
    assert partida.resultado == "1/2-1/2"
    assert partida.ganador is None


def test_tablas_por_rey_solo():
    assert partida_desde("8/8/8/8/8/8/8/K6k w - - 0 1").estado is EstadoPartida.TABLAS


def test_tablas_por_rey_y_alfil():
    assert partida_desde("8/8/8/8/8/8/8/KB5k w - - 0 1").estado is EstadoPartida.TABLAS


def test_rey_y_caballo_contra_rey_y_caballo_no_son_tablas_automaticas():
    partida = partida_desde("8/8/8/8/8/8/8/KN4nk w - - 0 1")
    assert partida.estado is EstadoPartida.EN_CURSO


def test_alfiles_del_mismo_color_son_tablas():
    assert partida_desde("8/8/8/8/8/8/8/KB3b1k w - - 0 1").estado is EstadoPartida.TABLAS


def test_alfiles_de_distinto_color_no_son_tablas():
    assert partida_desde("8/8/8/8/8/8/8/KB4bk w - - 0 1").estado is EstadoPartida.EN_CURSO


def test_repeticion_triple():
    partida = Partida()
    ida_y_vuelta = [("g1", "f3"), ("g8", "f6"), ("f3", "g1"), ("f6", "g8")]
    for origen, destino in ida_y_vuelta + ida_y_vuelta:
        partida.mover(origen, destino)

    assert partida.estado is EstadoPartida.TABLAS
    assert partida.resultado == "1/2-1/2"


# ----------------------------------------------------------------------
# Deshacer
# ----------------------------------------------------------------------
def test_deshacer_restaura_tablero_y_turno():
    partida = Partida()
    partida.mover("e2", "e4")

    movimiento = partida.deshacer()

    assert movimiento == Movimiento(pos("e2"), pos("e4"))
    assert partida.jugadas == []
    assert partida.turno is Color.BLANCO
    assert isinstance(partida.tablero.obtener(pos("e2")), Peon)
    assert partida.tablero.obtener(pos("e4")) is None
    assert partida.estado is EstadoPartida.EN_CURSO


def test_deshacer_sin_jugadas():
    assert Partida().deshacer() is None


def test_deshacer_reabre_una_partida_terminada():
    partida = Partida()
    for origen, destino in [("f2", "f3"), ("e7", "e5"), ("g2", "g4"), ("d8", "h4")]:
        partida.mover(origen, destino)

    partida.deshacer()

    assert partida.estado is EstadoPartida.EN_CURSO
    assert partida.ganador is None
    assert partida.resultado == "*"
    assert partida.turno is Color.NEGRO


def test_deshacer_recalcula_las_repeticiones():
    partida = Partida()
    ida_y_vuelta = [("g1", "f3"), ("g8", "f6"), ("f3", "g1"), ("f6", "g8")]
    for origen, destino in ida_y_vuelta + ida_y_vuelta:
        partida.mover(origen, destino)
    assert partida.estado is EstadoPartida.TABLAS

    partida.deshacer()

    assert partida.estado is EstadoPartida.EN_CURSO


# ----------------------------------------------------------------------
# Abandono
# ----------------------------------------------------------------------
def test_abandona_quien_tiene_el_turno():
    partida = Partida()
    partida.mover("e2", "e4")
    partida.abandonar()

    assert partida.estado is EstadoPartida.ABANDONO
    assert partida.ganador is Color.BLANCO
    assert partida.resultado == "1-0"


def test_abandono_de_un_color_concreto():
    partida = Partida()
    partida.abandonar(Color.BLANCO)

    assert partida.ganador is Color.NEGRO
    assert partida.resultado == "0-1"


def test_no_se_abandona_una_partida_terminada():
    partida = Partida()
    for origen, destino in [("f2", "f3"), ("e7", "e5"), ("g2", "g4"), ("d8", "h4")]:
        partida.mover(origen, destino)

    with pytest.raises(PartidaTerminadaError):
        partida.abandonar()


def test_str_de_la_partida():
    assert "Partida nueva" in str(Partida())

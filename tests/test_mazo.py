"""Pruebas del mazo: qué toca repasar y cómo se reprograma."""

from __future__ import annotations

from datetime import date, timedelta

from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.mazo import Mazo

HOY = date(2026, 11, 30)
FEN = "8/8/8/8/8/8/8/K6k w - - 0 1"
MEJOR = Movimiento(Posicion.desde_notacion("e2"), Posicion.desde_notacion("e4"))


def ejercicio(dias: int, indice: int = 0) -> Ejercicio:
    """Ejercicio cuya revisión cae ``dias`` después de HOY (negativo = atrasado)."""
    return Ejercicio(
        fen=FEN,
        mejor_jugada=MEJOR,
        indice_intervalo=indice,
        proxima_revision=HOY + timedelta(days=dias),
    )


def test_pendientes_filtra_por_fecha():
    atrasado = ejercicio(-2)
    hoy = ejercicio(0)
    manana = ejercicio(1)
    mazo = Mazo([manana, hoy, atrasado])

    assert mazo.pendientes(HOY) == [atrasado, hoy]


def test_pendientes_ordena_lo_mas_atrasado_primero():
    hace_tres = ejercicio(-3, indice=3)
    ayer = ejercicio(-1, indice=0)
    mazo = Mazo([ayer, hace_tres])

    assert mazo.pendientes(HOY) == [hace_tres, ayer]


def test_mazo_vacio():
    assert Mazo().pendientes(HOY) == []
    assert len(Mazo()) == 0


def test_agregar_y_tamano():
    mazo = Mazo()
    mazo.agregar(ejercicio(0))
    mazo.agregar(ejercicio(5))

    assert len(mazo) == 2
    assert len(mazo.ejercicios) == 2


def test_la_propiedad_ejercicios_es_una_copia():
    mazo = Mazo([ejercicio(0)])
    copia = mazo.ejercicios
    copia.clear()

    assert len(mazo) == 1


def test_responder_bien_reprograma_y_sale_de_pendientes():
    ejercicio_hoy = ejercicio(0)
    mazo = Mazo([ejercicio_hoy])

    intervalo = mazo.responder(ejercicio_hoy, acierto=True, hoy=HOY)

    assert intervalo == 3
    assert mazo.pendientes(HOY) == []
    assert ejercicio_hoy in mazo.pendientes(HOY + timedelta(days=3))


def test_responder_mal_vuelve_a_manana():
    ejercicio_hoy = ejercicio(0, indice=2)
    mazo = Mazo([ejercicio_hoy])

    intervalo = mazo.responder(ejercicio_hoy, acierto=False, hoy=HOY)

    assert intervalo == 1
    assert mazo.pendientes(HOY) == []
    assert ejercicio_hoy in mazo.pendientes(HOY + timedelta(days=1))

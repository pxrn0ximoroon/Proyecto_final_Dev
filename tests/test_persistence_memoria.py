"""Pruebas de ``MemoriaStorage``: el adaptador de desarrollo.

No duplica las pruebas de SQLite (esas viven en ``test_persistence_*.py``):
comprueba el contrato que comparten todos los ``BaseStorage``, porque la
interfaz y ``main.py`` dependen de él.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.partida import EstadoPartida, Partida
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import NoEncontradoError
from app.persistence.memoria import MemoriaStorage

HOY = date(2026, 11, 30)


def _ejercicio(proxima: date, indice: int = 0) -> Ejercicio:
    return Ejercicio(
        fen="4k3/8/8/8/8/8/4P3/4K3 w - - 0 1",
        mejor_jugada=Movimiento(
            Posicion.desde_notacion("e2"),
            Posicion.desde_notacion("e4"),
        ),
        indice_intervalo=indice,
        proxima_revision=proxima,
    )


def test_guardar_partida_inserta_y_asigna_id():
    storage = MemoriaStorage()
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))

    identificador = storage.guardar_partida(partida)

    assert identificador == 1
    assert partida.id == 1
    assert storage.obtener_partida(1).id == 1


def test_guardar_partida_con_id_inexistente_lanza():
    storage = MemoriaStorage()
    partida = Partida(partida_id=99, fecha=datetime(2026, 11, 30, 10, 0))

    with pytest.raises(NoEncontradoError):
        storage.guardar_partida(partida)


def test_obtener_partida_inexistente_lanza():
    storage = MemoriaStorage()

    with pytest.raises(NoEncontradoError):
        storage.obtener_partida(7)


def test_guardar_partida_actualiza_la_existente():
    storage = MemoriaStorage()
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    storage.guardar_partida(partida)
    partida.mover("e2", "e4")

    storage.guardar_partida(partida)

    assert len(storage.obtener_partida(partida.id).jugadas) == 1


def test_las_copias_son_profundas():
    storage = MemoriaStorage()
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    storage.guardar_partida(partida)

    partida.abandonar()

    assert storage.obtener_partida(partida.id).estado is EstadoPartida.EN_CURSO


def test_listar_partidas_de_la_mas_reciente_a_la_mas_antigua():
    storage = MemoriaStorage()
    antigua = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    reciente = Partida(fecha=datetime(2026, 11, 30, 12, 0))
    storage.guardar_partida(antigua)
    storage.guardar_partida(reciente)

    assert [p.id for p in storage.listar_partidas()] == [2, 1]


def test_eliminar_partida_devuelve_si_existia():
    storage = MemoriaStorage()
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    storage.guardar_partida(partida)

    assert storage.eliminar_partida(partida.id) is True
    assert storage.eliminar_partida(partida.id) is False


def test_ejercicios_upsert_y_pendientes_ordenados():
    storage = MemoriaStorage()
    atrasado = _ejercicio(HOY - timedelta(days=1), indice=2)
    menos_repasado = _ejercicio(HOY - timedelta(days=1), indice=0)
    futuro = _ejercicio(HOY + timedelta(days=1))
    storage.guardar_ejercicio(atrasado)
    storage.guardar_ejercicio(menos_repasado)
    storage.guardar_ejercicio(futuro)

    pendientes = storage.listar_ejercicios_pendientes(HOY)

    assert [e.id for e in pendientes] == [menos_repasado.id, atrasado.id]
    assert len(storage.listar_ejercicios()) == 3


def test_guardar_ejercicio_con_id_inexistente_lanza():
    storage = MemoriaStorage()
    ejercicio = _ejercicio(HOY)
    ejercicio.id = 42

    with pytest.raises(NoEncontradoError):
        storage.guardar_ejercicio(ejercicio)


def test_obtener_ejercicio_inexistente_lanza():
    storage = MemoriaStorage()

    with pytest.raises(NoEncontradoError):
        storage.obtener_ejercicio(42)


def test_catalogo_sembrado_y_consulta_por_eco():
    storage = MemoriaStorage()

    assert len(storage.listar_aperturas()) == 26
    assert storage.obtener_apertura("c50").nombre == "Apertura italiana"
    assert storage.obtener_apertura("Z99") is None

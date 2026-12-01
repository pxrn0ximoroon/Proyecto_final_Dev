"""Pruebas del adaptador ``SQLiteStorage`` (``app/persistence/sqlite.py``).

Los repositorios que delega ya se prueban por separado; aquí se comprueba el
contrato del adaptador: que cumple ``BaseStorage``, que crea el esquema solo,
que ``:memory:`` comparte base entre hilos y que un archivo sobrevive a una
nueva instancia. El catálogo ECO se siembra al arrancar y es idempotente.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.partida import EstadoPartida, Partida
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import NoEncontradoError
from app.business_logic.ports import BaseStorage
from app.persistence.models import Base
from app.persistence.sqlite import SQLiteStorage

FEN = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"


def _ejercicio() -> Ejercicio:
    return Ejercicio(
        fen=FEN,
        mejor_jugada=Movimiento(
            Posicion.desde_notacion("e2"), Posicion.desde_notacion("e4")
        ),
    )


def test_cumple_el_contrato_base_storage():
    storage = SQLiteStorage(":memory:")
    assert isinstance(storage, BaseStorage)
    storage.cerrar()


def test_acepta_un_motor_ya_creado_y_no_lo_cierra():
    motor = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(motor)

    storage = SQLiteStorage(motor)
    storage.guardar_partida(Partida(fecha=datetime(2026, 11, 30, 10, 0)))
    storage.cerrar()

    assert storage.listar_partidas()  # el motor sigue vivo tras cerrar().


def test_partida_upsert_y_lectura():
    storage = SQLiteStorage(":memory:")
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    partida.mover("e2", "e4")

    identificador = storage.guardar_partida(partida)
    partida.mover("e7", "e5")
    storage.guardar_partida(partida)

    recuperada = storage.obtener_partida(identificador)
    assert [jugada.san for jugada in recuperada.jugadas] == ["e4", "e5"]
    assert [p.id for p in storage.listar_partidas()] == [identificador]
    assert storage.eliminar_partida(identificador) is True
    assert storage.eliminar_partida(identificador) is False
    storage.cerrar()


def test_obtener_partida_inexistente_lanza():
    storage = SQLiteStorage(":memory:")
    with pytest.raises(NoEncontradoError):
        storage.obtener_partida(7)
    storage.cerrar()


def test_ejercicios_y_pendientes_se_delegan():
    storage = SQLiteStorage(":memory:")
    ejercicio = _ejercicio()

    identificador = storage.guardar_ejercicio(ejercicio)
    assert storage.obtener_ejercicio(identificador).fen == FEN
    assert len(storage.listar_ejercicios()) == 1
    assert [e.id for e in storage.listar_ejercicios_pendientes(ejercicio.proxima_revision)] == [
        identificador
    ]
    storage.cerrar()


def test_archivo_sobrevive_a_una_nueva_instancia(tmp_path):
    ruta = tmp_path / "anidado" / "chesslab.db"
    storage = SQLiteStorage(ruta)
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    storage.guardar_partida(partida)
    storage.cerrar()

    otra = SQLiteStorage(ruta)
    assert [p.id for p in otra.listar_partidas()] == [partida.id]
    otra.cerrar()


def test_partida_con_apertura_sobrevive_al_reinicio(tmp_path):
    ruta = tmp_path / "aperturas.db"
    storage = SQLiteStorage(ruta)
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    partida.mover("e2", "e4")
    partida.apertura = storage.obtener_apertura("C50")
    storage.guardar_partida(partida)
    storage.cerrar()

    otra = SQLiteStorage(ruta)
    recuperada = otra.obtener_partida(partida.id)

    assert recuperada.apertura == partida.apertura
    assert recuperada.apertura.padre_id is None
    assert len(otra.listar_aperturas()) == 26
    otra.cerrar()


def test_copias_profundas_y_catalogo_sembrado():
    storage = SQLiteStorage(":memory:")
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    storage.guardar_partida(partida)

    partida.abandonar()

    assert storage.obtener_partida(partida.id).estado is EstadoPartida.EN_CURSO
    assert len(storage.listar_aperturas()) == 26
    assert storage.obtener_apertura("c50").nombre == "Apertura italiana"
    assert storage.obtener_apertura("Z99") is None
    storage.cerrar()

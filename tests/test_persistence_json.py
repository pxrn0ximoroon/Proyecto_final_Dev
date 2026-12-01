"""Pruebas del adaptador ``JsonStorage`` (``app/persistence/json_store.py``).

Se comprueba el contrato completo de ``BaseStorage`` sobre un archivo real en
``tmp_path``: ids, upsert, copias profundas, orden de listados, pendientes y
errores de dominio. La parte específica es la reconstrucción: una partida se
vuelve a jugar desde su FEN inicial y se le restauran SAN, evaluación, error y
estado final.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.jugada import ErrorJugada, TipoClasificacion
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.partida import EstadoPartida, Partida
from app.business_logic.entidades.pieza import Dama
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import ErrorDominio, NoEncontradoError
from app.business_logic.ports import BaseStorage
from app.persistence.json_store import JsonStorage

FEN = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"
HOY = date(2026, 11, 30)


def _ejercicio(proxima: date, indice: int = 0) -> Ejercicio:
    return Ejercicio(
        fen=FEN,
        mejor_jugada=Movimiento(
            Posicion.desde_notacion("e2"), Posicion.desde_notacion("e4")
        ),
        indice_intervalo=indice,
        proxima_revision=proxima,
    )


def test_cumple_el_contrato_base_storage(tmp_path):
    assert isinstance(JsonStorage(tmp_path / "chesslab.json"), BaseStorage)


def test_archivo_inexistente_empieza_vacio(tmp_path):
    ruta = tmp_path / "no" / "chesslab.json"
    storage = JsonStorage(ruta)

    assert storage.listar_partidas() == []
    assert storage.listar_ejercicios() == []
    assert not ruta.exists()  # no se escribe hasta el primer guardado.


def test_partida_upsert_y_reconstruccion_completa(tmp_path):
    storage = JsonStorage(tmp_path / "chesslab.json")
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    partida.mover("e2", "e4")
    partida.jugadas[0].evaluacion = 35
    partida.jugadas[0].error = ErrorJugada(TipoClasificacion.ERROR_GRAVE, 300)
    identificador = storage.guardar_partida(partida)

    partida.mover("e7", "e5")
    storage.guardar_partida(partida)

    recuperada = storage.obtener_partida(identificador)
    assert [jugada.san for jugada in recuperada.jugadas] == ["e4", "e5"]
    assert recuperada.jugadas[0].evaluacion == 35
    assert recuperada.jugadas[0].error == ErrorJugada(
        TipoClasificacion.ERROR_GRAVE, 300
    )
    assert recuperada.tablero.clave() == partida.tablero.clave()


def test_sobrevive_a_una_nueva_instancia(tmp_path):
    ruta = tmp_path / "chesslab.json"
    storage = JsonStorage(ruta)
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    storage.guardar_partida(partida)

    otra = JsonStorage(ruta)

    assert [p.id for p in otra.listar_partidas()] == [partida.id]


def test_ids_secuenciales_y_copias_profundas(tmp_path):
    storage = JsonStorage(tmp_path / "chesslab.json")
    primera = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    segunda = Partida(fecha=datetime(2026, 11, 30, 11, 0))
    assert storage.guardar_partida(primera) == 1
    assert storage.guardar_partida(segunda) == 2

    primera.abandonar()

    assert storage.obtener_partida(1).estado is EstadoPartida.EN_CURSO
    assert [p.id for p in storage.listar_partidas()] == [2, 1]


def test_estado_final_se_restaura(tmp_path):
    storage = JsonStorage(tmp_path / "chesslab.json")
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    partida.abandonar()
    storage.guardar_partida(partida)

    recuperada = storage.obtener_partida(partida.id)

    assert recuperada.estado is EstadoPartida.ABANDONO
    assert recuperada.ganador is not None
    assert recuperada.estado.terminada


def test_partida_inexistente_lanza_no_encontrado(tmp_path):
    storage = JsonStorage(tmp_path / "chesslab.json")

    with pytest.raises(NoEncontradoError):
        storage.guardar_partida(Partida(partida_id=99))
    with pytest.raises(NoEncontradoError):
        storage.obtener_partida(99)
    assert storage.eliminar_partida(99) is False


def test_eliminar_partida_guarda_el_cambio(tmp_path):
    ruta = tmp_path / "chesslab.json"
    storage = JsonStorage(ruta)
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    storage.guardar_partida(partida)

    assert storage.eliminar_partida(partida.id) is True
    assert JsonStorage(ruta).listar_partidas() == []


def test_ejercicios_upsert_y_pendientes_ordenados(tmp_path):
    storage = JsonStorage(tmp_path / "chesslab.json")
    atrasado = _ejercicio(HOY - timedelta(days=1), indice=2)
    menos_repasado = _ejercicio(HOY - timedelta(days=1), indice=0)
    futuro = _ejercicio(HOY + timedelta(days=1))
    storage.guardar_ejercicio(atrasado)
    storage.guardar_ejercicio(menos_repasado)
    storage.guardar_ejercicio(futuro)

    assert [e.id for e in storage.listar_ejercicios_pendientes(HOY)] == [
        menos_repasado.id,
        atrasado.id,
    ]
    assert len(storage.listar_ejercicios()) == 3


def test_ejercicio_con_promocion_y_actualizacion(tmp_path):
    ruta = tmp_path / "chesslab.json"
    storage = JsonStorage(ruta)
    ejercicio = _ejercicio(HOY)
    identificador = storage.guardar_ejercicio(ejercicio)

    ejercicio.mejor_jugada = Movimiento(
        Posicion.desde_notacion("e7"), Posicion.desde_notacion("e8"), Dama
    )
    storage.guardar_ejercicio(ejercicio)

    otra = JsonStorage(ruta)
    assert otra.obtener_ejercicio(identificador).mejor_jugada == Movimiento(
        Posicion.desde_notacion("e7"), Posicion.desde_notacion("e8"), Dama
    )
    with pytest.raises(NoEncontradoError):
        storage.obtener_ejercicio(99)


def test_json_malformado_y_fila_corrupt_dan_error_de_dominio(tmp_path):
    ruta = tmp_path / "chesslab.json"
    ruta.write_text("{ esto no es json", encoding="utf-8")
    with pytest.raises(ErrorDominio):
        JsonStorage(ruta)

    storage = JsonStorage(tmp_path / "otro.json")
    storage.guardar_partida(Partida(fecha=datetime(2026, 11, 30, 10, 0)))
    fila = next(iter(storage._datos["partidas"].values()))
    fila["jugadas"] = [
        {
            "numero": 1,
            "color": "blanco",
            "origen": "e2",
            "destino": "e5",  # movimiento imposible para un peón.
            "promocion": None,
            "san": "e5",
            "fen": None,
            "evaluacion": None,
            "error": None,
        }
    ]
    with pytest.raises(ErrorDominio, match="Partida corrupta"):
        storage.listar_partidas()


def test_catalogo_sembrado_y_consulta_por_eco(tmp_path):
    storage = JsonStorage(tmp_path / "chesslab.json")
    aperturas = storage.listar_aperturas()

    assert len(aperturas) == 26
    assert aperturas[0].eco == "A00"
    assert storage.obtener_apertura("c50").nombre == "Apertura italiana"
    assert storage.obtener_apertura("Z99") is None


def test_partida_con_apertura_sobrevive_al_reinicio(tmp_path):
    ruta = tmp_path / "chesslab.json"
    storage = JsonStorage(ruta)
    partida = Partida(fecha=datetime(2026, 11, 30, 10, 0))
    partida.mover("e2", "e4")
    partida.apertura = storage.obtener_apertura("C50")
    storage.guardar_partida(partida)

    otra = JsonStorage(ruta)
    recuperada = otra.obtener_partida(partida.id)

    assert recuperada.apertura == partida.apertura
    assert recuperada.jugadas[0].san == "e4"

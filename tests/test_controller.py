"""Pruebas del ``PartidaController`` con un almacenamiento en memoria."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.business_logic.controller import EstadoAnalisis, PartidaController
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.jugada import TipoClasificacion
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import (
    JugadaIlegalError,
    NoEncontradoError,
    RespuestaInvalidaError,
)
from tests.apoyo import tablero_a_fen, tablero_desde_fen
from tests.fake_storage import FakeStorage

HOY = date(2026, 11, 30)
FEN_DAMA = "4k3/8/8/3q4/4B3/8/8/4K3 w - - 0 1"


def pos(casilla: str) -> Posicion:
    return Posicion.desde_notacion(casilla)


@pytest.fixture
def crear_controlador():
    """Crea controladores y los cierra al terminar (si no, quedan hilos vivos)."""
    creados: list[PartidaController] = []

    def _crear(storage: FakeStorage | None = None, trabajadores: int = 1):
        almacen = storage if storage is not None else FakeStorage()
        controlador = PartidaController(
            storage=almacen,
            de_fen=lambda fen: tablero_desde_fen(fen)[0],
            a_fen=tablero_a_fen,
            trabajadores=trabajadores,
            reloj=lambda: HOY,
        )
        creados.append(controlador)
        return controlador, almacen

    yield _crear
    for controlador in creados:
        controlador.cerrar()


def partida_con_dama(controlador: PartidaController):
    tablero, color = tablero_desde_fen(FEN_DAMA)
    return controlador.crear_partida(tablero=tablero, turno=color)


# ----------------------------------------------------------------------
# Partidas
# ----------------------------------------------------------------------
def test_crear_partida_guarda_y_asigna_id(crear_controlador):
    controlador, almacen = crear_controlador()

    partida = controlador.crear_partida()

    assert partida.id == 1
    assert almacen.obtener_partida(1).id == 1


def test_mover_persiste_la_jugada(crear_controlador):
    controlador, _ = crear_controlador()
    partida = controlador.crear_partida()

    jugada = controlador.mover(partida.id, "e2", "e4")

    assert jugada.san == "e4"
    assert len(controlador.obtener_partida(partida.id).jugadas) == 1


def test_mover_en_partida_inexistente(crear_controlador):
    controlador, _ = crear_controlador()
    with pytest.raises(NoEncontradoError):
        controlador.mover(99, "e2", "e4")


def test_jugada_ilegal_no_persiste(crear_controlador):
    controlador, _ = crear_controlador()
    partida = controlador.crear_partida()

    with pytest.raises(JugadaIlegalError):
        controlador.mover(partida.id, "e2", "e5")

    assert controlador.obtener_partida(partida.id).jugadas == []


def test_eliminar_partida(crear_controlador):
    controlador, _ = crear_controlador()
    partida = controlador.crear_partida()

    assert controlador.eliminar_partida(partida.id) is True
    assert controlador.eliminar_partida(partida.id) is False


def test_abandonar(crear_controlador):
    controlador, _ = crear_controlador()
    partida = controlador.crear_partida()

    abandonada = controlador.abandonar(partida.id)

    assert abandonada.estado.value == "abandono"


# ----------------------------------------------------------------------
# Análisis en segundo plano
# ----------------------------------------------------------------------
def test_analizar_marca_el_error_grave_y_crea_el_ejercicio(crear_controlador):
    controlador, almacen = crear_controlador()
    partida = partida_con_dama(controlador)
    controlador.mover(partida.id, "e4", "f3")  # regala el alfil

    progreso = controlador.analizar(partida.id)
    assert progreso.estado is EstadoAnalisis.EN_CURSO
    assert progreso.total == 1

    final = controlador.esperar_analisis(partida.id)
    assert final.estado is EstadoAnalisis.TERMINADO
    assert final.hechas == 1
    assert final.porcentaje == 100

    analizada = controlador.obtener_partida(partida.id)
    jugada = analizada.jugadas[0]
    assert jugada.error is not None
    assert jugada.error.tipo is TipoClasificacion.ERROR_GRAVE
    assert jugada.evaluacion is not None
    assert jugada.fen is not None

    ejercicios = almacen.listar_ejercicios()
    assert len(ejercicios) == 1
    assert ejercicios[0].fen == FEN_DAMA
    assert ejercicios[0].mejor_jugada == Movimiento(pos("e4"), pos("d5"))
    assert ejercicios[0].proxima_revision == HOY + timedelta(days=1)


def test_la_jugada_guarda_el_fen_con_el_turno_del_rival(crear_controlador):
    controlador, _ = crear_controlador()
    partida = controlador.crear_partida()
    controlador.mover(partida.id, "e2", "e4")
    controlador.mover(partida.id, "e7", "e5")

    controlador.analizar(partida.id)
    controlador.esperar_analisis(partida.id)

    primera, segunda = controlador.obtener_partida(partida.id).jugadas
    assert primera.fen.split()[1] == "b"  # tras 1.e4 mueven negras
    assert segunda.fen.split()[1] == "w"  # tras 1...e5 mueven blancas


def test_el_ejercicio_conserva_el_turno_del_que_fallo(crear_controlador):
    controlador, almacen = crear_controlador()
    tablero, color = tablero_desde_fen("4k3/8/4b3/3Q4/8/8/8/4K3 b - - 0 1")
    assert color is Color.NEGRO
    partida = controlador.crear_partida(tablero=tablero, turno=color)
    controlador.mover(partida.id, "e6", "f7")  # pierde la dama y el alfil

    controlador.analizar(partida.id)
    controlador.esperar_analisis(partida.id)

    ejercicios = almacen.listar_ejercicios()
    assert len(ejercicios) == 1
    assert ejercicios[0].fen.split()[1] == "b"  # el FEN debe decir que mueven negras


def test_analizar_no_duplica_ejercicios(crear_controlador):
    controlador, almacen = crear_controlador()
    partida = partida_con_dama(controlador)
    controlador.mover(partida.id, "e4", "f3")

    controlador.analizar(partida.id)
    controlador.esperar_analisis(partida.id)
    controlador.analizar(partida.id)
    controlador.esperar_analisis(partida.id)

    assert len(almacen.listar_ejercicios()) == 1


def test_estado_antes_de_analizar_es_pendiente(crear_controlador):
    controlador, _ = crear_controlador()
    partida = controlador.crear_partida()

    assert controlador.estado_analisis(partida.id).estado is EstadoAnalisis.PENDIENTE


def test_analizar_partida_inexistente(crear_controlador):
    controlador, _ = crear_controlador()
    with pytest.raises(NoEncontradoError):
        controlador.analizar(123)


def test_dos_partidas_se_analizan_con_dos_trabajadores(crear_controlador):
    controlador, _ = crear_controlador(trabajadores=2)
    primera = partida_con_dama(controlador)
    segunda = partida_con_dama(controlador)
    for partida in (primera, segunda):
        controlador.mover(partida.id, "e4", "f3")

    controlador.analizar(primera.id)
    controlador.analizar(segunda.id)

    assert controlador.esperar_analisis(primera.id).estado is EstadoAnalisis.TERMINADO
    assert controlador.esperar_analisis(segunda.id).estado is EstadoAnalisis.TERMINADO


# ----------------------------------------------------------------------
# Entrenamiento
# ----------------------------------------------------------------------
def _con_ejercicio(crear_controlador):
    controlador, almacen = crear_controlador()
    partida = partida_con_dama(controlador)
    controlador.mover(partida.id, "e4", "f3")
    controlador.analizar(partida.id)
    controlador.esperar_analisis(partida.id)
    return controlador, almacen.listar_ejercicios()[0]


def test_pendientes_respeta_la_fecha(crear_controlador):
    controlador, _ = _con_ejercicio(crear_controlador)

    assert controlador.pendientes(HOY) == []
    assert len(controlador.pendientes(HOY + timedelta(days=1))) == 1


def test_responder_bien_sube_el_intervalo(crear_controlador):
    controlador, ejercicio = _con_ejercicio(crear_controlador)

    acierto, intervalo, actualizado = controlador.responder(
        ejercicio.id, Movimiento(pos("e4"), pos("d5")), hoy=HOY + timedelta(days=1)
    )

    assert acierto is True
    assert intervalo == 3
    assert actualizado.racha == 1


def test_responder_mal_vuelve_a_un_dia(crear_controlador):
    controlador, ejercicio = _con_ejercicio(crear_controlador)

    acierto, intervalo, _ = controlador.responder(
        ejercicio.id, Movimiento(pos("e4"), pos("f3")), hoy=HOY + timedelta(days=1)
    )

    assert acierto is False
    assert intervalo == 1


def test_responder_fuera_de_fecha(crear_controlador):
    controlador, ejercicio = _con_ejercicio(crear_controlador)

    with pytest.raises(RespuestaInvalidaError):
        controlador.responder(ejercicio.id, Movimiento(pos("e4"), pos("d5")), hoy=HOY)


def test_responder_con_jugada_ilegal(crear_controlador):
    controlador, ejercicio = _con_ejercicio(crear_controlador)

    with pytest.raises(RespuestaInvalidaError):
        controlador.responder(
            ejercicio.id, Movimiento(pos("e4"), pos("a1")), hoy=HOY + timedelta(days=1)
        )


# ----------------------------------------------------------------------
# Progreso
# ----------------------------------------------------------------------
def test_resumen_progreso_usa_los_errores_guardados(crear_controlador):
    controlador, _ = crear_controlador()
    partida = partida_con_dama(controlador)
    controlador.mover(partida.id, "e4", "f3")  # regala el alfil
    controlador.analizar(partida.id)
    controlador.esperar_analisis(partida.id)

    resumen = controlador.resumen_progreso()

    assert resumen.partidas == 1
    assert resumen.jugadas == 1
    assert resumen.total_errores == 1
    assert resumen.errores_por_tipo[TipoClasificacion.ERROR_GRAVE] == 1

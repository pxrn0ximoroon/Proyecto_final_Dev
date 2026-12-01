"""Pruebas del ``PartidaController`` con un almacenamiento en memoria."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from app.business_logic.controller import EstadoAnalisis, PartidaController
from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.jugada import TipoClasificacion
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import (
    EntradaInvalidaError,
    ErrorDominio,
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


class FakeConAperturas(FakeStorage):
    """``FakeStorage`` con catálogo ECO para probar aperturas.

    Se define en la prueba (y no en ``fake_storage.py``) para no alterar el
    doble compartido que usan las pruebas de la interfaz.
    """

    def __init__(self, aperturas: tuple[Apertura, ...] = ()) -> None:
        super().__init__()
        self._aperturas = {apertura.eco: apertura for apertura in aperturas}

    def listar_aperturas(self) -> list[Apertura]:
        return list(self._aperturas.values())

    def obtener_apertura(self, eco: str) -> Apertura | None:
        return self._aperturas.get(eco.strip().upper())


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


def test_crear_partida_usa_el_reloj_inyectado(crear_controlador):
    controlador, _ = crear_controlador()

    partida = controlador.crear_partida()

    # El reloj de la prueba fija HOY; la hora puede ser la real.
    assert partida.fecha.date() == HOY


def test_crear_partida_conserva_la_fecha_importada(crear_controlador):
    """La importación CSV manda un ``date`` y debe conservarse al persistir."""
    controlador, _ = crear_controlador()
    original = date(2024, 5, 17)

    partida = controlador.crear_partida(fecha=original)

    assert partida.fecha.date() == original
    assert controlador.obtener_partida(partida.id).fecha.date() == original


def test_crear_partida_conserva_el_datetime_importado(crear_controlador):
    controlador, _ = crear_controlador()
    original = datetime(2024, 5, 17, 18, 30)

    partida = controlador.crear_partida(fecha=original)

    assert partida.fecha == original


def test_crear_partida_con_fecha_invalida(crear_controlador):
    controlador, _ = crear_controlador()

    with pytest.raises(EntradaInvalidaError):
        controlador.crear_partida(fecha="2024-05-17")  # type: ignore[arg-type]


def test_deshacer_quita_y_persiste_la_ultima_jugada(crear_controlador):
    controlador, _ = crear_controlador()
    partida = controlador.crear_partida()
    controlador.mover(partida.id, "e2", "e4")
    controlador.mover(partida.id, "e7", "e5")

    movimiento = controlador.deshacer(partida.id)

    assert (movimiento.origen.notacion, movimiento.destino.notacion) == ("e7", "e5")
    guardada = controlador.obtener_partida(partida.id)
    assert [jugada.san for jugada in guardada.jugadas] == ["e4"]
    assert guardada.turno is Color.NEGRO


def test_deshacer_sin_jugadas_devuelve_none(crear_controlador):
    controlador, _ = crear_controlador()
    partida = controlador.crear_partida()

    assert controlador.deshacer(partida.id) is None
    assert controlador.obtener_partida(partida.id).jugadas == []


def test_deshacer_en_partida_inexistente(crear_controlador):
    controlador, _ = crear_controlador()
    with pytest.raises(NoEncontradoError):
        controlador.deshacer(99)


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
# Aperturas
# ----------------------------------------------------------------------
def test_catalogo_aperturas_arma_el_arbol(crear_controlador):
    c20 = Apertura("C20", "Apertura del peón rey")
    c50 = Apertura("C50", "Apertura italiana", "C20")
    controlador, _ = crear_controlador(FakeConAperturas((c20, c50)))

    catalogo = controlador.catalogo_aperturas()

    assert len(catalogo) == 2
    assert catalogo.hijos("C20") == [c50]


def test_asignar_apertura_normaliza_y_persiste(crear_controlador):
    c20 = Apertura("C20", "Apertura del peón rey")
    controlador, _ = crear_controlador(FakeConAperturas((c20,)))
    partida = controlador.crear_partida()

    asignada = controlador.asignar_apertura(partida.id, " c20 ")

    assert asignada.apertura == c20
    assert controlador.obtener_partida(partida.id).apertura == c20


def test_asignar_apertura_inexistente_no_cambia_la_partida(crear_controlador):
    controlador, _ = crear_controlador(FakeConAperturas(()))
    partida = controlador.crear_partida()

    with pytest.raises(NoEncontradoError):
        controlador.asignar_apertura(partida.id, "C99")

    assert controlador.obtener_partida(partida.id).apertura is None


def test_asignar_apertura_en_partida_inexistente(crear_controlador):
    c20 = Apertura("C20", "Apertura del peón rey")
    controlador, _ = crear_controlador(FakeConAperturas((c20,)))

    with pytest.raises(NoEncontradoError):
        controlador.asignar_apertura(99, "C20")


def test_catalogo_vacio_cuando_el_adaptador_no_tiene_datos(crear_controlador):
    """Un adaptador sin catálogo no debe romper la vista: árbol vacío."""
    controlador, _ = crear_controlador()

    catalogo = controlador.catalogo_aperturas()

    assert len(catalogo) == 0
    assert catalogo.raices() == []


def test_asignar_apertura_con_eco_vacio_no_cambia_la_partida(crear_controlador):
    c20 = Apertura("C20", "Apertura del peón rey")
    controlador, _ = crear_controlador(FakeConAperturas((c20,)))
    partida = controlador.crear_partida()

    with pytest.raises(NoEncontradoError):
        controlador.asignar_apertura(partida.id, "   ")

    assert controlador.obtener_partida(partida.id).apertura is None


def test_asignar_apertura_rechaza_un_tipo_que_no_es_apertura(crear_controlador):
    """Si el adaptador devuelve algo que no es del dominio, se avisa, no se guarda."""

    class AdaptadorRoto(FakeStorage):
        def obtener_apertura(self, eco: str):
            return "C20"  # type: ignore[return-value]

    controlador, _ = crear_controlador(AdaptadorRoto())
    partida = controlador.crear_partida()

    with pytest.raises(ErrorDominio):
        controlador.asignar_apertura(partida.id, "C20")

    assert controlador.obtener_partida(partida.id).apertura is None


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


def test_resumen_progreso_agrupa_por_apertura(crear_controlador):
    c20 = Apertura("C20", "Apertura del peón rey")
    controlador, _ = crear_controlador(FakeConAperturas((c20,)))
    partida = partida_con_dama(controlador)
    controlador.asignar_apertura(partida.id, "C20")
    controlador.mover(partida.id, "e4", "f3")  # regala el alfil
    controlador.analizar(partida.id)
    controlador.esperar_analisis(partida.id)

    resumen = controlador.resumen_progreso()

    assert resumen.errores_por_apertura == {"C20": 1}

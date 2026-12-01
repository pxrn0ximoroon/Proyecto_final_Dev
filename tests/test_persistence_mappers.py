"""Pruebas de ida y vuelta dominio <-> ORM (``app/persistence/mappers.py``).

Se guarda una ``Partida`` completa en SQLite en memoria, se vuelve a cargar y
se comprueba que el tablero, el turno, el historial, las evaluaciones, los
errores y el estado final coinciden. También se cubren posiciones iniciales
personalizadas, promoción, enroque y abandono.
"""

from datetime import datetime

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.jugada import ErrorJugada, TipoClasificacion
from app.business_logic.entidades.partida import EstadoPartida, Partida
from app.business_logic.entidades.pieza import Dama, Torre
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import ErrorDominio
from app.persistence.fen_io import leer_fen
from app.persistence.mappers import (
    apertura_desde_modelo,
    datos_de_apertura,
    error_a_modelo,
    error_desde_modelo,
    partida_a_modelo,
    partida_desde_modelo,
)
from app.persistence.models import (
    AperturaModelo,
    Base,
    ErrorModelo,
    PartidaModelo,
)


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    fabrica = sessionmaker(bind=engine, expire_on_commit=False)
    with fabrica() as sesion:
        yield sesion
    engine.dispose()


def guardar(
    session, partida: Partida, *, apertura_id: int | None = None
) -> PartidaModelo:
    """Guarda el agregado y devuelve el modelo ya con id, listo para leer."""
    modelo = partida_a_modelo(partida, apertura_id=apertura_id)
    session.add(modelo)
    session.commit()
    session.expire_all()
    return session.scalars(
        select(PartidaModelo).where(PartidaModelo.id == modelo.id)
    ).one()


def test_ida_y_vuelta_con_tablero_turno_e_historial(session):
    partida = Partida(fecha=datetime(2026, 12, 2, 10, 30))
    partida.mover("e2", "e4")
    partida.mover("e7", "e5")
    partida.mover("g1", "f3")
    partida.jugadas[0].evaluacion = 25
    partida.jugadas[1].error = ErrorJugada(TipoClasificacion.ERROR, 120)
    clave = partida.tablero.clave()

    modelo = guardar(session, partida)
    recuperada = partida_desde_modelo(modelo)

    assert recuperada.id == modelo.id
    assert recuperada.fecha == datetime(2026, 12, 2, 10, 30)
    assert recuperada.tablero.clave() == clave
    assert recuperada.turno is Color.NEGRO
    assert recuperada.estado is EstadoPartida.EN_CURSO
    assert recuperada.resultado == "*"
    assert [jugada.san for jugada in recuperada.jugadas] == ["e4", "e5", "Nf3"]
    assert [jugada.numero for jugada in recuperada.jugadas] == [1, 1, 2]
    assert [jugada.color for jugada in recuperada.jugadas] == [
        Color.BLANCO,
        Color.NEGRO,
        Color.BLANCO,
    ]
    assert [jugada.movimiento.notacion for jugada in recuperada.jugadas] == [
        "e2-e4",
        "e7-e5",
        "g1-f3",
    ]
    assert recuperada.jugadas[0].evaluacion == 25
    assert recuperada.jugadas[1].error == ErrorJugada(TipoClasificacion.ERROR, 120)


def test_guardar_completa_el_fen_de_las_jugadas(session):
    partida = Partida()
    partida.mover("e2", "e4")

    assert partida.jugadas[0].fen is None

    modelo = guardar(session, partida)

    assert modelo.jugadas[0].fen == (
        "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
    )
    assert partida.jugadas[0].fen == modelo.jugadas[0].fen


def test_conserva_una_posicion_inicial_personalizada(session):
    fen = "8/8/8/3pP3/8/8/8/4K2k w - d6 0 1"
    tablero, turno = leer_fen(fen)
    partida = Partida(tablero=tablero, turno=turno)
    partida.mover("e5", "d6")

    modelo = guardar(session, partida)
    recuperada = partida_desde_modelo(modelo)

    assert modelo.fen_inicial == fen
    assert recuperada.jugadas[0].movimiento.notacion == "e5-d6"
    assert recuperada.tablero.clave() == partida.tablero.clave()


def test_conserva_la_promocion(session):
    tablero, turno = leer_fen("8/P7/8/8/8/8/8/4K2k w - - 0 1")
    partida = Partida(tablero=tablero, turno=turno)
    partida.mover("a7", "a8", Dama)

    modelo = guardar(session, partida)
    recuperada = partida_desde_modelo(modelo)

    assert modelo.jugadas[0].promocion == "Q"
    assert recuperada.jugadas[0].movimiento.promocion is Dama
    assert isinstance(
        recuperada.tablero.obtener(Posicion.desde_notacion("a8")), Dama
    )


def test_conserva_el_enroque_y_los_derechos(session):
    tablero, turno = leer_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    partida = Partida(tablero=tablero, turno=turno)
    partida.mover("e1", "g1")

    modelo = guardar(session, partida)
    recuperada = partida_desde_modelo(modelo)

    assert recuperada.jugadas[0].san == "O-O"
    assert isinstance(
        recuperada.tablero.obtener(Posicion.desde_notacion("f1")), Torre
    )
    assert "K" not in recuperada.tablero.derechos_enroque
    assert "Q" not in recuperada.tablero.derechos_enroque


def test_restaura_el_abandono_y_el_ganador(session):
    partida = Partida()
    partida.mover("e2", "e4")
    partida.abandonar(Color.NEGRO)

    modelo = guardar(session, partida)
    recuperada = partida_desde_modelo(modelo)

    assert recuperada.estado is EstadoPartida.ABANDONO
    assert recuperada.ganador is Color.BLANCO
    assert recuperada.resultado == "1-0"


def test_restaura_el_jaque_mate(session):
    partida = Partida()
    for origen, destino in (
        ("f2", "f3"),
        ("e7", "e5"),
        ("g2", "g4"),
        ("d8", "h4"),
    ):
        partida.mover(origen, destino)
    assert partida.estado is EstadoPartida.JAQUE_MATE

    modelo = guardar(session, partida)
    recuperada = partida_desde_modelo(modelo)

    assert recuperada.estado is EstadoPartida.JAQUE_MATE
    assert recuperada.ganador is Color.NEGRO
    assert recuperada.resultado == "0-1"


def test_guarda_la_apertura_si_se_indica(session):
    apertura = AperturaModelo(eco="C50", nombre="Apertura italiana")
    session.add(apertura)
    session.commit()
    partida = Partida()
    partida.mover("e2", "e4")

    modelo = guardar(session, partida, apertura_id=apertura.id)

    assert modelo.apertura_id == apertura.id
    assert modelo.apertura.eco == "C50"


def test_apertura_dominio_a_modelo_y_vuelta():
    apertura = Apertura("C50", "Apertura italiana")
    modelo = AperturaModelo(**datos_de_apertura(apertura))

    assert apertura_desde_modelo(modelo) == apertura


def test_apertura_desde_modelo_expresa_el_padre_como_eco():
    padre = AperturaModelo(eco="C20", nombre="Apertura del peón rey")
    hijo = AperturaModelo(eco="C50", nombre="Apertura italiana", padre=padre)

    assert apertura_desde_modelo(hijo) == Apertura(
        "C50", "Apertura italiana", "C20"
    )


def test_partida_desde_modelo_restaura_la_apertura(session):
    padre = AperturaModelo(eco="C20", nombre="Apertura del peón rey")
    hija = AperturaModelo(eco="C50", nombre="Apertura italiana", padre=padre)
    session.add_all([padre, hija])
    session.commit()
    partida = Partida(apertura=Apertura("C50", "Apertura italiana", "C20"))

    modelo = guardar(session, partida, apertura_id=hija.id)
    recuperada = partida_desde_modelo(modelo)

    assert recuperada.apertura == partida.apertura
    assert recuperada.apertura.padre_id == "C20"


def test_datos_de_apertura_solo_admite_aperturas():
    with pytest.raises(ErrorDominio):
        datos_de_apertura("C50")  # type: ignore[arg-type]


def test_error_a_modelo_y_vuelta():
    error = ErrorJugada(TipoClasificacion.IMPRECISION, 50)

    fila = error_a_modelo(error)

    assert fila is not None
    assert fila.tipo == "imprecision"
    assert fila.perdida == 50
    assert error_desde_modelo(fila) == error


def test_error_desde_modelo_rechaza_buena():
    # ``buena`` existe en el enum, pero no puede guardarse como error.
    with pytest.raises(ErrorDominio):
        error_desde_modelo(ErrorModelo(tipo="buena", perdida=10))


def test_error_desde_modelo_rechaza_tipo_desconocido():
    with pytest.raises(ErrorDominio):
        error_desde_modelo(ErrorModelo(tipo="catastrofe", perdida=10))


def test_fen_inicial_corrupto_se_reporta_como_error_de_almacenamiento(session):
    modelo = PartidaModelo(
        resultado="*", estado="en curso", fen_inicial="esto no es un FEN"
    )
    session.add(modelo)
    session.commit()

    with pytest.raises(ErrorDominio, match="FEN inicial inválido"):
        partida_desde_modelo(modelo)


def test_partida_desde_modelo_rechaza_un_estado_incoherente(session):
    modelo = PartidaModelo(
        resultado="1-0",
        estado="abandono",
        ganador=None,
    )
    session.add(modelo)
    session.commit()

    with pytest.raises(ErrorDominio):
        partida_desde_modelo(modelo)

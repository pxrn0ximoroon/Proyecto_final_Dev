"""Pruebas del repositorio SQLite de partidas (``app/persistence/partidas.py``).

Se usa SQLite en memoria con ``StaticPool`` para que todas las sesiones del
repositorio compartan la misma base. Se cubre el *upsert* (insertar,
actualizar, reemplazar jugadas y errores), el orden del listado, el borrado y
los errores de "no encontrado".
"""

from datetime import datetime

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.jugada import ErrorJugada, TipoClasificacion
from app.business_logic.entidades.partida import Partida
from app.business_logic.errors import ErrorDominio, NoEncontradoError
from app.persistence.models import (
    AperturaModelo,
    Base,
    ErrorModelo,
    JugadaModelo,
    PartidaModelo,
)
from app.persistence.partidas import PartidaRepositorio
from app.persistence.aperturas import CATALOGO_INICIAL, AperturaRepositorio


@pytest.fixture()
def motor():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def repositorio(motor):
    return PartidaRepositorio(motor)


def partida_con_e4(fecha: datetime | None = None) -> Partida:
    partida = Partida(fecha=fecha or datetime(2026, 12, 2, 10, 30))
    partida.mover("e2", "e4")
    return partida


def test_guardar_inserta_y_asigna_el_id(repositorio):
    partida = partida_con_e4()

    partida_id = repositorio.guardar(partida)

    assert isinstance(partida_id, int)
    assert partida.id == partida_id
    recuperada = repositorio.obtener(partida_id)
    assert recuperada.id == partida_id
    assert recuperada.tablero.clave() == partida.tablero.clave()
    assert [jugada.san for jugada in recuperada.jugadas] == ["e4"]


def test_guardar_actualiza_y_reemplaza_el_historial(repositorio):
    partida = partida_con_e4()
    partida_id = repositorio.guardar(partida)

    partida.mover("e7", "e5")
    partida.mover("g1", "f3")
    repositorio.guardar(partida)

    recuperada = repositorio.obtener(partida_id)
    assert recuperada.id == partida_id
    assert [jugada.san for jugada in recuperada.jugadas] == ["e4", "e5", "Nf3"]
    assert [jugada.orden for jugada in _filas_jugadas(repositorio)] == [0, 1, 2]


def test_actualizar_reemplaza_y_borra_errores(repositorio):
    partida = partida_con_e4()
    partida.jugadas[0].error = ErrorJugada(TipoClasificacion.ERROR_GRAVE, 300)
    partida_id = repositorio.guardar(partida)

    recuperada = repositorio.obtener(partida_id)
    assert recuperada.jugadas[0].error == ErrorJugada(
        TipoClasificacion.ERROR_GRAVE, 300
    )

    partida.jugadas[0].error = None
    repositorio.guardar(partida)

    recuperada = repositorio.obtener(partida_id)
    assert recuperada.jugadas[0].error is None
    assert _contar(repositorio, ErrorModelo) == 0


def test_guardar_con_id_inexistente_lanza_no_encontrado(repositorio):
    partida = Partida(partida_id=999)

    with pytest.raises(NoEncontradoError):
        repositorio.guardar(partida)


def test_obtener_inexistente_lanza_no_encontrado(repositorio):
    with pytest.raises(NoEncontradoError):
        repositorio.obtener(999)


def test_listar_vacio_devuelve_lista(repositorio):
    assert repositorio.listar() == []


def test_listar_ordena_de_la_mas_reciente_a_la_mas_antigua(repositorio):
    vieja = partida_con_e4(datetime(2026, 12, 1, 9, 0))
    nueva = partida_con_e4(datetime(2026, 12, 2, 9, 0))
    id_vieja = repositorio.guardar(vieja)
    id_nueva = repositorio.guardar(nueva)

    assert [partida.id for partida in repositorio.listar()] == [id_nueva, id_vieja]


def test_eliminar_devuelve_true_y_luego_false(repositorio):
    partida_id = repositorio.guardar(partida_con_e4())

    assert repositorio.eliminar(partida_id) is True
    assert repositorio.eliminar(partida_id) is False
    with pytest.raises(NoEncontradoError):
        repositorio.obtener(partida_id)


def test_eliminar_arrastra_jugadas_y_errores(repositorio):
    partida = partida_con_e4()
    partida.jugadas[0].error = ErrorJugada(TipoClasificacion.ERROR, 120)
    partida_id = repositorio.guardar(partida)

    repositorio.eliminar(partida_id)

    assert _contar(repositorio, PartidaModelo) == 0
    assert _contar(repositorio, JugadaModelo) == 0
    assert _contar(repositorio, ErrorModelo) == 0


def test_guardar_con_apertura(repositorio, motor):
    fabrica = sessionmaker(bind=motor)
    with fabrica.begin() as sesion:
        apertura = AperturaModelo(eco="C50", nombre="Apertura italiana")
        sesion.add(apertura)
        sesion.flush()
        apertura_id = apertura.id

    partida_id = repositorio.guardar(partida_con_e4(), apertura_id=apertura_id)

    with fabrica() as sesion:
        modelo = sesion.get(PartidaModelo, partida_id)
        assert modelo.apertura_id == apertura_id


def test_actualizar_no_borra_la_apertura_si_no_se_indica(repositorio, motor):
    fabrica = sessionmaker(bind=motor)
    with fabrica.begin() as sesion:
        apertura = AperturaModelo(eco="C50", nombre="Apertura italiana")
        sesion.add(apertura)
        sesion.flush()
        apertura_id = apertura.id

    partida = partida_con_e4()
    partida_id = repositorio.guardar(partida, apertura_id=apertura_id)
    partida.mover("e7", "e5")
    repositorio.guardar(partida)

    with fabrica() as sesion:
        modelo = sesion.get(PartidaModelo, partida_id)
        assert modelo.apertura_id == apertura_id


def test_guardar_resuelve_la_apertura_de_la_entidad(repositorio, motor):
    AperturaRepositorio(motor).sembrar(CATALOGO_INICIAL)
    partida = partida_con_e4()
    partida.apertura = Apertura("C50", "Apertura italiana")

    partida_id = repositorio.guardar(partida)
    recuperada = repositorio.obtener(partida_id)

    assert recuperada.apertura is not None
    assert recuperada.apertura.eco == "C50"
    assert recuperada.apertura.nombre == "Apertura italiana"


def test_guardar_una_apertura_fuera_del_catalogo_falla(repositorio):
    partida = partida_con_e4()
    partida.apertura = Apertura("Z99", "Inventada")

    with pytest.raises(ErrorDominio, match="catálogo"):
        repositorio.guardar(partida)


def test_guardar_una_partida_terminada_conserva_el_estado(repositorio):
    partida = partida_con_e4()
    partida.abandonar(Color.NEGRO)
    partida_id = repositorio.guardar(partida)

    recuperada = repositorio.obtener(partida_id)
    assert recuperada.estado is partida.estado
    assert recuperada.ganador is Color.BLANCO
    assert recuperada.resultado == "1-0"


def test_los_errores_de_sqlalchemy_se_traducen_a_error_de_dominio(repositorio, motor):
    PartidaModelo.__table__.drop(motor)

    with pytest.raises(ErrorDominio):
        repositorio.obtener(1)


def _contar(repositorio, modelo) -> int:
    with repositorio._fabrica() as sesion:  # noqa: SLF001 - prueba de persistencia
        return sesion.scalar(select(func.count()).select_from(modelo))


def _filas_jugadas(repositorio) -> list[JugadaModelo]:
    with repositorio._fabrica() as sesion:  # noqa: SLF001 - prueba de persistencia
        return list(
            sesion.scalars(select(JugadaModelo).order_by(JugadaModelo.orden)).all()
        )

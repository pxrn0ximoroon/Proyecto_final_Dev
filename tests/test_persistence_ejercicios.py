"""Pruebas de la persistencia de ejercicios.

Cubre dos capas:

1. El mapeador dominio <-> ORM, incluida la notación de coordenadas de la
   mejor jugada (con y sin promoción) y los datos corruptos en la base.
2. ``EjercicioRepositorio``: upsert, lectura, orden del listado y, sobre todo,
   ``listar_pendientes`` con el mismo criterio que ``Mazo.pendientes``.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.pieza import Dama
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import ErrorDominio, NoEncontradoError
from app.business_logic.mazo import Mazo
from app.persistence.ejercicios import EjercicioRepositorio
from app.persistence.mappers import (
    datos_de_ejercicio,
    ejercicio_a_modelo,
    ejercicio_desde_modelo,
)
from app.persistence.models import Base, EjercicioModelo

FEN = "8/8/8/8/8/8/8/K6k w - - 0 1"
HOY = date(2026, 11, 30)
MEJOR = Movimiento(
    Posicion.desde_notacion("e2"), Posicion.desde_notacion("e4")
)


def nuevo_ejercicio(**datos) -> Ejercicio:
    base = dict(
        fen=FEN,
        mejor_jugada=MEJOR,
        proxima_revision=HOY + timedelta(days=1),
    )
    base.update(datos)
    return Ejercicio(**base)


# ----------------------------------------------------------------------
# Mapeador
# ----------------------------------------------------------------------


def test_ida_y_vuelta_con_todos_los_campos():
    ejercicio = nuevo_ejercicio(
        id=7,
        indice_intervalo=2,
        racha=5,
        proxima_revision=HOY + timedelta(days=7),
    )

    modelo = ejercicio_a_modelo(ejercicio)
    recuperado = ejercicio_desde_modelo(modelo)

    assert modelo.id == 7
    assert modelo.mejor_jugada == "e2-e4"
    assert recuperado.id == 7
    assert recuperado.fen == FEN
    assert recuperado.mejor_jugada == MEJOR
    assert recuperado.indice_intervalo == 2
    assert recuperado.proxima_revision == HOY + timedelta(days=7)
    assert recuperado.racha == 5


def test_la_promocion_se_guarda_en_notacion_de_coordenadas():
    mejor = Movimiento(
        Posicion.desde_notacion("e7"), Posicion.desde_notacion("e8"), Dama
    )
    ejercicio = nuevo_ejercicio(mejor_jugada=mejor)

    modelo = ejercicio_a_modelo(ejercicio)

    assert modelo.mejor_jugada == "e7-e8=Q"
    assert ejercicio_desde_modelo(modelo).mejor_jugada == mejor


def test_datos_de_ejercicio_rechaza_una_fecha_mutada():
    ejercicio = nuevo_ejercicio()
    ejercicio.proxima_revision = None

    with pytest.raises(ErrorDominio, match="fecha de próxima revisión"):
        datos_de_ejercicio(ejercicio)


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "e2",
        "e2-e4-e5",
        "z9-e4",
        "e2-e9",
        "e2-e2",
        "e2-e4=K",
        "e2-e4=P",
        "e2-e4=X",
    ],
)
def test_una_mejor_jugada_corrupta_se_reporta_como_error_de_dominio(texto):
    modelo = EjercicioModelo(
        fen=FEN, mejor_jugada=texto, proxima_revision=HOY
    )

    with pytest.raises(ErrorDominio, match="Mejor jugada inválida"):
        ejercicio_desde_modelo(modelo)


@pytest.mark.parametrize(
    "cambio",
    [{"fen": ""}, {"indice_intervalo": 4}, {"racha": -1}],
)
def test_un_ejercicio_corrupto_se_reporta_como_error_de_dominio(cambio):
    datos = dict(fen=FEN, mejor_jugada="e2-e4", proxima_revision=HOY)
    datos.update(cambio)

    with pytest.raises(ErrorDominio, match="Ejercicio inválido"):
        ejercicio_desde_modelo(EjercicioModelo(**datos))


def test_el_mapeador_rechaza_otros_tipos():
    with pytest.raises(ErrorDominio):
        ejercicio_a_modelo(object())
    with pytest.raises(ErrorDominio):
        ejercicio_desde_modelo(object())


# ----------------------------------------------------------------------
# Repositorio
# ----------------------------------------------------------------------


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
    return EjercicioRepositorio(motor)


def test_guardar_inserta_y_asigna_el_id(repositorio):
    ejercicio = nuevo_ejercicio()

    ejercicio_id = repositorio.guardar(ejercicio)

    assert isinstance(ejercicio_id, int)
    assert ejercicio.id == ejercicio_id
    recuperado = repositorio.obtener(ejercicio_id)
    assert recuperado.fen == FEN
    assert recuperado.mejor_jugada == MEJOR
    assert recuperado.proxima_revision == HOY + timedelta(days=1)


def test_guardar_actualiza_la_fila(repositorio):
    ejercicio = nuevo_ejercicio()
    ejercicio_id = repositorio.guardar(ejercicio)

    ejercicio.registrar_acierto(HOY)
    repositorio.guardar(ejercicio)

    recuperado = repositorio.obtener(ejercicio_id)
    assert recuperado.indice_intervalo == 1
    assert recuperado.racha == 1
    assert recuperado.proxima_revision == HOY + timedelta(days=3)
    assert len(repositorio.listar()) == 1


def test_guardar_un_id_inexistente_lanza_no_encontrado(repositorio):
    with pytest.raises(NoEncontradoError):
        repositorio.guardar(nuevo_ejercicio(id=999))


def test_obtener_un_id_inexistente_lanza_no_encontrado(repositorio):
    with pytest.raises(NoEncontradoError):
        repositorio.obtener(999)


def test_listar_ordenado_por_proxima_revision(repositorio):
    primero = repositorio.guardar(
        nuevo_ejercicio(proxima_revision=HOY + timedelta(days=7))
    )
    segundo = repositorio.guardar(
        nuevo_ejercicio(proxima_revision=HOY + timedelta(days=1))
    )
    tercero = repositorio.guardar(
        nuevo_ejercicio(proxima_revision=HOY + timedelta(days=3))
    )

    assert [ejercicio.id for ejercicio in repositorio.listar()] == [
        segundo,
        tercero,
        primero,
    ]


def test_listar_pendientes_ordena_igual_que_el_mazo(repositorio):
    # Insertados en otro orden a propósito: la consulta manda, no el id.
    atrasado_menos_repasado = repositorio.guardar(
        nuevo_ejercicio(
            proxima_revision=HOY - timedelta(days=2), indice_intervalo=0
        )
    )
    futuro = repositorio.guardar(
        nuevo_ejercicio(proxima_revision=HOY + timedelta(days=1))
    )
    atrasado_mas_repasado = repositorio.guardar(
        nuevo_ejercicio(
            proxima_revision=HOY - timedelta(days=2), indice_intervalo=2
        )
    )
    de_hoy = repositorio.guardar(
        nuevo_ejercicio(proxima_revision=HOY, indice_intervalo=1)
    )

    pendientes = repositorio.listar_pendientes(HOY)
    ids = [ejercicio.id for ejercicio in pendientes]

    assert futuro not in ids
    assert ids == [atrasado_menos_repasado, atrasado_mas_repasado, de_hoy]
    # El mazo no vuelve a filtrar nada: confirma que el orden es compatible.
    assert [ejercicio.id for ejercicio in Mazo(pendientes).pendientes(HOY)] == ids


def test_listar_pendientes_rechaza_una_fecha_invalida(repositorio):
    with pytest.raises(ErrorDominio, match="fecha de consulta"):
        repositorio.listar_pendientes("2026-11-30")


def test_guardar_rechaza_otro_tipo(repositorio):
    with pytest.raises(ErrorDominio):
        repositorio.guardar(object())


def test_los_errores_de_sqlalchemy_se_tradicen_a_error_de_dominio(
    repositorio, motor
):
    EjercicioModelo.__table__.drop(motor)

    with pytest.raises(ErrorDominio):
        repositorio.obtener(1)

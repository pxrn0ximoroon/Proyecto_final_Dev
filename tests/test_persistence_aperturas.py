"""Pruebas del repositorio de aperturas y de la semilla ECO.

El dominio identifica una apertura por su código ECO, pero la tabla usa un id
entero y una FK al padre. Estas pruebas cubren esa traducción: siembra
idempotente, enlace padre-hijo por ECO, actualización por ECO y errores de
datos inconsistentes.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.business_logic.entidades.apertura import Apertura
from app.business_logic.errors import ErrorDominio
from app.persistence.aperturas import CATALOGO_INICIAL, AperturaRepositorio
from app.persistence.models import Base


@pytest.fixture()
def repositorio():
    motor = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(motor)
    yield AperturaRepositorio(motor)
    motor.dispose()


def test_la_semilla_es_idempotente(repositorio):
    assert repositorio.sembrar(CATALOGO_INICIAL) == len(CATALOGO_INICIAL)
    assert repositorio.sembrar(CATALOGO_INICIAL) == 0

    aperturas = repositorio.listar()
    assert len(aperturas) == len(CATALOGO_INICIAL)
    assert [apertura.eco for apertura in aperturas] == sorted(
        apertura.eco for apertura in aperturas
    )


def test_la_semilla_enlaza_el_padre_aunque_el_hijo_vaya_primero(repositorio):
    hijo = Apertura("C51", "Gambito Evans", "C50")
    padre = Apertura("C50", "Apertura italiana")

    repositorio.sembrar([hijo, padre])

    recuperado = repositorio.obtener("C51")
    assert recuperado.padre_id == "C50"
    assert recuperado.nombre == "Gambito Evans"


def test_guardar_inserta_y_actualiza_por_eco(repositorio):
    repositorio.guardar(Apertura("C50", "Apertura italiana"))

    repositorio.guardar(Apertura("C50", "Italiana (revisada)"))

    assert len(repositorio.listar()) == 1
    assert repositorio.obtener("C50").nombre == "Italiana (revisada)"


def test_obtener_normaliza_el_eco(repositorio):
    repositorio.guardar(Apertura("C50", "Apertura italiana"))

    assert repositorio.obtener(" c50 ").eco == "C50"
    assert repositorio.obtener("Z99") is None
    assert repositorio.obtener("") is None


def test_guardar_con_padre_inexistente_falla(repositorio):
    with pytest.raises(ErrorDominio, match="padre inexistente"):
        repositorio.guardar(Apertura("C51", "Gambito Evans", "C50"))


def test_sembrar_con_padre_inexistente_falla(repositorio):
    with pytest.raises(ErrorDominio, match="padre inexistente"):
        repositorio.sembrar([Apertura("C51", "Gambito Evans", "C50")])


def test_solo_admite_aperturas(repositorio):
    with pytest.raises(ErrorDominio):
        repositorio.guardar("C50")  # type: ignore[arg-type]
    with pytest.raises(ErrorDominio):
        repositorio.sembrar([object()])  # type: ignore[list-item]

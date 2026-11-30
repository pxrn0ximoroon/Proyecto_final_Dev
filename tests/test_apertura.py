"""Pruebas de la entidad ``Apertura`` (nodo del catálogo ECO)."""

from __future__ import annotations

import pytest

from app.business_logic.entidades.apertura import Apertura
from app.business_logic.errors import ErrorDominio


def test_normaliza_eco_y_padre_a_mayusculas():
    apertura = Apertura(" c50 ", "Apertura italiana", " c20 ")

    assert apertura.eco == "C50"
    assert apertura.padre_id == "C20"
    assert apertura.nombre == "Apertura italiana"


def test_una_raiz_no_tiene_padre():
    apertura = Apertura("C20", "Apertura del peón rey")

    assert apertura.padre_id is None
    assert apertura.es_raiz is True


def test_una_variante_no_es_raiz():
    apertura = Apertura("C50", "Apertura italiana", "C20")

    assert apertura.es_raiz is False


@pytest.mark.parametrize("eco", ["", "   ", None])
def test_eco_invalido(eco):
    with pytest.raises(ErrorDominio):
        Apertura(eco, "Apertura italiana")


@pytest.mark.parametrize("nombre", ["", "   ", None])
def test_nombre_invalido(nombre):
    with pytest.raises(ErrorDominio):
        Apertura("C50", nombre)


@pytest.mark.parametrize("padre", ["", "   "])
def test_padre_vacio_invalido(padre):
    with pytest.raises(ErrorDominio):
        Apertura("C50", "Apertura italiana", padre)


def test_no_puede_ser_su_propio_padre():
    with pytest.raises(ErrorDominio):
        Apertura("C50", "Apertura italiana", "c50")


def test_str_es_legible():
    assert str(Apertura("C50", "Apertura italiana")) == "C50 Apertura italiana"

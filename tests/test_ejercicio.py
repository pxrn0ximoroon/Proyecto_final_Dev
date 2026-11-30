"""Pruebas de la repetición espaciada (``entidades/ejercicio.py``)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.business_logic.entidades.ejercicio import INTERVALOS, Ejercicio
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import ErrorDominio

HOY = date(2026, 11, 30)
FEN = "8/8/8/8/8/8/8/K6k w - - 0 1"
MEJOR = Movimiento(Posicion.desde_notacion("e2"), Posicion.desde_notacion("e4"))


def nuevo(**datos) -> Ejercicio:
    base = dict(
        fen=FEN,
        mejor_jugada=MEJOR,
        proxima_revision=HOY + timedelta(days=INTERVALOS[0]),
    )
    base.update(datos)
    return Ejercicio(**base)


def test_la_escalera_es_la_acordada():
    assert INTERVALOS == (1, 3, 7, 21)


def test_un_ejercicio_nuevo_toca_manana():
    ejercicio = nuevo()

    assert ejercicio.indice_intervalo == 0
    assert ejercicio.intervalo_dias == 1
    assert ejercicio.racha == 0
    assert ejercicio.proxima_revision == HOY + timedelta(days=1)
    assert ejercicio.toca_hoy(HOY) is False
    assert ejercicio.toca_hoy(HOY + timedelta(days=1)) is True


def test_sin_fecha_se_programa_para_el_primer_intervalo():
    ejercicio = Ejercicio(fen=FEN, mejor_jugada=MEJOR)
    assert ejercicio.proxima_revision == date.today() + timedelta(days=1)


def test_acertar_sube_al_siguiente_intervalo():
    ejercicio = nuevo()

    intervalo = ejercicio.registrar_acierto(HOY)

    assert intervalo == 3
    assert ejercicio.indice_intervalo == 1
    assert ejercicio.intervalo_dias == 3
    assert ejercicio.proxima_revision == HOY + timedelta(days=3)
    assert ejercicio.racha == 1


def test_acertar_recorre_toda_la_escalera_y_se_queda_en_veintiuno():
    ejercicio = nuevo()

    assert ejercicio.registrar_acierto(HOY) == 3
    assert ejercicio.registrar_acierto(HOY) == 7
    assert ejercicio.registrar_acierto(HOY) == 21
    assert ejercicio.registrar_acierto(HOY) == 21  # ya dominado

    assert ejercicio.indice_intervalo == len(INTERVALOS) - 1
    assert ejercicio.racha == 4


def test_fallar_vuelve_a_un_dia_y_corta_la_racha():
    ejercicio = nuevo(indice_intervalo=2, racha=5)

    intervalo = ejercicio.registrar_fallo(HOY)

    assert intervalo == 1
    assert ejercicio.indice_intervalo == 0
    assert ejercicio.intervalo_dias == 1
    assert ejercicio.proxima_revision == HOY + timedelta(days=1)
    assert ejercicio.racha == 0


def test_toca_hoy_incluye_lo_atrasado():
    ejercicio = nuevo(proxima_revision=HOY - timedelta(days=4))
    assert ejercicio.toca_hoy(HOY) is True


# ----------------------------------------------------------------------
# Validaciones
# ----------------------------------------------------------------------
@pytest.mark.parametrize("indice", [-1, len(INTERVALOS)])
def test_indice_fuera_de_rango(indice):
    with pytest.raises(ErrorDominio):
        nuevo(indice_intervalo=indice)


def test_racha_negativa():
    with pytest.raises(ErrorDominio):
        nuevo(racha=-1)


def test_fen_vacio():
    with pytest.raises(ErrorDominio):
        nuevo(fen="   ")


def test_mejor_jugada_tiene_que_ser_movimiento():
    with pytest.raises(ErrorDominio):
        nuevo(mejor_jugada="e4")

"""Pruebas de las estadísticas de progreso y la estimación de Elo."""

from __future__ import annotations

import pytest

from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.jugada import ErrorJugada, Jugada, TipoClasificacion
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.partida import Partida
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import ErrorDominio
from app.business_logic.progreso import (
    ELO_BASE,
    ELO_MAXIMO,
    ELO_MINIMO,
    ResumenProgreso,
    calcular_resumen,
    elo_estimado,
)

_MOV = Movimiento(Posicion.desde_notacion("e2"), Posicion.desde_notacion("e4"))


def _jugada(numero: int, error: ErrorJugada | None = None) -> Jugada:
    color = Color.BLANCO if numero % 2 else Color.NEGRO
    return Jugada(numero=numero, color=color, movimiento=_MOV, san="e4", error=error)


def _partida(*errores: ErrorJugada | None, apertura: Apertura | None = None) -> Partida:
    partida = Partida(apertura=apertura)
    partida.jugadas = [_jugada(i + 1, error) for i, error in enumerate(errores)]
    return partida


# ----------------------------------------------------------------------
# elo_estimado
# ----------------------------------------------------------------------
def test_elo_sin_errores_es_el_base():
    assert elo_estimado(0.0, 0.0) == ELO_BASE


def test_mas_tasa_de_error_baja_el_elo():
    alto = elo_estimado(0.10, 100)
    bajo = elo_estimado(0.30, 100)
    assert bajo < alto


def test_mas_perdida_promedio_baja_el_elo():
    suave = elo_estimado(0.20, 100)
    fuerte = elo_estimado(0.20, 300)
    assert fuerte < suave


def test_elo_se_recorta_al_maximo_y_al_minimo():
    assert elo_estimado(0.0, 0.0) <= ELO_MAXIMO
    assert elo_estimado(1.0, 1000) >= ELO_MINIMO


@pytest.mark.parametrize(
    "tasa, perdida",
    [(-0.1, 0), (1.1, 0), (0.1, -1)],
)
def test_argumentos_invalidos(tasa, perdida):
    with pytest.raises(ErrorDominio):
        elo_estimado(tasa, perdida)


# ----------------------------------------------------------------------
# calcular_resumen
# ----------------------------------------------------------------------
def test_resumen_vacio():
    resumen = calcular_resumen([])

    assert isinstance(resumen, ResumenProgreso)
    assert resumen.partidas == 0
    assert resumen.jugadas == 0
    assert resumen.total_errores == 0
    assert resumen.errores_por_apertura == {}
    assert resumen.perdida_promedio == 0
    assert resumen.tasa_error == 0
    assert resumen.elo_estimado == ELO_BASE


def test_cuenta_errores_por_tipo_y_apertura():
    imprecision = ErrorJugada(TipoClasificacion.IMPRECISION, 60)
    grave = ErrorJugada(TipoClasificacion.ERROR_GRAVE, 400)
    partida = _partida(imprecision, None, grave, apertura=Apertura("C50", "Italiana"))

    resumen = calcular_resumen([partida])

    assert resumen.partidas == 1
    assert resumen.jugadas == 3
    assert resumen.errores_por_tipo[TipoClasificacion.IMPRECISION] == 1
    assert resumen.errores_por_tipo[TipoClasificacion.ERROR] == 0
    assert resumen.errores_por_tipo[TipoClasificacion.ERROR_GRAVE] == 1
    assert resumen.total_errores == 2
    assert resumen.errores_por_apertura == {"C50": 2}
    assert resumen.perdida_promedio == 230.0
    assert resumen.tasa_error == pytest.approx(2 / 3, abs=1e-4)
    assert resumen.elo_estimado == elo_estimado(2 / 3, 230.0)


def test_partida_sin_apertura_no_suma_por_apertura():
    partida = _partida(ErrorJugada(TipoClasificacion.ERROR, 150))

    resumen = calcular_resumen([partida])

    assert resumen.errores_por_apertura == {}
    assert resumen.total_errores == 1


def test_varias_partidas_agrupan_por_apertura():
    italiana = Apertura("C50", "Italiana")
    partida_a = _partida(
        ErrorJugada(TipoClasificacion.ERROR, 150),
        ErrorJugada(TipoClasificacion.ERROR_GRAVE, 350),
        apertura=italiana,
    )
    partida_b = _partida(
        ErrorJugada(TipoClasificacion.IMPRECISION, 80),
        apertura=italiana,
    )

    resumen = calcular_resumen([partida_a, partida_b])

    assert resumen.partidas == 2
    assert resumen.jugadas == 3
    assert resumen.errores_por_apertura == {"C50": 3}
    assert resumen.errores_por_tipo[TipoClasificacion.ERROR] == 1
    assert resumen.errores_por_tipo[TipoClasificacion.ERROR_GRAVE] == 1
    assert resumen.errores_por_tipo[TipoClasificacion.IMPRECISION] == 1


def test_como_dict_usa_claves_de_texto_para_json():
    partida = _partida(ErrorJugada(TipoClasificacion.ERROR_GRAVE, 400))

    datos = calcular_resumen([partida]).como_dict()

    assert datos["errores_por_tipo"]["error_grave"] == 1
    assert datos["total_errores"] == 1
    assert isinstance(datos["errores_por_tipo"], dict)
    # Las claves deben ser texto para que json.dumps no falle.
    assert all(isinstance(clave, str) for clave in datos["errores_por_tipo"])

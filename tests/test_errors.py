"""Pruebas de los errores de dominio (``app/business_logic/errors.py``).

Se comprueba la jerarquía porque de ella depende el mapeo a HTTP que hará la
capa ``interface``: si alguien mueve un error de sitio, estas pruebas fallan
antes de que la web responda 500 en vez de 400.
"""

import pytest

from app.business_logic.errors import (
    CsvInvalidoError,
    EntradaInvalidaError,
    ErrorDominio,
    FenInvalidoError,
    JugadaIlegalError,
    NoEncontradoError,
    PartidaTerminadaError,
    RespuestaInvalidaError,
)

# Todos los errores concretos del dominio, para recorrerlos en las pruebas
# parametrizadas. Si se añade un error nuevo, se añade aquí.
ERRORES_CONCRETOS = [
    NoEncontradoError,
    EntradaInvalidaError,
    JugadaIlegalError,
    PartidaTerminadaError,
    FenInvalidoError,
    CsvInvalidoError,
    RespuestaInvalidaError,
]


def test_error_dominio_hereda_de_exception_y_no_de_value_error():
    """El dominio no debe confundirse con un error de conversión de Python."""
    assert issubclass(ErrorDominio, Exception)
    assert not issubclass(ErrorDominio, ValueError)


@pytest.mark.parametrize("tipo", ERRORES_CONCRETOS)
def test_todos_los_errores_concretos_heredan_de_error_dominio(tipo):
    assert issubclass(tipo, ErrorDominio)


def test_jugada_ilegal_es_entrada_invalida():
    """Una jugada ilegal es culpa de quien llama: la ruta debe responder 400."""
    assert issubclass(JugadaIlegalError, EntradaInvalidaError)


def test_partida_terminada_es_jugada_ilegal():
    """Jugar en una partida terminada sigue siendo una jugada inválida (400)."""
    assert issubclass(PartidaTerminadaError, JugadaIlegalError)


def test_no_encontrado_no_es_entrada_invalida():
    """404 y 400 son cosas distintas: no se deben mezclar en la jerarquía."""
    assert issubclass(NoEncontradoError, ErrorDominio)
    assert not issubclass(NoEncontradoError, EntradaInvalidaError)


def test_fen_y_csv_invalidos_son_errores_de_entrada():
    assert issubclass(FenInvalidoError, EntradaInvalidaError)
    assert issubclass(CsvInvalidoError, EntradaInvalidaError)


def test_respuesta_de_entrenamiento_invalida_es_error_de_entrada():
    assert issubclass(RespuestaInvalidaError, EntradaInvalidaError)


@pytest.mark.parametrize("tipo", ERRORES_CONCRETOS)
def test_se_pueden_lanzar_y_conservan_el_mensaje(tipo):
    with pytest.raises(tipo) as info:
        raise tipo("mensaje de prueba")

    assert "mensaje de prueba" in str(info.value)


def test_se_pueden_capturar_por_la_raiz_del_dominio():
    """La interfaz capturará ``ErrorDominio`` en un solo ``errorhandler``."""
    with pytest.raises(ErrorDominio):
        raise JugadaIlegalError("e4 no es legal desde ahí")

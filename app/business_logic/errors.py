"""Errores del dominio de ChessLab.

Capa ``business_logic``. Este módulo no importa Flask, SQLAlchemy ni nada de
``interface``/``persistence``: por eso la lógica se puede probar sin servidor y
sin base de datos.

Decisión de diseño: **el dominio no conoce HTTP**. Aquí no hay atributos
``codigo_http`` ni ``status``. La capa ``interface`` traduce cada tipo a su
código con un único ``errorhandler``: ``EntradaInvalidaError`` -> 400,
``NoEncontradoError`` -> 404. Si el código HTTP viviera aquí, la lógica dejaría
de ser reutilizable desde pytest, desde un script o desde una consola.

Decisión de diseño: ``ErrorDominio`` hereda de ``Exception`` y **no** de
``ValueError``. Heredar de ``ValueError`` haría que un ``except ValueError``
ajeno (por ejemplo, de una conversión de ``int``) atrape también errores de
ajedrez, mezclando fallos de programación con reglas del juego.

Jerarquía::

    ErrorDominio
    ├── NoEncontradoError                  -> 404
    └── EntradaInvalidaError               -> 400
        ├── JugadaIlegalError
        │   └── PartidaTerminadaError
        ├── FenInvalidoError
        ├── CsvInvalidoError
        └── RespuestaInvalidaError

Se captura siempre por el tipo más general que convenga: la ruta que recibe una
jugada captura ``JugadaIlegalError``; el ``errorhandler`` global captura
``ErrorDominio``.
"""

from __future__ import annotations

__all__ = [
    "CsvInvalidoError",
    "EntradaInvalidaError",
    "ErrorDominio",
    "FenInvalidoError",
    "JugadaIlegalError",
    "NoEncontradoError",
    "PartidaTerminadaError",
    "RespuestaInvalidaError",
]


class ErrorDominio(Exception):
    """Raíz de todos los errores de negocio de ChessLab.

    Que todos compartan una raíz permite a la interfaz traducirlos a HTTP en un
    solo sitio sin enumerar cada caso: cualquier ``ErrorDominio`` que no tenga
    un tratamiento más específico se responde como error de negocio.
    """


class NoEncontradoError(ErrorDominio):
    """Se pidió algo que no existe (una partida, un ejercicio, una apertura).

    La lanzan los almacenamientos en lugar de inventar sus propios errores, de
    modo que el controlador capture siempre el mismo tipo venga el dato de
    SQLite o de JSON. La interfaz lo traduce a 404.

    Ejemplo:
        >>> raise NoEncontradoError("No existe la partida 7")
    """


class EntradaInvalidaError(ErrorDominio):
    """El usuario envió datos que el dominio no puede aceptar (HTTP 400).

    Es la raíz de los errores "culpa de quien llama": jugada ilegal, FEN
    malformado, CSV malformado o respuesta de entrenamiento inválida. Se
    separa de ``NoEncontradoError`` porque el cliente debe reaccionar distinto:
    corregir el dato (400) frente a elegir otro recurso (404).
    """


class JugadaIlegalError(EntradaInvalidaError):
    """Se intentó una jugada que no cumple las reglas del ajedrez.

    Incluye mover una pieza que no puede ir a esa casilla, dejar el rey propio
    en jaque, mover en el turno del rival o pedir una promoción imposible.

    La ruta ``POST /partidas/<id>/jugada`` lo captura y responde 400 **sin
    romper la partida**: el tablero queda como estaba y el usuario puede
    intentar otra jugada.
    """


class PartidaTerminadaError(JugadaIlegalError):
    """Se intentó jugar en una partida que ya terminó (mate, tablas o abandono).

    Hereda de ``JugadaIlegalError`` a propósito: para el cliente HTTP sigue
    siendo una jugada inválida (400), pero el dominio distingue el motivo para
    poder mostrar un mensaje distinto.
    """


class FenInvalidoError(EntradaInvalidaError):
    """El texto recibido no es un FEN válido o describe una posición imposible.

    Lo lanza el adaptador de FEN (``persistence/fen_io.py``) al leer un
    ejercicio o al importar una posición. Es un error de entrada (400), no de
    almacenamiento: el FEN llegó del usuario.
    """


class CsvInvalidoError(EntradaInvalidaError):
    """El archivo CSV de importación no tiene el formato esperado.

    Cubre cabeceras faltantes, columnas de más/menos y valores no numéricos en
    la evaluación. Lo lanza el adaptador de CSV antes de tocar la base de
    datos, para no dejar importaciones a medias.
    """


class RespuestaInvalidaError(EntradaInvalidaError):
    """La respuesta de un ejercicio de entrenamiento no es válida.

    Se lanza cuando la jugada enviada a ``POST /entrenar/<id>/respuesta`` no es
    legal en la posición del ejercicio o cuando el ejercicio ya no toca
    repasar hoy. Es distinta de ``JugadaIlegalError`` para que la interfaz
    pueda responder con el estado actualizado del mazo.
    """

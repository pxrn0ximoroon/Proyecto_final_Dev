"""Entidades del dominio de ChessLab.

Orden de lectura (cada módulo solo importa de los anteriores)::

    color  ->  posicion  ->  pieza  ->  movimiento  ->  tablero  ->  partida

``color`` y ``posicion`` son valores; ``pieza`` es la jerarquía de piezas;
``movimiento`` une origen, destino y promoción; ``tablero`` aplica las reglas
completas; ``partida`` añade turno, historial y resultado.

Por ahora se reexporta lo que ya existe (hasta ``partida``). ``Ejercicio`` se
añadirá al paquete cuando esté implementado y probado, para no dejar ``imports``
que fallen a mitad de una tarea.
"""

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.jugada import ErrorJugada, Jugada, TipoClasificacion
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.notacion import a_san
from app.business_logic.entidades.partida import EstadoPartida, Partida
from app.business_logic.entidades.pieza import (
    Alfil,
    Caballo,
    Dama,
    Peon,
    Pieza,
    Rey,
    Torre,
    clase_de_pieza,
)
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import Tablero

__all__ = [
    "Alfil",
    "Caballo",
    "Color",
    "Dama",
    "ErrorJugada",
    "EstadoPartida",
    "Jugada",
    "Movimiento",
    "Partida",
    "Peon",
    "Pieza",
    "Posicion",
    "Rey",
    "Tablero",
    "TipoClasificacion",
    "Torre",
    "a_san",
    "clase_de_pieza",
]

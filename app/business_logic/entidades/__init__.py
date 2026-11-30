"""Entidades del dominio de ChessLab.

Orden de lectura (cada módulo solo importa de los anteriores)::

    color  ->  posicion  ->  pieza  ->  movimiento  ->  tablero  ->  partida

``color`` y ``posicion`` son valores; ``pieza`` es la jerarquía de piezas;
``movimiento`` une origen, destino y promoción; ``tablero`` aplica las reglas
completas; ``partida`` añade turno, historial y resultado.

Por ahora se reexporta todo lo que existe. Si el paquete crece, se puede partir,
pero mantiene un único punto de importación para el resto de capas.
"""

from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.ejercicio import Ejercicio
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
    "Apertura",
    "Caballo",
    "Color",
    "Dama",
    "Ejercicio",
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

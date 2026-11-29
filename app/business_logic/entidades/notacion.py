"""Notación algebraica abreviada (SAN): convertir un movimiento en texto.

El SAN es el formato estándar que se muestra en el historial y que se guarda en
la base (``Jugada.san``): ``e4``, ``Nf3``, ``exd5``, ``O-O``, ``e8=Q``,
``Qh4#``.

Tres detalles que se olvidan y que aquí están resueltos:

1. **Desambiguación**: si dos piezas iguales pueden ir a la misma casilla, hay
   que decir cuál se mueve. Se usa la columna si basta, si no la fila, y si no
   las dos (``Qh4e1``).
2. **Captura al paso**: se escribe como una captura normal (``exd6``), aunque
   la casilla de destino esté vacía.
3. **Sufijo de jaque/mate**: se calcula aplicando la jugada sobre un clon y
   mirando si el rival queda en jaque y sin jugadas. No se puede adivinar desde
   la geometría del movimiento.
"""

from __future__ import annotations

from app.business_logic.entidades.pieza import Peon, Pieza, Rey
from app.business_logic.entidades.posicion import COLUMNAS
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.errors import ErrorDominio

__all__ = ["a_san"]


def a_san(tablero: Tablero, movimiento: Movimiento) -> str:
    """Devuelve el SAN de un movimiento **legal** en esa posición.

    Se llama antes de aplicar la jugada: hace falta la posición de origen para
    saber qué pieza se mueve, si es captura y qué otras piezas podían ir al
    mismo destino.
    """
    pieza = tablero.obtener(movimiento.origen)
    if pieza is None:
        raise ErrorDominio(f"No hay pieza en {movimiento.origen.notacion}.")

    if isinstance(pieza, Rey) and movimiento.es_enroque:
        base = "O-O" if movimiento.destino.columna == 6 else "O-O-O"
    else:
        base = _base_sin_sufijo(tablero, pieza, movimiento)

    return base + _sufijo_de_jaque(tablero, movimiento, pieza)


def _base_sin_sufijo(tablero: Tablero, pieza: Pieza, movimiento: Movimiento) -> str:
    """Parte del SAN sin el ``+``/``#`` final."""
    destino = movimiento.destino.notacion

    # Captura: hay pieza en el destino, o es un peón que cambia de columna
    # (captura al paso, donde el destino está vacío).
    es_captura = tablero.en_juego(movimiento.destino) or (
        isinstance(pieza, Peon) and movimiento.origen.columna != movimiento.destino.columna
    )

    if isinstance(pieza, Peon):
        # El peón no lleva letra: si captura, se escribe la columna de origen.
        base = f"{COLUMNAS[movimiento.origen.columna]}x{destino}" if es_captura else destino
        if movimiento.promocion is not None:
            base += f"={movimiento.promocion.LETRA}"
        return base

    desambiguacion = _desambiguacion(tablero, pieza, movimiento)
    return f"{pieza.LETRA}{desambiguacion}{'x' if es_captura else ''}{destino}"


def _desambiguacion(tablero: Tablero, pieza: Pieza, movimiento: Movimiento) -> str:
    """Texto que distingue esta pieza de otra igual que puede ir al mismo sitio.

    Regla estándar: se intenta la columna de origen; si las dos piezas están en
    la misma columna, se usa la fila; si tampoco basta, las dos cosas.
    """
    origenes = {
        otro.origen
        for otro in tablero.movimientos_legales(pieza.color)
        if otro.destino == movimiento.destino
        and type(tablero.obtener(otro.origen)) is type(pieza)
    }
    origenes.discard(movimiento.origen)
    if not origenes:
        return ""

    origen = movimiento.origen
    if all(otro.columna != origen.columna for otro in origenes):
        return COLUMNAS[origen.columna]
    if all(otro.fila != origen.fila for otro in origenes):
        return str(origen.fila + 1)
    return f"{COLUMNAS[origen.columna]}{origen.fila + 1}"


def _sufijo_de_jaque(tablero: Tablero, movimiento: Movimiento, pieza: Pieza) -> str:
    """``"#"`` si da jaque mate, ``"+"`` si da jaque y ``""`` si no."""
    simulacion = tablero.clonar()
    simulacion._aplicar(movimiento)
    contrario = pieza.color.contrario

    if not simulacion.esta_en_jaque(contrario):
        return ""
    if not simulacion.movimientos_legales(contrario):
        return "#"
    return "+"

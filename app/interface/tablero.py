"""Conversión del ``Tablero`` de dominio a algo que Jinja pueda dibujar.

La plantilla no debería saber de ``Posicion`` ni de ``Pieza``: recibe una lista
de filas (de la 8 a la 1) con celdas ya resueltas. Así el HTML es tonto y toda
la lógica de orientación/colores vive aquí, que se puede probar sin Flask.

Orientación: las blancas abajo. El FEN y ``Posicion`` cuentan filas desde 0
(fila 1) hasta 7 (fila 8), así que se recorre de 7 a 0. La columna 0 es la
``a`` y se recorre de izquierda a derecha.
"""

from __future__ import annotations

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import Tablero

__all__ = ["GLIFOS", "tablero_para_plantilla"]

# Glifos Unicode por letra de FEN. Se separan por color porque la misma letra
# tiene dos símbolos distintos (♙/♟). El navegador necesita una fuente con
# símbolos de ajedrez; la hoja de estilos pide una lista de fuentes habituales.
GLIFOS: dict[Color, dict[str, str]] = {
    Color.BLANCO: {
        "P": "♙",
        "N": "♘",
        "B": "♗",
        "R": "♖",
        "Q": "♕",
        "K": "♔",
    },
    Color.NEGRO: {
        "P": "♟",
        "N": "♞",
        "B": "♝",
        "R": "♜",
        "Q": "♛",
        "K": "♚",
    },
}


def tablero_para_plantilla(
    tablero: Tablero,
    turno: Color,
    ultima: Movimiento | None = None,
) -> dict[str, object]:
    """Devuelve ``{"filas": [...], "turno": ..., "en_jaque": ...}``.

    Cada celda es un diccionario con ``notacion``, ``pieza`` (glifo o cadena
    vacía), ``color_pieza`` (``"blanco"``/``"negro"``/``None``), ``oscura`` y
    ``resaltada``. ``resaltada`` marca origen y destino de la última jugada para
    que el usuario vea qué se movió.
    """
    filas: list[list[dict[str, object]]] = []
    for fila in range(7, -1, -1):
        celdas: list[dict[str, object]] = []
        for columna in range(8):
            posicion = Posicion(columna, fila)
            pieza = tablero.obtener(posicion)
            celdas.append(
                {
                    "notacion": posicion.notacion,
                    "pieza": (
                        GLIFOS[pieza.color][pieza.LETRA] if pieza is not None else ""
                    ),
                    "color_pieza": pieza.color.value if pieza is not None else None,
                    "oscura": (columna + fila) % 2 == 0,
                    "resaltada": (
                        ultima is not None
                        and posicion in (ultima.origen, ultima.destino)
                    ),
                }
            )
        filas.append(celdas)

    return {
        "filas": filas,
        "turno": turno,
        "en_jaque": tablero.esta_en_jaque(turno),
    }

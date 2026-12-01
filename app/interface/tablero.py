"""Conversión del ``Tablero`` de dominio a algo que Jinja y el 3D puedan dibujar.

Regla de oro de esta capa: **no reimplementa reglas**. Solo lee el estado que ya
calculó ``business_logic`` (tablero, turno, jaque, jugadas legales) y lo deja en
diccionarios/JSON. La vista 3D consume ``estado_para_json``; el tablero de
respaldo sin WebGL consume las mismas ``filas``.

Orientación: las blancas abajo. El FEN y ``Posicion`` cuentan filas desde 0
(fila 1) hasta 7 (fila 8), así que se recorre de 7 a 0. La columna 0 es la
``a`` y se recorre de izquierda a derecha.

El campo ``codigo`` de cada celda es la letra FEN con su caja (``"P"`` blanca,
``"p"`` negra) o cadena vacía. Es lo que usa el renderizador para saber qué
pieza construir; ``pieza`` sigue siendo el glifo Unicode del tablero 2D.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import Tablero

if TYPE_CHECKING:
    from app.business_logic.entidades.partida import Partida

__all__ = [
    "GLIFOS",
    "capturadas_de",
    "estado_para_json",
    "tablero_para_plantilla",
]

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


def _filas(tablero: Tablero, ultima: Movimiento | None) -> list[list[dict[str, object]]]:
    """Filas de la 8 a la 1 con todo lo que necesitan las dos vistas."""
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
                    "codigo": pieza.letra_fen if pieza is not None else "",
                    "color_pieza": pieza.color.value if pieza is not None else None,
                    "oscura": (columna + fila) % 2 == 0,
                    "resaltada": (
                        ultima is not None
                        and posicion in (ultima.origen, ultima.destino)
                    ),
                }
            )
        filas.append(celdas)
    return filas


def tablero_para_plantilla(
    tablero: Tablero,
    turno: Color,
    ultima: Movimiento | None = None,
) -> dict[str, object]:
    """Devuelve ``{"filas": [...], "turno": ..., "en_jaque": ...}``.

    Cada celda es un diccionario con ``notacion``, ``pieza`` (glifo o cadena
    vacía), ``codigo`` (letra FEN), ``color_pieza``, ``oscura`` y ``resaltada``.
    """
    return {
        "filas": _filas(tablero, ultima),
        "turno": turno,
        "en_jaque": tablero.esta_en_jaque(turno),
    }


def _movimiento_json(movimiento: Movimiento) -> dict[str, object]:
    return {
        "origen": movimiento.origen.notacion,
        "destino": movimiento.destino.notacion,
        "promocion": (
            movimiento.promocion.LETRA
            if movimiento.promocion is not None
            else None
        ),
        "notacion": movimiento.notacion,
    }


def capturadas_de(partida: Partida) -> dict[str, list[dict[str, object]]]:
    """Piezas capturadas por cada bando, reconstruidas desde el historial.

    ``Partida`` no guarda la lista de capturas: guarda las jugadas. Se vuelven a
    aplicar sobre una copia del tablero inicial (API pública de ``Tablero``) y
    se recoge lo que devuelve ``aplicar``. No se decide ninguna regla aquí.
    """
    capturadas: dict[str, list[dict[str, object]]] = {
        Color.BLANCO.value: [],
        Color.NEGRO.value: [],
    }
    tablero = partida.tablero_inicial
    for jugada in partida.jugadas:
        pieza = tablero.aplicar(jugada.movimiento)
        if pieza is None:
            continue
        capturadas[pieza.color.contrario.value].append(
            {"letra": pieza.LETRA, "color": pieza.color.value, "valor": pieza.valor}
        )
    return capturadas


def estado_para_json(partida: Partida) -> dict[str, object]:
    """Instantánea completa para la vista 3D y para ``GET .../estado``.

    Todo lo que puede cambiar tras una jugada va aquí: posición, turno, jaque,
    estado, resultado, movimientos legales (con la promoción ya expandida) y
    el historial que se pinta en el panel lateral.
    """
    ultima = partida.ultima_jugada
    movimiento_ultimo = ultima.movimiento if ultima is not None else None
    capturadas = capturadas_de(partida)
    puntos_blanco = sum(int(item["valor"]) for item in capturadas[Color.BLANCO.value])
    puntos_negro = sum(int(item["valor"]) for item in capturadas[Color.NEGRO.value])

    return {
        "id": partida.id,
        "turno": partida.turno.value,
        "turno_letra": partida.turno.letra_fen,
        "turno_nombre": partida.turno.nombre_legible,
        "en_jaque": partida.tablero.esta_en_jaque(partida.turno),
        "estado": partida.estado.value,
        "resultado": partida.resultado,
        "terminada": partida.esta_terminada,
        "ganador": partida.ganador.value if partida.ganador is not None else None,
        "ganador_nombre": (
            partida.ganador.nombre_legible if partida.ganador is not None else None
        ),
        "filas": _filas(partida.tablero, movimiento_ultimo),
        "movimientos": [
            _movimiento_json(movimiento)
            for movimiento in partida.movimientos_disponibles()
        ],
        "ultima": (
            {
                "origen": movimiento_ultimo.origen.notacion,
                "destino": movimiento_ultimo.destino.notacion,
                "san": ultima.san,
            }
            if movimiento_ultimo is not None
            else None
        ),
        "historial": [
            {
                "numero": jugada.numero,
                "color": jugada.color.value,
                "san": jugada.san,
                "notacion": jugada.movimiento.notacion,
            }
            for jugada in partida.jugadas
        ],
        "capturadas": capturadas,
        "material": {
            "blanco": puntos_blanco,
            "negro": puntos_negro,
            "ventaja": puntos_blanco - puntos_negro,
        },
    }

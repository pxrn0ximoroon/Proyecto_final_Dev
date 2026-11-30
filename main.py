"""Punto de entrada de ChessLab para desarrollo.

Arma las tres piezas: almacenamiento, controlador e interfaz. Hoy usa
``MemoriaStorage`` porque ``SQLiteStorage`` está bloqueado por la entidad
``Apertura``; cuando Andres la entregue, basta cambiar una línea:

    from app.persistence.sqlite import SQLiteStorage
    controlador = crear_controlador(SQLiteStorage("data/chesslab.db"))

El FEN se inyecta aquí, no dentro de la interfaz: el controlador recibe un
decodificador ``str -> Tablero`` y un codificador ``(Tablero, Color) -> str``,
y la vista de entrenamiento recibe el lector completo (tablero + turno) para
dibujar el tablero de cada ejercicio.
"""

from __future__ import annotations

import os

from app.business_logic.controller import PartidaController
from app.business_logic.ports import BaseStorage
from app.interface import crear_app
from app.persistence.fen_io import escribir_fen, leer_fen
from app.persistence.memoria import MemoriaStorage


def crear_controlador(storage: BaseStorage | None = None) -> PartidaController:
    """Controlador con FEN conectado a ``persistence/fen_io.py``.

    ``de_fen`` descarta el turno porque el controlador solo lo usa para validar
    la legalidad de una respuesta; el turno sí se conserva al escribir FEN.
    """
    return PartidaController(
        storage=storage if storage is not None else MemoriaStorage(),
        de_fen=lambda texto: leer_fen(texto)[0],
        a_fen=escribir_fen,
    )


def crear_aplicacion(storage: BaseStorage | None = None):
    """Aplicación Flask lista para ``app.run`` o para un cliente de pruebas."""
    controlador = crear_controlador(storage)
    return crear_app(controlador, leer_fen=leer_fen)


app = crear_aplicacion()


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=os.environ.get("CHESSLAB_DEBUG") == "1",
    )

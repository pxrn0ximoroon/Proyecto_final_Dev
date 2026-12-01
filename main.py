"""Punto de entrada de ChessLab.

Arma las tres piezas: almacenamiento, controlador e interfaz. Por defecto usa
``SQLiteStorage`` sobre ``data/chesslab.db``, así que las partidas sobreviven al
reinicio. ``CHESSLAB_STORAGE=memoria`` permite volver al adaptador volátil para
una demo o una prueba sin tocar código:

    $env:CHESSLAB_STORAGE="memoria"; python main.py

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
from app.persistence.csv_io import leer_partidas_csv
from app.persistence.fen_io import escribir_fen, leer_fen
from app.persistence.json_store import JsonStorage
from app.persistence.memoria import MemoriaStorage
from app.persistence.pgn_io import exportar_pgn
from app.persistence.sqlite import SQLiteStorage

RUTA_SQLITE = "data/chesslab.db"
RUTA_JSON = "data/chesslab.json"


def crear_storage() -> BaseStorage:
    """Elige el adaptador según el entorno; SQLite es el valor por defecto."""
    modo = os.environ.get("CHESSLAB_STORAGE", "sqlite").strip().lower()
    if modo in {"memoria", "memory"}:
        return MemoriaStorage()
    if modo == "json":
        return JsonStorage(os.environ.get("CHESSLAB_DB", RUTA_JSON))
    if modo != "sqlite":
        raise ValueError(
            f"CHESSLAB_STORAGE desconocido: {modo!r}. Usa sqlite, json o memoria."
        )
    return SQLiteStorage(os.environ.get("CHESSLAB_DB", RUTA_SQLITE))


def crear_controlador(storage: BaseStorage | None = None) -> PartidaController:
    """Controlador con FEN conectado a ``persistence/fen_io.py``.

    ``de_fen`` descarta el turno porque el controlador solo lo usa para validar
    la legalidad de una respuesta; el turno sí se conserva al escribir FEN.
    """
    return PartidaController(
        storage=storage if storage is not None else crear_storage(),
        de_fen=lambda texto: leer_fen(texto)[0],
        a_fen=escribir_fen,
    )


def crear_aplicacion(storage: BaseStorage | None = None):
    """Aplicación Flask lista para ``app.run`` o para un cliente de pruebas."""
    controlador = crear_controlador(storage)
    return crear_app(
        controlador,
        leer_fen=leer_fen,
        leer_csv=leer_partidas_csv,
        exportar_pgn=exportar_pgn,
    )


app = crear_aplicacion()


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("CHESSLAB_PORT", "5000")),
        debug=os.environ.get("CHESSLAB_DEBUG") == "1",
    )

"""Fábrica de la aplicación Flask.

No hay una ``app`` global: se construye con ``crear_app(controlador)`` y se le
inyecta el controlador ya armado. Eso permite probar la interfaz con un
``FakeStorage`` sin base de datos y cambiar el almacenamiento (memoria, SQLite o
JSON) sin tocar una sola ruta.

Los errores del dominio se traducen a HTTP en **un solo sitio**:

======================  =====
``NoEncontradoError``   404
``EntradaInvalidaError`` 400
``ErrorDominio``        400
======================  =====

Si la petición pide JSON se devuelve JSON; si es una página, una plantilla de
error. Ni las rutas ni las plantillas repiten ese mapeo.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import date
from typing import Any

from flask import Flask, jsonify, render_template, request

from app.business_logic.controller import PartidaController
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import EntradaInvalidaError, ErrorDominio, NoEncontradoError

from .routes import bp

__all__ = ["crear_app"]

LecturaFen = Callable[[str], tuple[Tablero, Color]]
LecturaCsv = Callable[..., list[Any]]
ExportarPgn = Callable[[Any], str]


def _quiere_json() -> bool:
    return request.is_json or request.accept_mimetypes.best == "application/json"


def _respuesta_error(error: Exception, codigo: int, titulo: str):
    """Página de error o JSON, según lo que espere el cliente."""
    if _quiere_json():
        return jsonify(error=str(error), codigo=codigo), codigo
    return (
        render_template(
            "error.html",
            codigo=codigo,
            titulo=titulo,
            mensaje=str(error),
        ),
        codigo,
    )


def _registrar_errores(app: Flask) -> None:
    @app.errorhandler(NoEncontradoError)
    def _no_encontrado(error: NoEncontradoError):
        return _respuesta_error(error, 404, "No encontrado")

    @app.errorhandler(EntradaInvalidaError)
    def _entrada_invalida(error: EntradaInvalidaError):
        return _respuesta_error(error, 400, "Entrada inválida")

    @app.errorhandler(ErrorDominio)
    def _error_dominio(error: ErrorDominio):
        return _respuesta_error(error, 400, "Error de negocio")

    @app.errorhandler(404)
    def _no_existe(error: Any):
        return _respuesta_error(error, 404, "Página no encontrada")

    @app.errorhandler(405)
    def _metodo_no_permitido(error: Any):
        return _respuesta_error(error, 405, "Método no permitido")


def crear_app(
    controlador: PartidaController,
    leer_fen: LecturaFen | None = None,
    leer_csv: LecturaCsv | None = None,
    hoy: date | None = None,
    exportar_pgn: ExportarPgn | None = None,
) -> Flask:
    """Construye la aplicación Flask con el controlador inyectado.

    Parámetros
    ----------
    controlador:
        Instancia de ``PartidaController`` ya conectada a un ``BaseStorage``.
    leer_fen:
        Lector opcional ``FEN -> (Tablero, Color)``. Solo se usa para dibujar
        el tablero de los ejercicios; si falta, la página de entrenamiento
        muestra el FEN como texto. Se inyecta desde ``main.py`` con
        ``persistence.fen_io.leer_fen``.
    leer_csv:
        Lector opcional ``(texto, hoy=...) -> list[PartidaImportada]`` para la
        vista de importación. Se inyecta desde ``main.py`` con
        ``persistence.csv_io.leer_partidas_csv``.
    hoy:
        Fecha que la importación CSV usa cuando una fila deja ``fecha`` vacía.
        Se inyecta en las pruebas para que el resultado no dependa del día en
        que se ejecutan; en producción se omite y el lector usa ``date.today``.
    exportar_pgn:
        Exportador opcional ``Partida -> str`` para ``GET /exportar/<id>``.
        Se inyecta desde ``main.py`` con ``persistence.pgn_io.exportar_pgn``;
        si falta, la ruta responde con un error de dominio explicativo.
    """
    app = Flask(__name__)
    app.config.from_mapping(
        # En desarrollo alcanza un valor fijo; en producción se define
        # CHESSLAB_SECRET_KEY. Flask lo exige para firmar la cookie de ``flash``.
        SECRET_KEY=os.environ.get("CHESSLAB_SECRET_KEY", "chesslab-desarrollo"),
    )

    app.extensions["chesslab_controlador"] = controlador
    app.extensions["chesslab_leer_fen"] = leer_fen
    app.extensions["chesslab_leer_csv"] = leer_csv
    app.extensions["chesslab_hoy"] = hoy
    app.extensions["chesslab_exportar_pgn"] = exportar_pgn

    app.register_blueprint(bp)
    _registrar_errores(app)
    return app

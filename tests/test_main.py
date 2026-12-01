"""Pruebas del cableado de ``main.py``.

El módulo crea una ``app`` al importarse; el test fuerza ``memoria`` antes de
importarlo para que la suite no escriba ``data/chesslab.db``. Después se
comprueba que ``crear_storage`` respeta la variable de entorno y que la
aplicación sigue funcionando con un adaptador inyectado.
"""

from __future__ import annotations

import os

os.environ.setdefault("CHESSLAB_STORAGE", "memoria")

import main  # noqa: E402  (tiene que venir después de fijar el entorno)

import pytest  # noqa: E402
from flask import Flask  # noqa: E402

from app.business_logic.ports import BaseStorage  # noqa: E402
from app.persistence.json_store import JsonStorage  # noqa: E402
from app.persistence.memoria import MemoriaStorage  # noqa: E402
from app.persistence.pgn_io import exportar_pgn  # noqa: E402
from app.persistence.sqlite import SQLiteStorage  # noqa: E402


def test_la_app_global_esta_construida():
    assert isinstance(main.app, Flask)
    assert "chesslab_controlador" in main.app.extensions


def test_crear_storage_por_defecto_es_sqlite(monkeypatch, tmp_path):
    monkeypatch.delenv("CHESSLAB_STORAGE", raising=False)
    monkeypatch.setenv("CHESSLAB_DB", str(tmp_path / "chesslab.db"))

    storage = main.crear_storage()

    assert isinstance(storage, SQLiteStorage)
    assert (tmp_path / "chesslab.db").exists()


def test_crear_storage_acepta_memoria_json_y_rechaza_lo_demas(monkeypatch, tmp_path):
    monkeypatch.setenv("CHESSLAB_STORAGE", "memoria")
    assert isinstance(main.crear_storage(), MemoriaStorage)

    monkeypatch.setenv("CHESSLAB_STORAGE", "json")
    monkeypatch.setenv("CHESSLAB_DB", str(tmp_path / "chesslab.json"))
    assert isinstance(main.crear_storage(), JsonStorage)

    monkeypatch.setenv("CHESSLAB_STORAGE", "otro")
    with pytest.raises(ValueError, match="CHESSLAB_STORAGE desconocido"):
        main.crear_storage()


def test_crear_aplicacion_con_storage_inyectado(tmp_path):
    storage = SQLiteStorage(tmp_path / "inyectada.db")
    app = main.crear_aplicacion(storage)

    cliente = app.test_client()
    respuesta = cliente.get("/")

    assert respuesta.status_code == 200
    assert isinstance(app.extensions["chesslab_controlador"]._storage, BaseStorage)


def test_crear_aplicacion_inyecta_el_exportador_pgn(tmp_path):
    storage = SQLiteStorage(tmp_path / "exportar.db")
    app = main.crear_aplicacion(storage)

    assert app.extensions["chesslab_exportar_pgn"] is exportar_pgn

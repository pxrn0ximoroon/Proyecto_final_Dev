"""Capa de interfaz: rutas Flask, plantillas y validación de entrada.

Solo depende de ``business_logic`` (controlador, entidades y errores). No
importa SQLAlchemy ni módulos de ``persistence``: el almacenamiento y el lector
de FEN se inyectan desde ``main.py``.
"""

from __future__ import annotations

from .app import crear_app

__all__ = ["crear_app"]

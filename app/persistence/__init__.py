"""Capa de persistencia de ChessLab.

Aquí viven los adaptadores de ``BaseStorage`` (SQLite y JSON) y las
utilidades de serialización (FEN y CSV). Esta capa depende de
``business_logic``; nunca al revés. No importa Flask ni nada de ``interface``.

Los modelos ORM de ``models.py`` son un detalle interno: no salen de este
paquete. El resto del programa trabaja con entidades de dominio.
"""

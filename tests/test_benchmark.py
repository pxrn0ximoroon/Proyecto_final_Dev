"""Prueba de humo del benchmark (no se mide rendimiento, solo que funcione)."""

from __future__ import annotations

from app.utilities.benchmark_hilos import medir, posicion_de_trabajo


def test_la_posicion_de_trabajo_tiene_una_jugada_legal():
    tablero, _, movimiento = posicion_de_trabajo()
    assert tablero.es_legal(movimiento)


def test_medir_devuelve_un_tiempo_positivo():
    assert medir(hilos=1, tareas=1, profundidad=1) > 0

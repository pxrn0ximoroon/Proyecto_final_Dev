"""Benchmark de concurrencia: análisis con 1 hilo frente a N hilos.

La guía del curso pide **medir** la ganancia de paralelizar el análisis, no
suponerla. El análisis (``Clasificador`` -> ``Motor``) es CPU puro en Python,
así que el GIL puede hacer que añadir hilos **no** acelere nada. Este script
lanza la misma carga con distinto número de hilos y muestra la tabla.

Uso::

    python -m app.utilities.benchmark_hilos
    python -m app.utilities.benchmark_hilos --hilos 1,2,4,8 --tareas 16 --repeticiones 3

Nota para el informe: la conclusión honesta suele ser "los hilos no aceleran
cálculo de CPU; sirven para que la petición HTTP responda mientras el análisis
corre en segundo plano". Si se quisiera ganancia real habría que usar procesos
(``multiprocessing``) o mover el cálculo a una extensión en C.
"""

from __future__ import annotations

import argparse
import platform
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from app.business_logic.clasificador import Clasificador
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import ErrorDominio

__all__ = ["clasificar_una_vez", "ejecutar", "medir", "posicion_de_trabajo"]

# Apertura italiana: 1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5 4.c3 Nf6, con las blancas
# a punto de jugar d4. Se construye jugando (no con un FEN) para no depender de
# la capa de persistencia, que es la que sabe leer FEN.
_SECUENCIA = (
    ("e2", "e4"),
    ("e7", "e5"),
    ("g1", "f3"),
    ("b8", "c6"),
    ("f1", "c4"),
    ("f8", "c5"),
    ("c2", "c3"),
    ("g8", "f6"),
)
_MOVIMIENTO_A_CLASIFICAR = ("d2", "d4")


def posicion_de_trabajo() -> tuple[Tablero, Color, Movimiento]:
    """Posición de la carga y la jugada que se clasifica en cada tarea."""
    tablero = Tablero.posicion_inicial()
    turno = Color.BLANCO
    for origen, destino in _SECUENCIA:
        movimiento = Movimiento(Posicion.desde_notacion(origen), Posicion.desde_notacion(destino))
        if not tablero.es_legal(movimiento):
            raise ErrorDominio(f"Secuencia de benchmark inválida: {origen}-{destino}.")
        tablero.aplicar(movimiento)
        turno = turno.contrario

    a_clasificar = Movimiento(
        Posicion.desde_notacion(_MOVIMIENTO_A_CLASIFICAR[0]),
        Posicion.desde_notacion(_MOVIMIENTO_A_CLASIFICAR[1]),
    )
    return tablero, turno, a_clasificar


def clasificar_una_vez(
    tablero: Tablero,
    movimiento: Movimiento,
    color: Color,
    profundidad: int = 2,
) -> None:
    """Una unidad de trabajo: clasificar una jugada (lo que hace el análisis)."""
    Clasificador().clasificar(tablero, movimiento, color, profundidad)


def medir(hilos: int, tareas: int, profundidad: int = 2) -> float:
    """Tiempo de pared (segundos) para hacer ``tareas`` clasificaciones."""
    tablero, color, movimiento = posicion_de_trabajo()

    def tarea(_: int) -> None:
        clasificar_una_vez(tablero, movimiento, color, profundidad)

    inicio = time.perf_counter()
    with ThreadPoolExecutor(max_workers=max(1, hilos)) as pool:
        list(pool.map(tarea, range(tareas)))
    return time.perf_counter() - inicio


def ejecutar(
    hilos: list[int],
    tareas: int,
    profundidad: int,
    repeticiones: int,
) -> list[tuple[int, float]]:
    """Mide cada configuración y se queda con el mejor tiempo de cada una."""
    resultados: list[tuple[int, float]] = []
    for numero in hilos:
        mejor = min(medir(numero, tareas, profundidad) for _ in range(max(1, repeticiones)))
        resultados.append((numero, mejor))
    return resultados


def _imprimir(resultados: list[tuple[int, float]], tareas: int, profundidad: int) -> None:
    base = next((tiempo for numero, tiempo in resultados if numero == 1), None)
    print(f"Python {platform.python_version()} en {sys.platform}")
    print(f"Tareas: {tareas} clasificaciones a profundidad {profundidad}\n")
    print(f"{'Hilos':>6}  {'Tiempo (s)':>11}  {'Speedup':>8}")
    print("-" * 30)
    for numero, tiempo in resultados:
        speedup = (base / tiempo) if base else 0.0
        print(f"{numero:>6}  {tiempo:>11.3f}  {speedup:>7.2f}x")
    print()

    mejor_speedup = max((base / tiempo) for _, tiempo in resultados) if base else 0.0
    if mejor_speedup < 1.3:
        print(
            "Conclusión: añadir hilos NO acelera el análisis (GIL). Sirven para\n"
            "que la petición responda enseguida mientras el cálculo corre aparte."
        )
    else:
        print(
            f"Conclusión: se observa algo de ganancia (hasta {mejor_speedup:.2f}x);\n"
            "conviene repetir la medición con más tareas para confirmarla."
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark de hilos del análisis.")
    parser.add_argument("--hilos", default="1,2,4", help="lista separada por comas")
    parser.add_argument("--tareas", type=int, default=12)
    parser.add_argument("--profundidad", type=int, default=2)
    parser.add_argument("--repeticiones", type=int, default=2)
    args = parser.parse_args(argv)

    hilos = [int(valor) for valor in args.hilos.split(",") if valor.strip()]
    resultados = ejecutar(hilos, args.tareas, args.profundidad, args.repeticiones)
    _imprimir(resultados, args.tareas, args.profundidad)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

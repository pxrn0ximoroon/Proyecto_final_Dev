"""``BaseStorage`` en memoria para probar el controlador sin base de datos.

Guarda copias profundas para que el controlador no pueda "hacer trampa"
compartiendo objetos con el almacenamiento: si lee y escribe, tiene que pasar
por el mismo camino que con SQLite o JSON.
"""

from __future__ import annotations

import copy
from datetime import date
from typing import TYPE_CHECKING

from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.partida import Partida
from app.business_logic.errors import NoEncontradoError
from app.business_logic.ports import BaseStorage

if TYPE_CHECKING:
    from app.business_logic.entidades.apertura import Apertura

__all__ = ["FakeStorage"]


class FakeStorage(BaseStorage):
    """Implementación mínima del puerto, en diccionarios y con ids propios."""

    def __init__(self) -> None:
        self._partidas: dict[int, Partida] = {}
        self._ejercicios: dict[int, Ejercicio] = {}
        self._siguiente_partida = 1
        self._siguiente_ejercicio = 1

    # ------------------------------------------------------------------
    # Partidas
    # ------------------------------------------------------------------
    def guardar_partida(self, partida: Partida) -> int:
        if partida.id is None:
            partida.id = self._siguiente_partida
            self._siguiente_partida += 1
        self._partidas[partida.id] = copy.deepcopy(partida)
        return partida.id

    def obtener_partida(self, partida_id: int) -> Partida:
        if partida_id not in self._partidas:
            raise NoEncontradoError(f"No existe la partida {partida_id}.")
        return copy.deepcopy(self._partidas[partida_id])

    def listar_partidas(self) -> list[Partida]:
        ordenadas = sorted(self._partidas.values(), key=lambda p: p.fecha, reverse=True)
        return [copy.deepcopy(partida) for partida in ordenadas]

    def eliminar_partida(self, partida_id: int) -> bool:
        return self._partidas.pop(partida_id, None) is not None

    # ------------------------------------------------------------------
    # Ejercicios
    # ------------------------------------------------------------------
    def guardar_ejercicio(self, ejercicio: Ejercicio) -> int:
        if ejercicio.id is None:
            ejercicio.id = self._siguiente_ejercicio
            self._siguiente_ejercicio += 1
        self._ejercicios[ejercicio.id] = copy.deepcopy(ejercicio)
        return ejercicio.id

    def obtener_ejercicio(self, ejercicio_id: int) -> Ejercicio:
        if ejercicio_id not in self._ejercicios:
            raise NoEncontradoError(f"No existe el ejercicio {ejercicio_id}.")
        return copy.deepcopy(self._ejercicios[ejercicio_id])

    def listar_ejercicios(self) -> list[Ejercicio]:
        return [copy.deepcopy(ejercicio) for ejercicio in self._ejercicios.values()]

    def listar_ejercicios_pendientes(self, hasta: date) -> list[Ejercicio]:
        pendientes = [e for e in self._ejercicios.values() if e.toca_hoy(hasta)]
        pendientes.sort(key=lambda e: e.proxima_revision)
        return [copy.deepcopy(ejercicio) for ejercicio in pendientes]

    # ------------------------------------------------------------------
    # Aperturas
    # ------------------------------------------------------------------
    def listar_aperturas(self) -> list[Apertura]:
        return []

    def obtener_apertura(self, eco: str) -> Apertura | None:
        return None

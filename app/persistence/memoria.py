"""Almacenamiento en memoria que implementa el puerto ``BaseStorage``.

Para qué sirve: tener una aplicación Flask **ejecutable hoy**, sin esperar a
que exista la entidad ``Apertura`` (que es lo único que falta para cerrar
``SQLiteStorage`` y ``JsonStorage``). No es un *stub*: cumple el mismo contrato
que los adaptadores reales (upsert, copias profundas, orden de listados y
errores de dominio), así que la interfaz y el controlador se prueban contra el
mismo comportamiento que tendrán con SQLite.

Los datos viven mientras viva el proceso. Al reiniciar se pierden, por eso no
se usa en producción: ``main.py`` lo elige como adaptador de desarrollo y lo
cambiará por ``SQLiteStorage`` cuando el catálogo de aperturas esté disponible.
"""

from __future__ import annotations

import copy
from datetime import date

from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.partida import Partida
from app.business_logic.errors import NoEncontradoError
from app.business_logic.ports import BaseStorage
from app.persistence.aperturas import CATALOGO_INICIAL

__all__ = ["MemoriaStorage"]


class MemoriaStorage(BaseStorage):
    """``BaseStorage`` en diccionarios, con ids propios por agregado."""

    def __init__(self) -> None:
        self._partidas: dict[int, Partida] = {}
        self._ejercicios: dict[int, Ejercicio] = {}
        self._aperturas: dict[str, Apertura] = {
            apertura.eco: apertura for apertura in CATALOGO_INICIAL
        }
        self._siguiente_partida = 1
        self._siguiente_ejercicio = 1

    # ------------------------------------------------------------------
    # Partidas
    # ------------------------------------------------------------------
    def guardar_partida(self, partida: Partida) -> int:
        if partida.id is None:
            partida.id = self._siguiente_partida
            self._siguiente_partida += 1
        elif partida.id not in self._partidas:
            raise NoEncontradoError(
                f"No existe la partida {partida.id}; no se puede actualizar."
            )
        self._partidas[partida.id] = copy.deepcopy(partida)
        return partida.id

    def obtener_partida(self, partida_id: int) -> Partida:
        if partida_id not in self._partidas:
            raise NoEncontradoError(f"No existe la partida {partida_id}.")
        return copy.deepcopy(self._partidas[partida_id])

    def listar_partidas(self) -> list[Partida]:
        """De la más reciente a la más antigua; el id desempata."""
        ordenadas = sorted(
            self._partidas.values(),
            key=lambda partida: (partida.fecha, partida.id or 0),
            reverse=True,
        )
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
        elif ejercicio.id not in self._ejercicios:
            raise NoEncontradoError(
                f"No existe el ejercicio {ejercicio.id}; no se puede actualizar."
            )
        self._ejercicios[ejercicio.id] = copy.deepcopy(ejercicio)
        return ejercicio.id

    def obtener_ejercicio(self, ejercicio_id: int) -> Ejercicio:
        if ejercicio_id not in self._ejercicios:
            raise NoEncontradoError(f"No existe el ejercicio {ejercicio_id}.")
        return copy.deepcopy(self._ejercicios[ejercicio_id])

    def listar_ejercicios(self) -> list[Ejercicio]:
        return [copy.deepcopy(ejercicio) for ejercicio in self._ejercicios.values()]

    def listar_ejercicios_pendientes(self, hasta: date) -> list[Ejercicio]:
        """Mismo orden que ``Mazo.pendientes`` y que el repositorio SQLite."""
        pendientes = [
            ejercicio
            for ejercicio in self._ejercicios.values()
            if ejercicio.toca_hoy(hasta)
        ]
        pendientes.sort(
            key=lambda ejercicio: (
                ejercicio.proxima_revision,
                ejercicio.indice_intervalo,
                ejercicio.id or 0,
            )
        )
        return [copy.deepcopy(ejercicio) for ejercicio in pendientes]

    # ------------------------------------------------------------------
    # Aperturas (catálogo ECO)
    # ------------------------------------------------------------------
    def listar_aperturas(self) -> list[Apertura]:
        return [self._aperturas[eco] for eco in sorted(self._aperturas)]

    def obtener_apertura(self, eco: str) -> Apertura | None:
        if not isinstance(eco, str) or not eco.strip():
            return None
        return self._aperturas.get(eco.strip().upper())

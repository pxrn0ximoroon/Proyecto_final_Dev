"""Almacenamiento SQLite que implementa el puerto ``BaseStorage``.

Junta los dos repositorios ya probados (``PartidaRepositorio`` y
``EjercicioRepositorio``) detrás del contrato que usa ``PartidaController``.
Así la interfaz no conoce SQLAlchemy y el controlador puede cambiar de
``MemoriaStorage`` a este adaptador sin modificarse.

El catálogo ECO se guarda en su propia tabla y se siembra de forma idempotente
al construir el adaptador (``CATALOGO_INICIAL``). ``PartidaRepositorio``
traduce entre el eco de dominio y la clave entera de la tabla, de modo que las
partidas conservan su apertura sin que la interfaz conozca el esquema.

El motor acepta una ruta, ``":memory:"`` o un ``Engine`` ya creado. Para el
caso en memoria se usa ``StaticPool`` y se desactiva ``check_same_thread``
porque el análisis del controlador corre en segundo plano y debe ver la misma
base que el hilo de Flask.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.partida import Partida
from app.business_logic.ports import BaseStorage
from app.persistence.aperturas import AperturaRepositorio, CATALOGO_INICIAL
from app.persistence.ejercicios import EjercicioRepositorio
from app.persistence.models import Base
from app.persistence.partidas import PartidaRepositorio

if TYPE_CHECKING:
    from datetime import date

    from app.business_logic.entidades.apertura import Apertura

__all__ = ["SQLiteStorage"]


class SQLiteStorage(BaseStorage):
    """Implementación SQLite de ``BaseStorage``."""

    def __init__(self, destino: str | Path | Engine = "data/chesslab.db") -> None:
        if isinstance(destino, Engine):
            self._motor = destino
            self._cerrar_motor = False
        else:
            texto = str(destino)
            if texto == ":memory:":
                self._motor = create_engine(
                    "sqlite:///:memory:",
                    connect_args={"check_same_thread": False},
                    poolclass=StaticPool,
                )
            else:
                ruta = Path(destino).expanduser()
                ruta.parent.mkdir(parents=True, exist_ok=True)
                self._motor = create_engine(
                    f"sqlite:///{ruta.resolve().as_posix()}",
                    connect_args={"check_same_thread": False, "timeout": 30},
                )
            self._cerrar_motor = True

        Base.metadata.create_all(self._motor)
        self._partidas = PartidaRepositorio(self._motor)
        self._ejercicios = EjercicioRepositorio(self._motor)
        self._aperturas = AperturaRepositorio(self._motor)
        # El catálogo ECO es dato de referencia, no del usuario: se siembra en
        # el primer arranque y la operación es idempotente en los siguientes.
        self._aperturas.sembrar(CATALOGO_INICIAL)

    def cerrar(self) -> None:
        """Libera el motor si fue creado por esta instancia."""
        if self._cerrar_motor:
            self._motor.dispose()

    # ------------------------------------------------------------------
    # Partidas
    # ------------------------------------------------------------------
    def guardar_partida(self, partida: Partida) -> int:
        return self._partidas.guardar(partida)

    def obtener_partida(self, partida_id: int) -> Partida:
        return self._partidas.obtener(partida_id)

    def listar_partidas(self) -> list[Partida]:
        return self._partidas.listar()

    def eliminar_partida(self, partida_id: int) -> bool:
        return self._partidas.eliminar(partida_id)

    # ------------------------------------------------------------------
    # Ejercicios
    # ------------------------------------------------------------------
    def guardar_ejercicio(self, ejercicio: Ejercicio) -> int:
        return self._ejercicios.guardar(ejercicio)

    def obtener_ejercicio(self, ejercicio_id: int) -> Ejercicio:
        return self._ejercicios.obtener(ejercicio_id)

    def listar_ejercicios(self) -> list[Ejercicio]:
        return self._ejercicios.listar()

    def listar_ejercicios_pendientes(self, hasta: date) -> list[Ejercicio]:
        return self._ejercicios.listar_pendientes(hasta)

    # ------------------------------------------------------------------
    # Aperturas (catálogo ECO)
    # ------------------------------------------------------------------
    def listar_aperturas(self) -> list[Apertura]:
        return self._aperturas.listar()

    def obtener_apertura(self, eco: str) -> Apertura | None:
        return self._aperturas.obtener(eco)

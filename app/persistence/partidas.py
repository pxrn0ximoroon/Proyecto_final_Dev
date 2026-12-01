"""Repositorio SQLite de partidas.

Es la parte de ``SQLiteStorage`` que ya se puede implementar: las entidades
``Partida``, ``Jugada`` y ``ErrorJugada`` existen. ``Ejercicio`` ya está en la
rama del motor y tiene su propio repositorio; ``Apertura`` todavía no, así que
el adaptador completo de ``BaseStorage`` esperará a que Andres la añada.

Semántica del *upsert* (la que necesita el contrato de ``ports.py``):

- ``partida.id is None``: inserta el agregado, asigna el id nuevo a
  ``partida.id`` y lo devuelve.
- ``partida.id`` existe: actualiza esa fila y **reemplaza** todas sus jugadas y
  errores. No se hace *merge* jugada por jugada porque una jugada guardada no
  tiene identidad propia en el dominio (solo número, color y movimiento); si se
  reemplaza el historial, no quedan filas huérfanas ni duplicadas.
- Si el id no existe, lanza ``NoEncontradoError``: actualizar una partida
  borrada es un error del cliente, no una inserción implícita.

``apertura_id`` se recibe aparte porque la entidad ``Partida`` aún no tiene
relación con ``Apertura``. En una actualización, ``None`` significa "no tocar
la apertura actual"; cuando la entidad tenga el campo, se cambiará por el valor
de la partida.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.business_logic.entidades.partida import Partida
from app.business_logic.errors import ErrorDominio, NoEncontradoError
from app.persistence.mappers import (
    datos_de_partida,
    jugadas_a_modelo,
    partida_a_modelo,
    partida_desde_modelo,
)
from app.persistence.models import AperturaModelo, JugadaModelo, PartidaModelo

__all__ = ["PartidaRepositorio"]


class PartidaRepositorio:
    """Acceso a partidas sobre una base SQLAlchemy ya inicializada.

    El motor se inyecta para poder usar SQLite en memoria en las pruebas y un
    archivo en producción. Las tablas se crean fuera (``Base.metadata``), en el
    arranque de la aplicación.
    """

    def __init__(self, motor: Engine) -> None:
        self._fabrica: sessionmaker[Session] = sessionmaker(
            bind=motor, expire_on_commit=False
        )

    # ------------------------------------------------------------------
    # Escritura
    # ------------------------------------------------------------------
    def guardar(self, partida: Partida, *, apertura_id: int | None = None) -> int:
        """Inserta o actualiza una partida completa y devuelve su id."""
        if not isinstance(partida, Partida):
            raise ErrorDominio("Se esperaba una Partida para guardarla.")

        try:
            if partida.id is None:
                with self._fabrica.begin() as sesion:
                    resuelta = self._apertura_id(sesion, partida, apertura_id)
                    modelo = partida_a_modelo(partida, apertura_id=resuelta)
                    sesion.add(modelo)
                    sesion.flush()
                    nuevo_id = modelo.id
                partida.id = nuevo_id
                return nuevo_id

            with self._fabrica.begin() as sesion:
                modelo = sesion.get(PartidaModelo, partida.id)
                if modelo is None:
                    raise NoEncontradoError(f"No existe la partida {partida.id}.")
                resuelta = self._apertura_id(sesion, partida, apertura_id)
                self._actualizar(sesion, modelo, partida, resuelta)
                return modelo.id
        except NoEncontradoError:
            raise
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudo guardar la partida: {exc}") from exc

    def eliminar(self, partida_id: int) -> bool:
        """Borra la partida; ``False`` si no existía."""
        try:
            with self._fabrica.begin() as sesion:
                modelo = sesion.get(PartidaModelo, partida_id)
                if modelo is None:
                    return False
                sesion.delete(modelo)
                return True
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudo eliminar la partida: {exc}") from exc

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    def obtener(self, partida_id: int) -> Partida:
        """Devuelve la partida con ese id o lanza ``NoEncontradoError``."""
        try:
            with self._fabrica() as sesion:
                modelo = sesion.scalars(
                    select(PartidaModelo)
                    .where(PartidaModelo.id == partida_id)
                    .options(*_cargar_agregado())
                ).one_or_none()
                if modelo is None:
                    raise NoEncontradoError(f"No existe la partida {partida_id}.")
                return partida_desde_modelo(modelo)
        except NoEncontradoError:
            raise
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudo leer la partida: {exc}") from exc

    def listar(self) -> list[Partida]:
        """Todas las partidas, de la más reciente a la más antigua."""
        try:
            with self._fabrica() as sesion:
                modelos = sesion.scalars(
                    select(PartidaModelo)
                    .order_by(PartidaModelo.fecha.desc(), PartidaModelo.id.desc())
                    .options(*_cargar_agregado())
                ).all()
                return [partida_desde_modelo(modelo) for modelo in modelos]
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudieron listar las partidas: {exc}") from exc

    # ------------------------------------------------------------------
    # Internos
    # ------------------------------------------------------------------
    def _apertura_id(
        self,
        sesion: Session,
        partida: Partida,
        apertura_id: int | None,
    ) -> int | None:
        """Resuelve el ECO de ``partida.apertura`` al id de la tabla.

        ``apertura_id`` explícito manda (compatibilidad con el contrato
        anterior). Si la entidad trae una apertura que no está en el catálogo,
        se falla en vez de guardar la partida sin apertura silenciosamente.
        """
        if apertura_id is not None:
            return apertura_id

        apertura = getattr(partida, "apertura", None)
        if apertura is None:
            return None

        modelo = sesion.scalars(
            select(AperturaModelo).where(AperturaModelo.eco == apertura.eco)
        ).one_or_none()
        if modelo is None:
            raise ErrorDominio(
                f"La apertura {apertura.eco} no está en el catálogo; "
                "no se puede guardar la partida."
            )
        return modelo.id

    def _actualizar(
        self,
        sesion: Session,
        modelo: PartidaModelo,
        partida: Partida,
        apertura_id: int | None,
    ) -> None:
        """Copia los campos y reemplaza el historial completo."""
        datos = datos_de_partida(partida, apertura_id=apertura_id)
        for campo, valor in datos.items():
            # ``None`` en apertura_id significa "no tocar la que ya había".
            if campo == "apertura_id" and valor is None:
                continue
            setattr(modelo, campo, valor)

        nuevas = jugadas_a_modelo(partida)

        # ``delete-orphan`` borra también los errores de las jugadas viejas.
        # Se hace *flush* antes de insertar las nuevas para que las restricciones
        # únicas (partida_id, orden) no choquen con las filas que se van.
        modelo.jugadas.clear()
        sesion.flush()
        modelo.jugadas.extend(nuevas)


def _cargar_agregado():
    """Carga jugadas, errores y apertura en pocas consultas, sin N+1."""
    return (
        selectinload(PartidaModelo.jugadas).selectinload(JugadaModelo.error),
        selectinload(PartidaModelo.apertura).selectinload(AperturaModelo.padre),
    )

"""Repositorio SQLite de ejercicios.

Es la parte de ``SQLiteStorage`` que ya se puede implementar: la entidad
``Ejercicio`` existe desde la rama del motor de Andres. ``Apertura`` todavía no,
así que el adaptador completo de ``BaseStorage`` sigue esperando; mientras
tanto este repositorio se prueba solo.

Sigue el mismo contrato que ``PartidaRepositorio``:

- ``ejercicio.id is None``: inserta y asigna el id nuevo a la entidad.
- Con id existente: actualiza esa fila. Si el id no existe, lanza
  ``NoEncontradoError`` en vez de insertar con un id ajeno.
- Ninguna excepción de SQLAlchemy sale de esta capa: se traducen a
  ``ErrorDominio`` para que la interfaz pueda mapearlas sin conocer la base.

``listar_pendientes(hasta)`` aplica el mismo criterio que ``Mazo.pendientes``:
fecha de revisión menor o igual a ``hasta``, primero lo más atrasado y, si
ematan, lo que menos se ha repasado (menor ``indice_intervalo``). El ``id`` se
añade como último desempate para que el orden sea determinista.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.errors import ErrorDominio, NoEncontradoError
from app.persistence.mappers import (
    datos_de_ejercicio,
    ejercicio_a_modelo,
    ejercicio_desde_modelo,
)
from app.persistence.models import EjercicioModelo

__all__ = ["EjercicioRepositorio"]


class EjercicioRepositorio:
    """Acceso a ejercicios sobre una base SQLAlchemy ya inicializada.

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
    def guardar(self, ejercicio: Ejercicio) -> int:
        """Inserta o actualiza un ejercicio y devuelve su id."""
        if not isinstance(ejercicio, Ejercicio):
            raise ErrorDominio("Se esperaba un Ejercicio para guardarlo.")

        # Validar antes de abrir la transacción evita dejar una sesión a medias
        # por un dato que la propia entidad permite mutar después de crearla.
        datos_de_ejercicio(ejercicio)

        try:
            if ejercicio.id is None:
                with self._fabrica.begin() as sesion:
                    modelo = ejercicio_a_modelo(ejercicio)
                    sesion.add(modelo)
                    sesion.flush()
                    nuevo_id = modelo.id
                ejercicio.id = nuevo_id
                return nuevo_id

            with self._fabrica.begin() as sesion:
                modelo = sesion.get(EjercicioModelo, ejercicio.id)
                if modelo is None:
                    raise NoEncontradoError(
                        f"No existe el ejercicio {ejercicio.id}."
                    )
                self._actualizar(modelo, datos_de_ejercicio(ejercicio))
                return modelo.id
        except NoEncontradoError:
            raise
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudo guardar el ejercicio: {exc}") from exc

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    def obtener(self, ejercicio_id: int) -> Ejercicio:
        """Devuelve el ejercicio con ese id o lanza ``NoEncontradoError``."""
        try:
            with self._fabrica() as sesion:
                modelo = sesion.get(EjercicioModelo, ejercicio_id)
                if modelo is None:
                    raise NoEncontradoError(
                        f"No existe el ejercicio {ejercicio_id}."
                    )
                return ejercicio_desde_modelo(modelo)
        except NoEncontradoError:
            raise
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudo leer el ejercicio: {exc}") from exc

    def listar(self) -> list[Ejercicio]:
        """Todos los ejercicios, ordenados por fecha de revisión."""
        try:
            with self._fabrica() as sesion:
                modelos = sesion.scalars(
                    select(EjercicioModelo).order_by(
                        EjercicioModelo.proxima_revision, EjercicioModelo.id
                    )
                ).all()
                return [ejercicio_desde_modelo(modelo) for modelo in modelos]
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudieron listar los ejercicios: {exc}") from exc

    def listar_pendientes(self, hasta: date) -> list[Ejercicio]:
        """Ejercicios que toca repasar el día ``hasta`` o antes."""
        if not isinstance(hasta, date):
            raise ErrorDominio("La fecha de consulta debe ser un date.")

        try:
            with self._fabrica() as sesion:
                modelos = sesion.scalars(
                    select(EjercicioModelo)
                    .where(EjercicioModelo.proxima_revision <= hasta)
                    .order_by(
                        EjercicioModelo.proxima_revision,
                        EjercicioModelo.indice_intervalo,
                        EjercicioModelo.id,
                    )
                ).all()
                return [ejercicio_desde_modelo(modelo) for modelo in modelos]
        except SQLAlchemyError as exc:
            raise ErrorDominio(
                f"No se pudieron listar los ejercicios pendientes: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # Internos
    # ------------------------------------------------------------------
    @staticmethod
    def _actualizar(modelo: EjercicioModelo, datos: dict[str, object]) -> None:
        """Copia los campos sobre el modelo que ya está en la sesión."""
        for campo, valor in datos.items():
            setattr(modelo, campo, valor)

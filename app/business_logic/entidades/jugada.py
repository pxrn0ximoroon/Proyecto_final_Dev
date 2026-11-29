"""Una jugada jugada, y el error que el clasificador le haya encontrado.

``Jugada`` es lo que se guarda en la base (número, SAN, FEN y evaluación) y lo
que se muestra en el historial. ``ErrorJugada`` solo existe cuando la jugada fue
mala: es lo que el clasificador produce y lo que después se convierte en un
ejercicio.

``TipoClasificacion`` incluye ``BUENA`` porque el clasificador tiene que poder
decir "esta jugada está bien", pero ``ErrorJugada`` **no** admite ``BUENA``: si
no hay pérdida, no hay error que guardar.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.errors import ErrorDominio

__all__ = ["ErrorJugada", "Jugada", "TipoClasificacion"]


class TipoClasificacion(Enum):
    """Categoría de una jugada según cuánta evaluación pierde.

    Los valores van en minúscula y sin espacios porque son los que se guardan
    en la base y se exportan a CSV; para mostrar en pantalla se usa
    ``nombre_legible``.
    """

    BUENA = "buena"
    IMPRECISION = "imprecision"
    ERROR = "error"
    ERROR_GRAVE = "error_grave"

    @property
    def nombre_legible(self) -> str:
        """Etiqueta para la interfaz."""
        return {
            TipoClasificacion.BUENA: "Buena",
            TipoClasificacion.IMPRECISION: "Imprecisión",
            TipoClasificacion.ERROR: "Error",
            TipoClasificacion.ERROR_GRAVE: "Error grave",
        }[self]

    @property
    def es_error(self) -> bool:
        """True para las tres categorías que generan ejercicio."""
        return self is not TipoClasificacion.BUENA


@dataclass(frozen=True, slots=True)
class ErrorJugada:
    """Error detectado en una jugada: tipo y pérdida de evaluación.

    ``perdida`` se mide en centipeones (1 peón = 100), que es la unidad del
    motor. Se guarda un entero y no un flotante para que las comparaciones y la
    base de datos sean exactas.
    """

    tipo: TipoClasificacion
    perdida: int

    def __post_init__(self) -> None:
        if not isinstance(self.tipo, TipoClasificacion):
            raise ErrorDominio("El tipo de error debe ser un TipoClasificacion.")
        if not self.tipo.es_error:
            raise ErrorDominio("Un error no puede clasificarse como 'buena'.")
        if self.perdida < 0:
            raise ErrorDominio("La pérdida de evaluación no puede ser negativa.")


@dataclass(slots=True)
class Jugada:
    """Una jugada con los datos que se guardan y se muestran.

    Es mutable porque el análisis la completa **después** de jugarla: primero
    se guarda con ``san`` y, cuando el motor termina, se le pone ``evaluacion``
    y, si toca, ``error``.
    """

    numero: int
    color: Color
    movimiento: Movimiento
    san: str
    # FEN de la posición resultante. Lo rellena la capa de persistencia con su
    # adaptador de FEN; el dominio no lo calcula (no sabe escribir FEN).
    fen: str | None = None
    # Evaluación de la posición después de la jugada, en centipeones y desde el
    # punto de vista de las blancas. La pone el Motor durante el análisis.
    evaluacion: int | None = None
    error: ErrorJugada | None = None

    @property
    def es_blanca(self) -> bool:
        """True si la jugada la hizo el bando blanco."""
        return self.color is Color.BLANCO

    def __str__(self) -> str:
        return f"{self.numero}{'.' if self.es_blanca else '...'} {self.san}"

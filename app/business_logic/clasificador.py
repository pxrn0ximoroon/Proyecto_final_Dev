"""Clasificador: decide si una jugada fue buena, imprecisión, error o error grave.

La idea es la de Lichess/Chess.com y la que pide la guía: se compara la jugada
que se hizo con la mejor jugada posible según el motor. La diferencia
(``mejor - jugada``) es la **pérdida** en centipeones.

Umbrales (en centipeones; 100 = un peón):

===============  ==============  ==========================
Pérdida          Tipo            Qué significa
===============  ==============  ==========================
< 50             buena           la mejor o casi la mejor
50 – 99          imprecisión     se pudo jugar mejor
100 – 299        error           regala medio peón o más
>= 300           error grave     regala una pieza o más
===============  ==============  ==========================

Los umbrales son **constantes del módulo** y no números mágicos dentro de un
``if``: así se cambian en un solo sitio y las pruebas los consultan.

Solo los tres últimos tipos generan ``ErrorJugada`` (el modelo de datos dice
"Jugada 0..1 Error"); una jugada buena no guarda error.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.jugada import ErrorJugada, TipoClasificacion
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import JugadaIlegalError
from app.business_logic.motor import Motor

__all__ = [
    "Clasificacion",
    "Clasificador",
    "UMBRAL_ERROR",
    "UMBRAL_ERROR_GRAVE",
    "UMBRAL_IMPRECISION",
    "tipo_por_perdida",
]

# Centipeones. 100 = un peón.
UMBRAL_IMPRECISION = 50
UMBRAL_ERROR = 100
UMBRAL_ERROR_GRAVE = 300


def tipo_por_perdida(perdida: int) -> TipoClasificacion:
    """Traduce una pérdida en centipeones a su categoría.

    Función pura y aparte para poder probar las fronteras (49/50, 99/100,
    299/300) sin montar un tablero.
    """
    if perdida < UMBRAL_IMPRECISION:
        return TipoClasificacion.BUENA
    if perdida < UMBRAL_ERROR:
        return TipoClasificacion.IMPRECISION
    if perdida < UMBRAL_ERROR_GRAVE:
        return TipoClasificacion.ERROR
    return TipoClasificacion.ERROR_GRAVE


@dataclass(frozen=True, slots=True)
class Clasificacion:
    """Resultado de analizar una jugada.

    ``mejor_jugada`` es la que el motor habría jugado: el controlador la usa
    para crear el ejercicio cuando la jugada fue un error.
    """

    tipo: TipoClasificacion
    perdida: int
    mejor_jugada: Movimiento | None
    evaluacion: int

    @property
    def error(self) -> ErrorJugada | None:
        """El error que se guarda en la base, o ``None`` si fue buena."""
        if self.tipo is TipoClasificacion.BUENA:
            return None
        return ErrorJugada(self.tipo, self.perdida)


class Clasificador:
    """Clasifica jugadas usando un ``Motor`` (inyectado para poder probar con
    un motor falso o con otra profundidad)."""

    def __init__(self, motor: Motor | None = None) -> None:
        self.motor = motor if motor is not None else Motor()

    def clasificar(
        self,
        tablero: Tablero,
        movimiento: Movimiento,
        color: Color,
        profundidad: int | None = None,
    ) -> Clasificacion:
        """Clasifica ``movimiento`` jugado por ``color`` en ``tablero``.

        ``tablero`` debe estar **antes** de la jugada. Si el movimiento no es
        legal, lanza ``JugadaIlegalError``: no tiene sentido puntuar una jugada
        que el ajedrez no permite.
        """
        if not tablero.es_legal(movimiento):
            raise JugadaIlegalError(f"Jugada ilegal: {movimiento.notacion}.")

        mejor_valor, mejor = self.motor.mejor_jugada(tablero, color, profundidad)
        valor_jugada = self.motor.valor_de_jugada(tablero, movimiento, color, profundidad)

        # La pérdida no puede ser negativa: si el motor evalúa la jugada hecha
        # por encima de su "mejor", es un efecto del horizonte de búsqueda, no
        # una ganancia.
        perdida = max(0, mejor_valor - valor_jugada)

        return Clasificacion(
            tipo=tipo_por_perdida(perdida),
            perdida=perdida,
            mejor_jugada=mejor,
            evaluacion=valor_jugada,
        )

    def analizar(
        self,
        tablero: Tablero,
        movimientos: list[Movimiento],
        color: Color,
        profundidad: int | None = None,
    ) -> list[Clasificacion]:
        """Clasifica una secuencia de jugadas.

        ``tablero`` se clona: la posición que recibe el llamador no se toca.
        Útil para analizar una partida completa en un solo hilo (el controlador
        es quien decide si va en segundo plano).
        """
        copia = tablero.clonar()
        turno = color
        resultados: list[Clasificacion] = []
        for movimiento in movimientos:
            resultados.append(self.clasificar(copia, movimiento, turno, profundidad))
            copia.aplicar(movimiento)
            turno = turno.contrario
        return resultados

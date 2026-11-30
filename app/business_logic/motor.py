"""Motor propio de ChessLab: evaluación estática y búsqueda minimax.

No usa Stockfish ni ninguna dependencia externa. Evalúa en **centipeones**
(1 peón = 100) y busca con **minimax + poda alfa-beta** a profundidad 2–3.

Evaluación = material + bono por casilla:

- **Material**: cada pieza vale lo de siempre (peón 100, caballo 320, alfil 330,
  torre 500, dama 900). Es lo que domina la decisión.
- **Casilla**: tablas de 8×8 por tipo de pieza que premian el centro, el avance
  del peón y la seguridad del rey. Son valores pequeños (≤ 50) para que nunca
  pesen más que una pieza.

Las tablas están escritas **desde el punto de vista de las blancas** (fila 0 =
fila 1 del tablero). Para las negras se refleja la fila (``7 - fila``), que es
lo que hace que la evaluación sea simétrica: la misma posición con los colores
cambiados vale exactamente lo mismo con signo opuesto.

La búsqueda es **negamax** (minimax con el signo cambiado en cada nivel): cada
nodo devuelve la evaluación desde el punto de vista del jugador al que le toca,
y el padre la niega. Es la misma idea que minimax con menos código y sin casos
especiales para "maximizar" o "minimizar".

El mate vale ``MATE`` menos la profundidad a la que se encuentra, de modo que
entre dos mates el motor prefiera el más rápido. Las tablas (ahogado) valen 0.
"""

from __future__ import annotations

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.pieza import (
    Alfil,
    Caballo,
    Dama,
    Peon,
    Pieza,
    Rey,
    Torre,
)
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import ErrorDominio

__all__ = ["MATE", "Motor", "VALOR_PIEZA"]

# Valor de mate. Muy por encima de cualquier evaluación material posible
# (una dama son 900), para que "dar mate" gane siempre a "ganar material".
MATE = 100_000

# Infinito de trabajo: mayor que cualquier valor real, menor que un desborde.
_INFINITO = 10**9

# Valor material en centipeones. El rey vale 0 porque no se captura: si no hay
# rey, la partida ya terminó y eso se detecta antes de evaluar.
VALOR_PIEZA: dict[type[Pieza], int] = {
    Peon: 100,
    Caballo: 320,
    Alfil: 330,
    Torre: 500,
    Dama: 900,
    Rey: 0,
}

# --- Tablas de bonificación por casilla (perspectiva de las blancas) ---------
# Fila 0 = fila 1 del tablero; columna 0 = columna "a".

_TABLA_PEON = (
    (0, 0, 0, 0, 0, 0, 0, 0),
    (0, 0, 0, 0, 0, 0, 0, 0),
    (5, 5, 5, 5, 5, 5, 5, 5),
    (10, 10, 10, 20, 20, 10, 10, 10),
    (15, 15, 15, 25, 25, 15, 15, 15),
    (25, 25, 25, 30, 30, 25, 25, 25),
    (50, 50, 50, 50, 50, 50, 50, 50),
    (0, 0, 0, 0, 0, 0, 0, 0),
)

_TABLA_CABALLO = (
    (-50, -40, -30, -30, -30, -30, -40, -50),
    (-40, -20, 0, 5, 5, 0, -20, -40),
    (-30, 5, 10, 15, 15, 10, 5, -30),
    (-30, 0, 15, 20, 20, 15, 0, -30),
    (-30, 5, 15, 20, 20, 15, 5, -30),
    (-30, 0, 10, 15, 15, 10, 0, -30),
    (-40, -20, 0, 0, 0, 0, -20, -40),
    (-50, -40, -30, -30, -30, -30, -40, -50),
)

_TABLA_ALFIL = (
    (-20, -10, -10, -10, -10, -10, -10, -20),
    (-10, 5, 0, 0, 0, 0, 5, -10),
    (-10, 10, 10, 10, 10, 10, 10, -10),
    (-10, 0, 10, 10, 10, 10, 0, -10),
    (-10, 5, 5, 10, 10, 5, 5, -10),
    (-10, 0, 5, 10, 10, 5, 0, -10),
    (-10, 0, 0, 0, 0, 0, 0, -10),
    (-20, -10, -10, -10, -10, -10, -10, -20),
)

_TABLA_TORRE = (
    (0, 0, 0, 5, 5, 0, 0, 0),
    (-5, 0, 0, 0, 0, 0, 0, -5),
    (-5, 0, 0, 0, 0, 0, 0, -5),
    (-5, 0, 0, 0, 0, 0, 0, -5),
    (-5, 0, 0, 0, 0, 0, 0, -5),
    (-5, 0, 0, 0, 0, 0, 0, -5),
    (5, 10, 10, 10, 10, 10, 10, 5),
    (0, 0, 0, 0, 0, 0, 0, 0),
)

_TABLA_DAMA = (
    (-20, -10, -10, -5, -5, -10, -10, -20),
    (-10, 0, 5, 0, 0, 0, 0, -10),
    (-10, 5, 5, 5, 5, 5, 0, -10),
    (0, 0, 5, 5, 5, 5, 0, -5),
    (-5, 0, 5, 5, 5, 5, 0, -5),
    (-10, 0, 5, 5, 5, 5, 0, -10),
    (-10, 0, 0, 0, 0, 0, 0, -10),
    (-20, -10, -10, -5, -5, -10, -10, -20),
)

_TABLA_REY = (
    (20, 30, 10, 0, 0, 10, 30, 20),
    (20, 20, 0, 0, 0, 0, 20, 20),
    (-10, -20, -20, -20, -20, -20, -20, -10),
    (-20, -30, -30, -40, -40, -30, -30, -20),
    (-30, -40, -40, -50, -50, -40, -40, -30),
    (-30, -40, -40, -50, -50, -40, -40, -30),
    (-30, -40, -40, -50, -50, -40, -40, -30),
    (-30, -40, -40, -50, -50, -40, -40, -30),
)

_BONOS: dict[type[Pieza], tuple[tuple[int, ...], ...]] = {
    Peon: _TABLA_PEON,
    Caballo: _TABLA_CABALLO,
    Alfil: _TABLA_ALFIL,
    Torre: _TABLA_TORRE,
    Dama: _TABLA_DAMA,
    Rey: _TABLA_REY,
}


class Motor:
    """Evaluador y buscador de jugadas.

    ``profundidad`` es el número de jugadas completas que mira (2 = la mía y la
    del rival). 2 es el valor por defecto: en Python puro, 3 multiplica el
    tiempo por ~30 sin cambiar mucho la calidad en partidas de entrenamiento.
    """

    def __init__(self, profundidad: int = 2) -> None:
        if not 1 <= profundidad <= 4:
            raise ErrorDominio("La profundidad debe estar entre 1 y 4.")
        self.profundidad = profundidad

    # ------------------------------------------------------------------
    # Evaluación estática
    # ------------------------------------------------------------------
    def evaluar(self, tablero: Tablero, color: Color) -> int:
        """Evalúa la posición **desde el punto de vista de** ``color``.

        Positivo = bueno para ``color``. Es la suma de material y bonos de las
        piezas propias menos la de las del rival.
        """
        total = 0
        for pieza in tablero.piezas():
            valor = VALOR_PIEZA[type(pieza)] + self._bono(pieza)
            total += valor if pieza.color is color else -valor
        return total

    @staticmethod
    def _bono(pieza: Pieza) -> int:
        """Bono por casilla, reflejando la fila para las negras."""
        tabla = _BONOS[type(pieza)]
        fila = pieza.posicion.fila
        if pieza.color is Color.NEGRO:
            fila = 7 - fila
        return tabla[fila][pieza.posicion.columna]

    # ------------------------------------------------------------------
    # Búsqueda
    # ------------------------------------------------------------------
    def mejor_jugada(
        self,
        tablero: Tablero,
        color: Color,
        profundidad: int | None = None,
    ) -> tuple[int, Movimiento | None]:
        """Devuelve ``(evaluación, mejor movimiento)`` para ``color``.

        La evaluación va desde el punto de vista de ``color``. Si no hay
        jugadas legales (mate o ahogado), el movimiento es ``None`` y la
        evaluación es ``-MATE`` o ``0`` respectivamente.
        """
        limite = self._limite(profundidad)
        movimientos = self._ordenar(tablero, tablero.movimientos_legales(color))
        if not movimientos:
            return self._negamax(tablero, color, 0, -_INFINITO, _INFINITO, 0), None

        alfa = -_INFINITO
        beta = _INFINITO
        mejor_valor = -_INFINITO
        mejor: Movimiento | None = None

        for movimiento in movimientos:
            copia = tablero.clonar()
            copia.aplicar(movimiento)
            valor = -self._negamax(copia, color.contrario, limite - 1, -beta, -alfa, 1)
            if valor > mejor_valor:
                mejor_valor = valor
                mejor = movimiento
            alfa = max(alfa, valor)
        return mejor_valor, mejor

    def valor_de_jugada(
        self,
        tablero: Tablero,
        movimiento: Movimiento,
        color: Color,
        profundidad: int | None = None,
    ) -> int:
        """Evalúa una jugada concreta (para el clasificador).

        Es lo que se compara contra la mejor jugada para decidir si fue buena,
        imprecisión, error o error grave.
        """
        limite = self._limite(profundidad)
        copia = tablero.clonar()
        copia.aplicar(movimiento)
        return -self._negamax(copia, color.contrario, limite - 1, -_INFINITO, _INFINITO, 1)

    def _negamax(
        self,
        tablero: Tablero,
        turno: Color,
        profundidad: int,
        alfa: int,
        beta: int,
        ply: int,
    ) -> int:
        """Minimax con poda alfa-beta; devuelve el valor para ``turno``.

        ``ply`` es cuántas jugadas se han hecho desde la raíz: se usa para que
        un mate encontrado antes valga más que uno encontrado después.
        """
        movimientos = tablero.movimientos_legales(turno)

        # El final se comprueba antes que la profundidad: si es mate, da igual
        # que estemos en el horizonte de búsqueda.
        if not movimientos:
            if tablero.esta_en_jaque(turno):
                return -MATE + ply
            return 0  # ahogado: tablas

        if profundidad <= 0:
            return self.evaluar(tablero, turno)

        mejor = -_INFINITO
        for movimiento in self._ordenar(tablero, movimientos):
            copia = tablero.clonar()
            copia.aplicar(movimiento)
            valor = -self._negamax(
                copia, turno.contrario, profundidad - 1, -beta, -alfa, ply + 1
            )
            if valor > mejor:
                mejor = valor
            if mejor > alfa:
                alfa = mejor
            if alfa >= beta:
                break  # poda: el rival ya no elegiría esta línea
        return mejor

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def _limite(self, profundidad: int | None) -> int:
        if profundidad is None:
            return self.profundidad
        if not 1 <= profundidad <= 4:
            raise ErrorDominio("La profundidad debe estar entre 1 y 4.")
        return profundidad

    @staticmethod
    def _ordenar(tablero: Tablero, movimientos: list[Movimiento]) -> list[Movimiento]:
        """Ordena para que la poda alfa-beta corte antes.

        Primero promociones y capturas (y de las capturas, las más valiosas),
        porque son las que más probablemente mejoran la cota. El orden no
        cambia el resultado, solo el tiempo.
        """
        def clave(movimiento: Movimiento) -> tuple[int, int, int]:
            victima = tablero.obtener(movimiento.destino)
            return (
                0 if movimiento.promocion is not None else 1,
                0 if victima is not None else 1,
                -VALOR_PIEZA[type(victima)] if victima is not None else 0,
            )

        return sorted(movimientos, key=clave)

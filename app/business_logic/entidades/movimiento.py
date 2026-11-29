"""El movimiento: origen, destino y (si toca) pieza de promoción.

Es un valor inmutable y comparable por contenido, para poder escribir
``if movimiento in tablero.movimientos_legales(color)``.

La promoción se guarda como **clase** de pieza (``Dama``) y no como una letra
(``"q"``): al aplicar la jugada hay que crear una pieza, y con la clase no hace
falta traducir nada. El texto (SAN, FEN) se genera después a partir de la clase.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.business_logic.entidades.pieza import PIEZAS_PROMOCION, Pieza
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import ErrorDominio, JugadaIlegalError

__all__ = ["Movimiento"]


@dataclass(frozen=True, slots=True)
class Movimiento:
    """Un movimiento de ``origen`` a ``destino``, con promoción opcional."""

    origen: Posicion
    destino: Posicion
    promocion: type[Pieza] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.origen, Posicion) or not isinstance(self.destino, Posicion):
            raise ErrorDominio("El origen y el destino deben ser Posicion.")
        if self.origen == self.destino:
            raise JugadaIlegalError(
                f"El origen y el destino no pueden ser la misma casilla ({self.origen.notacion})."
            )
        if self.promocion is not None and self.promocion not in PIEZAS_PROMOCION:
            # Un peón no puede promocionar a peón ni a rey.
            raise JugadaIlegalError(
                f"Promoción inválida: {getattr(self.promocion, '__name__', self.promocion)!r}."
            )
        # Ojo: aquí solo se valida que la clase de promoción sea una de las
        # cuatro posibles. Que la jugada sea de verdad un peón llegando a la
        # última fila lo comprueba ``Tablero``, que es quien ve la pieza que se
        # mueve. ``Movimiento`` no guarda la pieza a propósito: la misma jugada
        # "e2-e4" existe para blancas y para negras.

    @property
    def es_enroque(self) -> bool:
        """True si la geometría es la de un enroque (dos columnas, misma fila).

        Solo tiene sentido cuando la pieza que se mueve es el rey; una dama que
        se desplaza dos columnas en su fila también daría ``True``. Por eso lo
        consulta únicamente ``Tablero`` al aplicar un movimiento de rey, y no
        se usa como "esto es un enroque" en ningún otro sitio.
        """
        return (
            abs(self.destino.columna - self.origen.columna) == 2
            and self.destino.fila == self.origen.fila
        )

    @property
    def es_avance_recto(self) -> bool:
        """True si origen y destino comparten columna (avance de peón o torre)."""
        return self.origen.columna == self.destino.columna

    @property
    def notacion(self) -> str:
        """Notación de coordenadas, por ejemplo ``"e2-e4"`` o ``"e7-e8=Q"``."""
        texto = f"{self.origen.notacion}-{self.destino.notacion}"
        if self.promocion is not None:
            texto += f"={self.promocion.LETRA}"
        return texto

    def __str__(self) -> str:
        return self.notacion

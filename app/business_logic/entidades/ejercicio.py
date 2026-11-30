"""Ejercicio de entrenamiento y su repaso con repetición espaciada.

Un ejercicio nace de un error grave: guarda la posición (FEN) y la mejor jugada
que había. El usuario lo repasa y, según acierte o falle, se reprograma:

- **Acertar**: sube al siguiente intervalo (1 → 3 → 7 → 21 días). A partir de
  21 se queda ahí: se considera dominado y se sigue repasando cada 21 días.
- **Fallar**: vuelve al primer intervalo (1 día) y reinicia la racha.

``indice_intervalo`` es la posición en la escalera ``INTERVALOS``, no el número
de días: así el modelo guarda un entero pequeño y la regla vive en un solo
sitio (``INTERVALOS``).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.errors import ErrorDominio

__all__ = ["Ejercicio", "INTERVALOS"]

# Días entre repasos. El índice de la lista es el ``indice_intervalo``.
INTERVALOS: tuple[int, ...] = (1, 3, 7, 21)

_INDICE_MAXIMO = len(INTERVALOS) - 1


@dataclass(slots=True)
class Ejercicio:
    """Una posición a repasar con su mejor jugada y su programación.

    ``proxima_revision`` se puede inyectar para probar sin depender del reloj;
    si no se pasa, se programa para dentro del primer intervalo.
    """

    fen: str
    mejor_jugada: Movimiento
    indice_intervalo: int = 0
    proxima_revision: date | None = None
    racha: int = 0
    id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.fen, str) or not self.fen.strip():
            raise ErrorDominio("El ejercicio necesita un FEN no vacío.")
        if not isinstance(self.mejor_jugada, Movimiento):
            raise ErrorDominio("La mejor jugada debe ser un Movimiento.")
        if not 0 <= self.indice_intervalo <= _INDICE_MAXIMO:
            raise ErrorDominio(
                f"El índice de intervalo debe estar entre 0 y {_INDICE_MAXIMO}."
            )
        if self.racha < 0:
            raise ErrorDominio("La racha no puede ser negativa.")
        if self.proxima_revision is None:
            self.proxima_revision = date.today() + timedelta(days=INTERVALOS[0])
        elif not isinstance(self.proxima_revision, date):
            raise ErrorDominio("La próxima revisión debe ser una fecha.")

    # ------------------------------------------------------------------
    @property
    def intervalo_dias(self) -> int:
        """Días del intervalo actual (1, 3, 7 o 21)."""
        return INTERVALOS[self.indice_intervalo]

    def toca_hoy(self, hoy: date) -> bool:
        """True si la fecha de repaso ya llegó (o pasó)."""
        return self.proxima_revision <= hoy

    # ------------------------------------------------------------------
    def registrar_acierto(self, hoy: date) -> int:
        """Sube un escalón, alarga la espera y devuelve el nuevo intervalo."""
        self.indice_intervalo = min(self.indice_intervalo + 1, _INDICE_MAXIMO)
        self.racha += 1
        self._programar(hoy)
        return self.intervalo_dias

    def registrar_fallo(self, hoy: date) -> int:
        """Vuelve al primer intervalo, corta la racha y devuelve 1."""
        self.indice_intervalo = 0
        self.racha = 0
        self._programar(hoy)
        return self.intervalo_dias

    def _programar(self, hoy: date) -> None:
        self.proxima_revision = hoy + timedelta(days=self.intervalo_dias)

    def __repr__(self) -> str:
        return (
            f"Ejercicio(id={self.id}, intervalo={self.intervalo_dias}d, "
            f"racha={self.racha}, revisar={self.proxima_revision})"
        )

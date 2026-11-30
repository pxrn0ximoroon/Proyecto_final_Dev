"""Estadísticas de progreso del usuario y estimación de Elo.

La guía pide medir el progreso: **errores por tipo**, **errores por apertura** y
un **Elo estimado**. Este módulo calcula ese resumen a partir de las partidas ya
analizadas (las que tienen ``Jugada.error`` y ``Partida.apertura``).

Qué cuenta y por qué:

- ``errores_por_tipo``: cuántas jugadas hay de cada categoría mala
  (imprecisión, error y error grave). Las jugadas buenas no se guardan como
  ``ErrorJugada``, así que el diccionario solo incluye los tres tipos de error.
- ``errores_por_apertura``: suma de errores agrupados por el ECO de la
  apertura de cada partida. Una partida sin apertura asignada no suma a ninguna.
- ``perdida_promedio``: media de centipeones perdidos **en las jugadas que
  fallaron**. Es la magnitud del error, no la frecuencia.
- ``tasa_error``: fracción de jugadas analizadas que resultaron malas. Mide la
  frecuencia con la que el jugador se equivoca.
- ``elo_estimado``: heurística a partir de ``tasa_error`` y
  ``perdida_promedio``. **No es un Elo real** (un Elo se calcula con resultados
  frente a rivales), sino una aproximación para mostrar progreso.

La fórmula del Elo está en ``elo_estimado`` con constantes con nombre para poder
explicarla y ajustarla. Se documenta como heurística a propósito: defender en la
sustentación que es una estimación, no una medición oficial.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from app.business_logic.entidades.jugada import TipoClasificacion
from app.business_logic.entidades.partida import Partida
from app.business_logic.errors import ErrorDominio

__all__ = [
    "ELO_BASE",
    "ELO_MAXIMO",
    "ELO_MINIMO",
    "ELO_POR_CENTIPEON",
    "ELO_POR_PUNTO_ERROR",
    "ResumenProgreso",
    "calcular_resumen",
    "elo_estimado",
]

# ----------------------------------------------------------------------
# Heurística de Elo
# ----------------------------------------------------------------------
# Punto de partida de un jugador sin errores registrados. Se elige alto porque
# la estimación solo resta; con cero errores no hay evidencia en contra.
ELO_BASE = 2400

# Cuánto Elo cuesta cada punto porcentual de jugadas con error (1% -> 20 Elo).
ELO_POR_PUNTO_ERROR = 20

# Cuánto Elo cuesta cada centipeón de pérdida media en las jugadas falladas.
ELO_POR_CENTIPEON = 2

# Límites para que la estimación nunca dé valores absurdos.
ELO_MINIMO = 400
ELO_MAXIMO = 2800


def elo_estimado(tasa_error: float, perdida_promedio: float) -> int:
    """Estima un Elo a partir de la frecuencia y la magnitud de los errores.

    Fórmula::

        elo = ELO_BASE
              - ELO_POR_PUNTO_ERROR * (tasa_error * 100)
              - ELO_POR_CENTIPEON * perdida_promedio

    y se recorta al rango ``[ELO_MINIMO, ELO_MAXIMO]``.

    Parámetros
    ----------
    tasa_error:
        Fracción de jugadas con error, entre 0 y 1.
    perdida_promedio:
        Pérdida media (centipeones) de las jugadas que fallaron.

    Lanza
    -----
    ErrorDominio
        Si algún argumento es negativo o ``tasa_error`` supera 1.
    """
    if tasa_error < 0:
        raise ErrorDominio("La tasa de error no puede ser negativa.")
    if tasa_error > 1:
        raise ErrorDominio("La tasa de error no puede superar 1 (100%).")
    if perdida_promedio < 0:
        raise ErrorDominio("La pérdida promedio no puede ser negativa.")

    bruto = (
        ELO_BASE
        - ELO_POR_PUNTO_ERROR * (tasa_error * 100)
        - ELO_POR_CENTIPEON * perdida_promedio
    )
    return int(min(ELO_MAXIMO, max(ELO_MINIMO, round(bruto))))


@dataclass(frozen=True, slots=True)
class ResumenProgreso:
    """Instantánea del progreso, apta para mostrar o serializar como JSON."""

    partidas: int
    jugadas: int
    errores_por_tipo: dict[TipoClasificacion, int]
    errores_por_apertura: dict[str, int]
    perdida_promedio: float
    tasa_error: float
    elo_estimado: int

    @property
    def total_errores(self) -> int:
        """Suma de todos los errores, sin importar el tipo."""
        return sum(self.errores_por_tipo.values())

    def como_dict(self) -> dict[str, object]:
        """Vista lista para ``json.dumps`` o para una plantilla.

        Las claves de ``errores_por_tipo`` son ``TipoClasificacion`` (un
        ``Enum``) y JSON exige claves de texto, así que aquí se convierten a su
        valor (``"error_grave"``, etc.). No se expone el ``Enum`` fuera de la
        capa de negocio.
        """
        return {
            "partidas": self.partidas,
            "jugadas": self.jugadas,
            "errores_por_tipo": {
                tipo.value: cantidad
                for tipo, cantidad in self.errores_por_tipo.items()
            },
            "errores_por_apertura": dict(self.errores_por_apertura),
            "perdida_promedio": self.perdida_promedio,
            "tasa_error": self.tasa_error,
            "elo_estimado": self.elo_estimado,
            "total_errores": self.total_errores,
        }


def calcular_resumen(partidas: Iterable[Partida]) -> ResumenProgreso:
    """Construye el resumen de progreso a partir de las partidas analizadas.

    No vuelve a analizar nada: usa los ``ErrorJugada`` que el controlador ya
    guardó. Si las partidas no se han analizado, sus jugadas no aportan errores
    y el resumen refleja solo lo que hay.
    """
    lista = list(partidas)

    # Solo los tres tipos que generan error; "buena" no se almacena.
    conteo: dict[TipoClasificacion, int] = {
        tipo: 0 for tipo in TipoClasificacion if tipo.es_error
    }
    por_apertura: dict[str, int] = {}

    total_jugadas = 0
    jugadas_con_error = 0
    suma_perdida = 0

    for partida in lista:
        eco = _eco_de(partida)
        for jugada in partida.jugadas:
            total_jugadas += 1
            error = jugada.error
            if error is None:
                continue

            conteo[error.tipo] += 1
            jugadas_con_error += 1
            suma_perdida += error.perdida
            if eco is not None:
                por_apertura[eco] = por_apertura.get(eco, 0) + 1

    tasa = jugadas_con_error / total_jugadas if total_jugadas else 0.0
    perdida = suma_perdida / jugadas_con_error if jugadas_con_error else 0.0

    return ResumenProgreso(
        partidas=len(lista),
        jugadas=total_jugadas,
        errores_por_tipo=conteo,
        errores_por_apertura=dict(sorted(por_apertura.items())),
        perdida_promedio=round(perdida, 2),
        tasa_error=round(tasa, 4),
        elo_estimado=elo_estimado(tasa, perdida),
    )


def _eco_de(partida: Partida) -> str | None:
    """ECO de la apertura de la partida, o ``None`` si no tiene asignada.

    Se usa ``getattr`` para que el módulo funcione aunque una partida venga de
    un almacenamiento antiguo que todavía no rellena ``apertura``.
    """
    apertura = getattr(partida, "apertura", None)
    return apertura.eco if apertura is not None else None

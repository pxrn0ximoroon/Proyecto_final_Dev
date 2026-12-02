"""Validación de los datos que llegan por formulario o JSON.

La interfaz **no** reimplementa las reglas del ajedrez: comprueba que el texto
tenga forma de casilla, de promoción o de color y delega el resto en el
controlador. Aun así valida aquí lo obvio para que un ``"z9"`` no llegue al
dominio y para que el mensaje de error hable del campo del formulario que falló.

Todo error de entrada se lanza como ``EntradaInvalidaError`` (400). El
``errorhandler`` de Flask lo convierte en una página o en JSON sin que las rutas
tengan que repetir ese ``try/except``.
"""

from __future__ import annotations

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.pieza import Alfil, Caballo, Dama, Pieza, Torre
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import EntradaInvalidaError

__all__ = [
    "casilla",
    "color_opcional",
    "movimiento",
    "promocion",
]

# Se aceptan las dos notaciones que ya admite el dominio: la inglesa del FEN
# (Q/R/B/N) y la española (D/T/A/C). La interfaz es en español, pero los FEN
# importados usan la inglesa.
_PROMOCIONES: dict[str, type[Pieza]] = {
    "Q": Dama,
    "D": Dama,
    "R": Torre,
    "T": Torre,
    "B": Alfil,
    "A": Alfil,
    "N": Caballo,
    "C": Caballo,
}

_COLUMNAS = set("abcdefgh")
_FILAS = set("12345678")


def _texto(valor: object) -> str:
    """Normaliza un campo a cadena sin confiar en que sea ``str``.

    El cuerpo JSON puede traer números, listas o ``null``; un ``"z9"`` debe
    acabar en 400, no en un ``AttributeError`` de ``.strip()``.
    """
    if valor is None:
        return ""
    return (valor if isinstance(valor, str) else str(valor)).strip()


def casilla(valor: object, campo: str) -> str:
    """Devuelve la casilla normalizada (``"E4"`` -> ``"e4"``).

    Lanza ``EntradaInvalidaError`` si no es una casilla entre ``a1`` y ``h8``.
    """
    texto = _texto(valor).lower()
    if len(texto) != 2 or texto[0] not in _COLUMNAS or texto[1] not in _FILAS:
        raise EntradaInvalidaError(
            f"{campo} inválida: {valor!r}. Use una casilla entre a1 y h8."
        )
    return texto


def promocion(valor: object) -> str | None:
    """Normaliza la pieza de promoción a una letra del FEN (``"d"`` -> ``"Q"``).

    Un formulario sin promoción manda cadena vacía o ``None``: eso significa
    "no promociono", no un error. Cualquier otra letra es un 400.
    """
    texto = _texto(valor).upper()
    if not texto:
        return None
    if texto not in _PROMOCIONES:
        raise EntradaInvalidaError(
            f"Pieza de promoción inválida: {valor!r}. Use Q, R, B o N."
        )
    return texto


def movimiento(
    origen: object,
    destino: object,
    promocion_valor: object = None,
) -> Movimiento:
    """Construye un ``Movimiento`` a partir de los campos del formulario.

    Se usa en ``POST /entrenar/<id>``, donde el controlador recibe la entidad y
    no tres cadenas sueltas. ``Movimiento`` vuelve a validar promoción y
    geometría, así que un dato raro no pasa aunque esta función lo dejara pasar.
    """
    letra = promocion(promocion_valor)
    clase = _PROMOCIONES[letra] if letra is not None else None
    return Movimiento(
        Posicion.desde_notacion(casilla(origen, "Casilla de origen")),
        Posicion.desde_notacion(casilla(destino, "Casilla de destino")),
        clase,
    )


def color_opcional(valor: object) -> Color | None:
    """Convierte el color de un formulario; vacío significa "el que toque".

    ``Partida.abandonar`` sin color hace abandonar al bando al que le toca
    mover, que es lo natural cuando el usuario pulsa el botón.
    """
    texto = _texto(valor)
    if not texto:
        return None
    return Color.desde_texto(texto)


def nivel_bot(valor: object) -> int:
    """Nivel del bot (1 fácil, 2 medio, 3 difícil); vacío significa 2."""
    texto = _texto(valor)
    if not texto:
        return 2
    if texto not in {"1", "2", "3"}:
        raise EntradaInvalidaError(f"Nivel del bot inválido: {valor!r}. Use 1, 2 o 3.")
    return int(texto)


def color_jugador(valor: object) -> str:
    """Color del jugador humano frente al bot: ``blanco`` o ``negro``.

    ``azar`` (o vacío) sortea uno de los dos.
    """
    import random

    texto = _texto(valor).lower()
    if texto in {"blanco", "negro"}:
        return texto
    if texto in {"", "azar"}:
        return random.choice(["blanco", "negro"])
    raise EntradaInvalidaError(f"Color inválido: {valor!r}. Use blanco, negro o azar.")

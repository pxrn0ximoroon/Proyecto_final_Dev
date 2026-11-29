"""El color de una pieza o de un bando.

Es un ``Enum`` y no una cadena suelta por dos razones: impide escribir
``"blancos"`` en un sitio y ``"blanco"`` en otro (un error que solo se ve al
comparar), y permite colgar de él las reglas que dependen del color (el
contrario, la letra del FEN) en vez de repetirlas con ``if`` por todo el código.
"""

from __future__ import annotations

from enum import Enum

from app.business_logic.errors import EntradaInvalidaError

__all__ = ["Color"]


class Color(Enum):
    """Bando al que pertenece una pieza."""

    BLANCO = "blanco"
    NEGRO = "negro"

    @property
    def contrario(self) -> Color:
        """El otro color. Se usa en jaque, turnos y derechos de enroque."""
        return Color.NEGRO if self is Color.BLANCO else Color.BLANCO

    @property
    def letra_fen(self) -> str:
        """Letra del turno en un FEN: ``"w"`` para blancas y ``"b"`` para negras."""
        return "w" if self is Color.BLANCO else "b"

    @property
    def nombre_legible(self) -> str:
        """Nombre en plural para mostrar en pantalla ("Blancas", "Negras").

        El valor del enum es singular ("blanco") porque es lo que se guarda en
        la base; para la interfaz hace falta el plural, que es como se habla de
        un bando ("juegan las blancas").
        """
        return "Blancas" if self is Color.BLANCO else "Negras"

    @classmethod
    def desde_texto(cls, texto: str) -> Color:
        """Convierte texto de usuario o de archivo en un ``Color``.

        Acepta las formas que aparecen de verdad en la entrada: ``"blanco"``,
        ``"blancas"``, ``"white"``, ``"w"`` y sus equivalentes en negro. Se
        normaliza a minúsculas y se quitan espacios para que ``" BLANCO "``
        también valga: es lo que llega de un formulario o de un CSV.

        Lanza
        -----
        EntradaInvalidaError
            Si el texto no identifica ningún color (HTTP 400 en la interfaz).
        """
        limpio = texto.strip().lower() if isinstance(texto, str) else ""
        if limpio in {"blanco", "blancas", "white", "w"}:
            return cls.BLANCO
        if limpio in {"negro", "negras", "black", "b"}:
            return cls.NEGRO
        raise EntradaInvalidaError(
            f"Color inválido: {texto!r}. Use 'blanco' o 'negro'."
        )

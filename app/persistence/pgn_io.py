"""Exportación de una partida a PGN.

El PGN es el formato estándar para intercambiar partidas y el que pide la guía
en ``GET /exportar/<id>``. Este módulo vive en ``persistence`` porque necesita
serializar el FEN inicial, que es responsabilidad de esta capa; la interfaz solo
elige el formato y arma la respuesta HTTP.

Reglas aplicadas:

- se exportan las etiquetas obligatorias (``Event``, ``Site``, ``Date``,
  ``Round``, ``White``, ``Black``, ``Result``);
- si la partida tiene apertura se añaden ``ECO`` y ``Opening``;
- si la posición inicial no es la estándar se añaden ``SetUp "1"`` y ``FEN``;
- el resultado final se escribe como último token del movimiento;
- las líneas se parten a 80 columnas para que el archivo sea legible.
"""

from __future__ import annotations

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.partida import Partida
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import ErrorDominio
from app.persistence.fen_io import escribir_fen

__all__ = ["exportar_pgn"]

ANCHO_MAXIMO = 80
FEN_ESTANDAR = escribir_fen(Tablero.posicion_inicial(), Color.BLANCO)


def exportar_pgn(partida: Partida) -> str:
    """Devuelve la partida en PGN.

    Lanza
    -----
    ErrorDominio
        Si no se recibe una ``Partida``.
    """
    if not isinstance(partida, Partida):
        raise ErrorDominio("Se esperaba una Partida para exportarla.")

    etiquetas = _etiquetas(partida)
    movimiento = _movimiento(partida)
    cuerpo = "\n".join(etiquetas) + "\n\n" + movimiento + "\n"
    return cuerpo


def _etiquetas(partida: Partida) -> list[str]:
    fecha = partida.fecha.strftime("%Y.%m.%d")
    etiquetas = [
        ("Event", "ChessLab"),
        ("Site", "ChessLab"),
        ("Date", fecha),
        ("Round", "-"),
        ("White", "?"),
        ("Black", "?"),
        ("Result", partida.resultado),
    ]

    apertura = partida.apertura
    if apertura is not None:
        etiquetas.append(("ECO", apertura.eco))
        etiquetas.append(("Opening", apertura.nombre))

    fen_inicial = escribir_fen(partida.tablero_inicial, partida.turno_inicial)
    if fen_inicial != FEN_ESTANDAR:
        etiquetas.append(("SetUp", "1"))
        etiquetas.append(("FEN", fen_inicial))

    return [f'[{nombre} "{_escapar(valor)}"]' for nombre, valor in etiquetas]


def _movimiento(partida: Partida) -> str:
    tokens: list[str] = []
    primera = True
    for jugada in partida.jugadas:
        if jugada.color is Color.BLANCO:
            tokens.append(f"{jugada.numero}.")
        elif primera:
            # PGN exige ``1...`` cuando las negras mueven primero.
            tokens.append(f"{jugada.numero}...")
        tokens.append(jugada.san)
        primera = False

    tokens.append(partida.resultado)
    return _envolver(tokens)


def _envolver(tokens: list[str]) -> str:
    """Une los tokens en líneas de como máximo ``ANCHO_MAXIMO`` columnas."""
    lineas: list[str] = []
    actual = ""
    for token in tokens:
        if not actual:
            actual = token
        elif len(actual) + 1 + len(token) <= ANCHO_MAXIMO:
            actual += " " + token
        else:
            lineas.append(actual)
            actual = token
    if actual:
        lineas.append(actual)
    return "\n".join(lineas)


def _escapar(valor: str) -> str:
    """Escapa comillas y barras invertidas dentro de una etiqueta PGN."""
    return str(valor).replace("\\", "\\\\").replace('"', '\\"')

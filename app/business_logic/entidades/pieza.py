"""Piezas del ajedrez: una clase por tipo.

Cada tipo de pieza sabe **a qué casillas puede ir** (``destinos_candidatos``),
pero no sabe si el rey queda en jaque ni qué es el enroque: eso lo decide
``Tablero``, que ve la posición completa. La frontera es: la pieza conoce su
geometría; el tablero conoce las reglas que dependen de todas las piezas.

Por qué una subclase por pieza (OCP, *Open/Closed Principle*): para añadir una
pieza nueva (por ejemplo, un "arquero" de una variante) se crea una subclase con
su ``LETRA``, su ``VALOR`` y su ``destinos_candidatos``; no se toca ni una línea
de ``Tablero`` ni del motor. La alternativa —un ``enum TipoPieza`` y un
``if tipo is PEON: ... elif tipo is CABALLO: ...``— obliga a editar ese ``if`` en
cada sitio donde se pregunte por el tipo.

Las piezas son inmutables: ``posicion`` no tiene setter y ``con_posicion``
devuelve una copia. Así, cuando el tablero simula una jugada sobre un clon,
ninguna pieza real puede quedar modificada por accidente.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar, Protocol

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.posicion import (
    DESPLAZAMIENTOS_CABALLO,
    DESPLAZAMIENTOS_REY,
    Posicion,
)
from app.business_logic.errors import EntradaInvalidaError, ErrorDominio

__all__ = [
    "CLASES_POR_LETRA",
    "PIEZAS_PROMOCION",
    "Alfil",
    "Caballo",
    "Dama",
    "Peon",
    "Pieza",
    "Rey",
    "TableroParaPiezas",
    "Torre",
    "clase_de_pieza",
]


class TableroParaPiezas(Protocol):
    """Lo único que una pieza necesita saber del tablero.

    Es un ``Protocol`` (tipado estructural) y no la clase ``Tablero`` para no
    crear una dependencia circular ``tablero -> pieza -> tablero`` y, sobre
    todo, para poder probar cada pieza con un tablero falso de veinte líneas.

    Los dos últimos métodos existen porque dos piezas tienen reglas especiales:
    el peón (captura al paso) y el rey (enroque). El tablero los expone como
    métodos públicos justamente para que la pieza no tenga que llamar a
    métodos privados de otra clase.
    """

    def obtener(self, posicion: Posicion) -> Pieza | None:
        """La pieza que ocupa la casilla, o ``None`` si está vacía."""

    def en_juego(self, posicion: Posicion) -> bool:
        """True si la casilla está ocupada."""

    def puede_capturar_al_paso(self, peon: Pieza, destino: Posicion) -> bool:
        """True si ese peón puede capturar al paso en ``destino``."""

    def destinos_de_enroque(self, rey: Pieza) -> list[Posicion]:
        """Casillas a las que ese rey puede enrocar en esta posición."""


class Pieza(ABC):
    """Base de todas las piezas.

    Las subclases solo declaran ``LETRA`` (para el FEN), ``VALOR`` (material,
    para el motor) y ``destinos_candidatos``. Todo lo demás se hereda.
    """

    LETRA: ClassVar[str]
    VALOR: ClassVar[int]

    def __init__(self, color: Color, posicion: Posicion) -> None:
        if not isinstance(color, Color):
            raise ErrorDominio("El color de la pieza debe ser un valor de Color.")
        if not isinstance(posicion, Posicion):
            raise ErrorDominio("La posición de la pieza debe ser una Posicion.")
        self._color = color
        self._posicion = posicion

    @property
    def color(self) -> Color:
        """Bando al que pertenece la pieza."""
        return self._color

    @property
    def posicion(self) -> Posicion:
        """Casilla que ocupa. No tiene setter: se cambia con ``con_posicion``."""
        return self._posicion

    @property
    def letra_fen(self) -> str:
        """Letra del FEN: mayúscula para blancas, minúscula para negras."""
        return self.LETRA if self._color is Color.BLANCO else self.LETRA.lower()

    @property
    def valor(self) -> int:
        """Valor material (peón 1, caballo/alfil 3, torre 5, dama 9, rey 0).

        El rey vale 0 porque no se captura: la partida termina antes. Que valga
        0 evita que el motor "cuente" un rey como ventaja.
        """
        return self.VALOR

    @property
    def nombre(self) -> str:
        """Nombre descriptivo, por ejemplo ``"Peon negro"``."""
        return f"{type(self).__name__} {self._color.value}"

    @abstractmethod
    def destinos_candidatos(self, tablero: TableroParaPiezas) -> list[Posicion]:
        """Casillas a las que la pieza podría ir **según su geometría**.

        No filtra jaques, clavadas ni reyes capturados: de eso se encarga
        ``Tablero.movimientos_legales``. Se llaman "candidatos" precisamente
        para no confundirlos con jugadas legales.
        """

    def con_posicion(self, posicion: Posicion) -> Pieza:
        """Copia de la pieza colocada en otra casilla (misma clase y color)."""
        return type(self)(self._color, posicion)

    def __eq__(self, otro: object) -> bool:
        if not isinstance(otro, Pieza):
            return NotImplemented
        return (
            type(self) is type(otro)
            and self._color is otro._color
            and self._posicion == otro._posicion
        )

    def __hash__(self) -> int:
        return hash((type(self), self._color, self._posicion))

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._color.value}, {self._posicion.notacion})"

    def __str__(self) -> str:
        return f"{self.nombre} en {self._posicion.notacion}"


# ----------------------------------------------------------------------
# Ayudantes de geometría compartidos por varias piezas
# ----------------------------------------------------------------------


def _destinos_de_salto(
    pieza: Pieza,
    tablero: TableroParaPiezas,
    desplazamientos: tuple[tuple[int, int], ...],
) -> list[Posicion]:
    """Destinos de una pieza que salta a casillas fijas (rey y caballo).

    Puede caer en una casilla vacía o con pieza enemiga; nunca en una propia.
    Salta por encima de lo que haya: por eso no comprueba el camino.
    """
    destinos: list[Posicion] = []
    for columnas, filas in desplazamientos:
        destino = pieza.posicion.desplazar(columnas, filas)
        if destino is None:
            continue
        objetivo = tablero.obtener(destino)
        if objetivo is None or objetivo.color is not pieza.color:
            destinos.append(destino)
    return destinos


def _destinos_de_deslizamiento(
    pieza: Pieza,
    tablero: TableroParaPiezas,
    direcciones: tuple[tuple[int, int], ...],
) -> list[Posicion]:
    """Destinos de una pieza que se desliza (torre, alfil, dama).

    Avanza casilla a casilla en cada dirección y se detiene en el primer
    obstáculo: si es enemigo lo puede capturar y ahí acaba el rayo; si es
    propio, ni siquiera puede llegar.
    """
    destinos: list[Posicion] = []
    for columnas, filas in direcciones:
        destino = pieza.posicion.desplazar(columnas, filas)
        while destino is not None:
            objetivo = tablero.obtener(destino)
            if objetivo is None:
                destinos.append(destino)
            else:
                if objetivo.color is not pieza.color:
                    destinos.append(destino)
                break
            destino = destino.desplazar(columnas, filas)
    return destinos


# Direcciones que usan las piezas deslizadoras.
ORTOGONALES = ((0, 1), (1, 0), (0, -1), (-1, 0))
DIAGONALES = ((1, 1), (1, -1), (-1, -1), (-1, 1))


# ----------------------------------------------------------------------
# Las seis piezas
# ----------------------------------------------------------------------


class Peon(Pieza):
    """Avanza recto, captura en diagonal y solo mueve dos desde su fila inicial."""

    LETRA = "P"
    VALOR = 1

    # Fila de la primera línea de cada color: las blancas empiezan en la 2
    # (índice 1) y las negras en la 7 (índice 6).
    FILA_INICIAL: ClassVar[dict[Color, int]] = {Color.BLANCO: 1, Color.NEGRO: 6}

    @property
    def direccion(self) -> int:
        """+1 si avanza hacia arriba (blancas), -1 si hacia abajo (negras)."""
        return 1 if self.color is Color.BLANCO else -1

    def destinos_candidatos(self, tablero: TableroParaPiezas) -> list[Posicion]:
        destinos: list[Posicion] = []
        direccion = self.direccion

        # Avance recto: solo a casilla vacía.
        avance = self.posicion.desplazar(0, direccion)
        if avance is not None and not tablero.en_juego(avance):
            destinos.append(avance)
            # Doble avance solo desde la fila inicial y con el camino libre.
            if self.posicion.fila == self.FILA_INICIAL[self.color]:
                doble = self.posicion.desplazar(0, 2 * direccion)
                if doble is not None and not tablero.en_juego(doble):
                    destinos.append(doble)

        # Capturas en diagonal: con enemigo, o al paso si el tablero lo permite.
        for columnas in (-1, 1):
            diagonal = self.posicion.desplazar(columnas, direccion)
            if diagonal is None:
                continue
            objetivo = tablero.obtener(diagonal)
            if objetivo is None:
                if tablero.puede_capturar_al_paso(self, diagonal):
                    destinos.append(diagonal)
            elif objetivo.color is not self.color:
                destinos.append(diagonal)

        return destinos


class Caballo(Pieza):
    """Salta en L; es la única pieza que pasa por encima de las demás."""

    LETRA = "N"
    VALOR = 3

    def destinos_candidatos(self, tablero: TableroParaPiezas) -> list[Posicion]:
        return _destinos_de_salto(self, tablero, DESPLAZAMIENTOS_CABALLO)


class Alfil(Pieza):
    """Se desliza por las diagonales."""

    LETRA = "B"
    VALOR = 3

    def destinos_candidatos(self, tablero: TableroParaPiezas) -> list[Posicion]:
        return _destinos_de_deslizamiento(self, tablero, DIAGONALES)


class Torre(Pieza):
    """Se desliza por filas y columnas."""

    LETRA = "R"
    VALOR = 5

    def destinos_candidatos(self, tablero: TableroParaPiezas) -> list[Posicion]:
        return _destinos_de_deslizamiento(self, tablero, ORTOGONALES)


class Dama(Pieza):
    """Se desliza por filas, columnas y diagonales (torre + alfil)."""

    LETRA = "Q"
    VALOR = 9

    def destinos_candidatos(self, tablero: TableroParaPiezas) -> list[Posicion]:
        return _destinos_de_deslizamiento(self, tablero, ORTOGONALES + DIAGONALES)


class Rey(Pieza):
    """Una casilla en cualquier dirección, más el enroque."""

    LETRA = "K"
    VALOR = 0

    def destinos_candidatos(self, tablero: TableroParaPiezas) -> list[Posicion]:
        destinos = _destinos_de_salto(self, tablero, DESPLAZAMIENTOS_REY)
        # El enroque lo decide el tablero: depende de derechos, torres,
        # casillas vacías y casillas amenazadas, no solo del rey.
        destinos += tablero.destinos_de_enroque(self)
        return destinos


# ----------------------------------------------------------------------
# Catálogos para la persistencia (FEN y ORM)
# ----------------------------------------------------------------------

# Una letra de FEN (sin importar mayúscula) -> clase de pieza.
CLASES_POR_LETRA: dict[str, type[Pieza]] = {
    "P": Peon,
    "N": Caballo,
    "B": Alfil,
    "R": Torre,
    "Q": Dama,
    "K": Rey,
}

# A qué piezas puede promocionar un peón. Nunca a peón ni a rey.
PIEZAS_PROMOCION: tuple[type[Pieza], ...] = (Dama, Torre, Alfil, Caballo)


def clase_de_pieza(letra: str) -> type[Pieza]:
    """Clase de pieza a partir de su letra de FEN (``"q"`` -> ``Dama``).

    La usan el lector de FEN y el de CSV para no repetir el diccionario.

    Lanza
    -----
    EntradaInvalidaError
        Si la letra no corresponde a ninguna pieza (HTTP 400 al importar).
    """
    try:
        return CLASES_POR_LETRA[letra.upper()]
    except (KeyError, AttributeError) as error:
        raise EntradaInvalidaError(f"Letra de pieza desconocida: {letra!r}.") from error

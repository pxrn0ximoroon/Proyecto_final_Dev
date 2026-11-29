"""Casillas del tablero: la geometría, sin reglas.

``Posicion`` no sabe qué es un peón ni qué es el jaque; solo sabe en qué casilla
está y cómo desplazarse. Esa ignorancia es deliberada: al ser un valor inmutable
y barato se puede usar como clave de diccionario y recorrer el tablero millones
de veces sin crear objetos nuevos.

Convención de coordenadas (la del FEN, la misma que usó el proyecto base):

- ``columna`` 0 = a ... 7 = h
- ``fila`` 0 = fila 1 ... 7 = fila 8

O sea, ``Posicion(4, 3)`` es ``e4``. Las blancas avanzan hacia filas mayores.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.business_logic.errors import EntradaInvalidaError, ErrorDominio

__all__ = [
    "CASILLAS",
    "COLUMNAS",
    "DESPLAZAMIENTOS_CABALLO",
    "DESPLAZAMIENTOS_REY",
    "DIAGONALES",
    "ORTOGONALES",
    "Posicion",
]

# Letras de las columnas, de la "a" a la "h".
COLUMNAS = "abcdefgh"

# Las ocho direcciones del rey. El caballo se define como combinaciones de
# "dos y uno" y las piezas deslizadoras usan subconjuntos de estas mismas
# direcciones, así que no hay dos tablas de direcciones que puedan
# desincronizarse.
DESPLAZAMIENTOS_REY = ((0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1))

# Los ocho saltos del caballo.
DESPLAZAMIENTOS_CABALLO = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))

# Direcciones de las piezas que se deslizan. Se definen aquí (y no en
# ``pieza.py``) porque son geometría pura y las necesitan tanto las piezas
# (para generar destinos) como el tablero (para saber qué casillas atacan).
ORTOGONALES = ((0, 1), (1, 0), (0, -1), (-1, 0))
DIAGONALES = ((1, 1), (1, -1), (-1, -1), (-1, 1))


@dataclass(frozen=True, order=True, slots=True)
class Posicion:
    """Una casilla del tablero.

    ``frozen=True``: una casilla es un valor, no un objeto que se mute. Eso
    permite compartir instancias (ver ``CASILLAS``) sin que un tablero pueda
    contaminar a otro.

    ``slots=True``: cada casilla se crea y se lee muchísimo al generar
    movimientos; sin el diccionario de atributos por objeto ocupa menos y se
    accede más rápido.

    ``order=True`` y el ``__hash__`` manual vienen del proyecto base: el hash
    automático de un dataclass construye una tupla en cada llamada, y aquí el
    hash es la clave del diccionario de piezas del tablero.
    """

    columna: int
    fila: int

    def __post_init__(self) -> None:
        """Valida que la casilla esté dentro del tablero.

        ``bool`` es subclase de ``int`` en Python, así que ``Posicion(True, 0)``
        se aceptaría como ``(1, 0)``; se descarta explícitamente para no
        esconder un error de programación detrás de un valor válido.
        """
        if isinstance(self.columna, bool) or isinstance(self.fila, bool):
            raise ErrorDominio("La posición debe usar números enteros, no booleanos.")
        if not isinstance(self.columna, int) or not isinstance(self.fila, int):
            raise ErrorDominio("La posición debe usar números enteros.")
        if not 0 <= self.columna <= 7:
            raise ErrorDominio("La columna debe estar entre 0 (a) y 7 (h).")
        if not 0 <= self.fila <= 7:
            raise ErrorDominio("La fila debe estar entre 0 (1) y 7 (8).")

    def __hash__(self) -> int:
        """Hash sin crear tuplas: ``columna * 8 + fila`` identifica cada casilla."""
        return self.columna * 8 + self.fila

    @classmethod
    def desde_notacion(cls, texto: str) -> Posicion:
        """Construye la casilla desde notación algebraica, por ejemplo ``"e4"``.

        Acepta mayúsculas y espacios (``" E4 "``) porque el texto viene de un
        formulario.

        Lanza
        -----
        EntradaInvalidaError
            Si no es una casilla entre a1 y h8.
        """
        if not isinstance(texto, str):
            raise EntradaInvalidaError(
                f"La posición debe escribirse como texto, no {type(texto).__name__}."
            )
        limpio = texto.strip().lower()
        if len(limpio) != 2 or limpio[0] not in COLUMNAS or limpio[1] not in "12345678":
            raise EntradaInvalidaError(
                f"Posición inválida: {texto!r}. Use el formato a1-h8."
            )
        return cls(COLUMNAS.index(limpio[0]), int(limpio[1]) - 1)

    @property
    def notacion(self) -> str:
        """Notación algebraica de la casilla, por ejemplo ``"e4"``."""
        return f"{COLUMNAS[self.columna]}{self.fila + 1}"

    @property
    def es_oscura(self) -> bool:
        """True si la casilla es oscura (a1 es oscura).

        Lo usa la plantilla del tablero para alternar colores. a1 es (0, 0), así
        que "oscura" es suma par; compararlo con 1 es el error clásico al
        copiar el criterio de "casillas alternas" sin mirar cuál es cuál.
        """
        return (self.columna + self.fila) % 2 == 0

    def desplazar(self, columnas: int, filas: int) -> Posicion | None:
        """Casilla desplazada, o ``None`` si se sale del tablero.

        Devolver ``None`` en vez de lanzar excepción deja recorrer el tablero en
        un bucle sin ``try``. La casilla devuelta sale del catálogo ``CASILLAS``
        (objetos compartidos e inmutables), no de una construcción nueva.
        """
        nueva_columna = self.columna + columnas
        nueva_fila = self.fila + filas
        if not (0 <= nueva_columna <= 7 and 0 <= nueva_fila <= 7):
            return None
        return CASILLAS[nueva_fila * 8 + nueva_columna]

    def vecinos(self) -> list[Posicion]:
        """Las casillas adyacentes que están dentro del tablero."""
        return [
            destino
            for columnas, filas in DESPLAZAMIENTOS_REY
            if (destino := self.desplazar(columnas, filas)) is not None
        ]

    def __str__(self) -> str:
        return self.notacion


# Las 64 casillas, en el orden ``fila * 8 + columna``. Se construyen una vez al
# importar el módulo; ``desplazar`` devuelve de aquí en lugar de crear una
# casilla nueva, que es la operación más caliente del motor.
CASILLAS: tuple[Posicion, ...] = tuple(
    Posicion(columna, fila) for fila in range(8) for columna in range(8)
)

"""Lectura y escritura de FEN.

El FEN es el formato puente entre la base de datos y el ``Tablero`` de dominio.
Este módulo es el único sitio de ``persistence`` que conoce la notación; el
controller no debe importarlo directamente (para eso está el puerto
``FenCodec`` que se acordará con Andres).

API deliberadamente pequeña y sin DTOs propios:

- ``leer_fen(texto) -> (Tablero, Color)``: el turno no vive en ``Tablero``,
  vive en ``Partida``; por eso se devuelve aparte.
- ``escribir_fen(tablero, turno, ...) -> str``: los contadores de medio
  movimiento y número de jugada son opcionales porque ``Tablero`` no los
  guarda; se usan para conservar el FEN tal como llegó.

Cualquier texto malformado se traduce a ``FenInvalidoError`` (400 en la
interfaz), nunca a una excepción de SQLAlchemy, de ``int`` o de ``Posicion``.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.pieza import Peon, Pieza, Rey, Torre, clase_de_pieza
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import ErrorDominio, FenInvalidoError

__all__ = ["escribir_fen", "leer_fen"]

_LETRAS_PIEZA = set("pnbrqkPNBRQK")
_DERECHOS = "KQkq"


def leer_fen(texto: str) -> tuple[Tablero, Color]:
    """Convierte un FEN en ``(tablero, turno)``.

    Acepta FEN de 4, 5 o 6 campos. Los contadores de medio movimiento y número
    de jugada se validan si vienen, pero no se devuelven porque ``Tablero`` no
    los modela.

    Lanza
    -----
    FenInvalidoError
        Si el texto no es un FEN válido: filas, piezas, turno, derechos de
        enroque, casilla al paso, reyes o contadores.
    """
    if not isinstance(texto, str):
        raise FenInvalidoError(f"El FEN debe ser texto, no {type(texto).__name__}.")

    campos = texto.strip().split()
    if not 4 <= len(campos) <= 6:
        raise FenInvalidoError(
            "Un FEN debe tener entre 4 y 6 campos separados por espacios."
        )

    colocacion, turno_texto, enroque_texto, al_paso_texto = campos[:4]
    contadores = campos[4:]

    piezas = _leer_colocacion(colocacion)
    turno = _leer_turno(turno_texto)
    derechos = _leer_derechos(enroque_texto)
    por_casilla = {pieza.posicion: pieza for pieza in piezas}

    _validar_derechos(derechos, por_casilla)
    ultima_jugada = _leer_al_paso(al_paso_texto, turno, por_casilla)

    if len(contadores) >= 1:
        _leer_entero(contadores[0], "medio movimiento", minimo=0)
    if len(contadores) >= 2:
        _leer_entero(contadores[1], "número de jugada", minimo=1)

    try:
        tablero = Tablero(piezas, derechos, ultima_jugada)
    except ErrorDominio as exc:
        raise FenInvalidoError(f"Posición inválida: {exc}") from exc

    _validar_reyes(tablero)
    _validar_posicion_legal(tablero, turno)
    return tablero, turno


def escribir_fen(
    tablero: Tablero,
    turno: Color,
    *,
    medio_movimientos: int = 0,
    numero_jugada: int = 1,
) -> str:
    """Serializa un ``Tablero`` y un turno a FEN.

    ``medio_movimientos`` y ``numero_jugada`` no se guardan en ``Tablero``; el
    llamador los conserva si los necesita. Por defecto se escriben ``0`` y
    ``1``, que es lo habitual al empezar una partida.

    Lanza
    -----
    FenInvalidoError
        Si el tablero no tiene un rey de cada color, si los derechos de enroque
        no corresponden a las piezas, o si los contadores no son válidos.
    """
    if not isinstance(tablero, Tablero):
        raise FenInvalidoError("Se esperaba un Tablero para escribir el FEN.")
    if not isinstance(turno, Color):
        raise FenInvalidoError("El turno debe ser un Color.")
    if (
        not isinstance(medio_movimientos, int)
        or isinstance(medio_movimientos, bool)
        or medio_movimientos < 0
    ):
        raise FenInvalidoError("Los medio movimientos deben ser un entero >= 0.")
    if (
        not isinstance(numero_jugada, int)
        or isinstance(numero_jugada, bool)
        or numero_jugada < 1
    ):
        raise FenInvalidoError("El número de jugada debe ser un entero >= 1.")

    _validar_reyes(tablero)
    por_casilla = {pieza.posicion: pieza for pieza in tablero.piezas()}
    _validar_derechos(tablero.derechos_enroque, por_casilla)
    _validar_turno_respecto_a_la_ultima_jugada(tablero, turno)
    _validar_posicion_legal(tablero, turno)

    filas: list[str] = []
    for fila in range(7, -1, -1):
        celdas: list[str] = []
        vacias = 0
        for columna in range(8):
            pieza = tablero.obtener(Posicion(columna, fila))
            if pieza is None:
                vacias += 1
                continue
            if vacias:
                celdas.append(str(vacias))
                vacias = 0
            celdas.append(pieza.letra_fen)
        if vacias:
            celdas.append(str(vacias))
        filas.append("".join(celdas))

    derechos = "".join(derecho for derecho in _DERECHOS if derecho in tablero.derechos_enroque)
    al_paso = _al_paso_fen(tablero) or "-"
    return (
        f"{'/'.join(filas)} {turno.letra_fen} {derechos or '-'} {al_paso} "
        f"{medio_movimientos} {numero_jugada}"
    )


# ----------------------------------------------------------------------
# Lectura
# ----------------------------------------------------------------------


def _leer_colocacion(colocacion: str) -> list[Pieza]:
    """Convierte la primera parte del FEN en piezas colocadas."""
    filas = colocacion.split("/")
    if len(filas) != 8:
        raise FenInvalidoError("El FEN debe describir exactamente 8 filas.")

    piezas: list[Pieza] = []
    for indice, fila in enumerate(filas):
        fila_real = 7 - indice
        columna = 0
        digito_anterior = False
        for simbolo in fila:
            if simbolo in "0123456789":
                if simbolo not in "12345678" or digito_anterior:
                    raise FenInvalidoError(f"Fila de FEN inválida: {fila!r}.")
                columna += int(simbolo)
                digito_anterior = True
                if columna > 8:
                    raise FenInvalidoError(f"Fila de FEN inválida: {fila!r}.")
                continue

            if simbolo not in _LETRAS_PIEZA:
                raise FenInvalidoError(f"Pieza desconocida en el FEN: {simbolo!r}.")
            if columna >= 8:
                raise FenInvalidoError(f"Fila de FEN inválida: {fila!r}.")

            color = Color.BLANCO if simbolo.isupper() else Color.NEGRO
            try:
                clase = clase_de_pieza(simbolo)
                pieza = clase(color, Posicion(columna, fila_real))
            except ErrorDominio as exc:
                raise FenInvalidoError(f"Pieza inválida en el FEN: {simbolo!r}.") from exc

            if isinstance(pieza, Peon) and fila_real in (0, 7):
                raise FenInvalidoError("Un peón no puede estar en la primera ni en la última fila.")

            piezas.append(pieza)
            columna += 1
            digito_anterior = False

        if columna != 8:
            raise FenInvalidoError(f"La fila {fila!r} no ocupa 8 casillas.")

    return piezas


def _leer_turno(texto: str) -> Color:
    """``w``/``b`` del FEN a ``Color``."""
    if texto == "w":
        return Color.BLANCO
    if texto == "b":
        return Color.NEGRO
    raise FenInvalidoError(f"Turno inválido en el FEN: {texto!r}.")


def _leer_derechos(texto: str) -> set[str]:
    """Derechos de enroque del FEN (``-`` o un subconjunto de ``KQkq``)."""
    if texto == "-":
        return set()
    derechos = set(texto)
    if not derechos or any(derecho not in _DERECHOS for derecho in derechos):
        raise FenInvalidoError(f"Derechos de enroque inválidos: {texto!r}.")
    if len(derechos) != len(texto):
        raise FenInvalidoError(f"Derechos de enroque repetidos: {texto!r}.")
    return derechos


def _validar_derechos(derechos: Iterable[str], por_casilla: dict[Posicion, Pieza]) -> None:
    """Comprueba que los derechos correspondan a reyes y torres en su sitio."""
    derechos = set(derechos)
    if not derechos <= set(_DERECHOS):
        raise FenInvalidoError("Hay derechos de enroque desconocidos.")

    requisitos = {
        "K": (Posicion(4, 0), Posicion(7, 0), Color.BLANCO, Rey, Torre),
        "Q": (Posicion(4, 0), Posicion(0, 0), Color.BLANCO, Rey, Torre),
        "k": (Posicion(4, 7), Posicion(7, 7), Color.NEGRO, Rey, Torre),
        "q": (Posicion(4, 7), Posicion(0, 7), Color.NEGRO, Rey, Torre),
    }
    for derecho in derechos:
        pos_rey, pos_torre, color, clase_rey, clase_torre = requisitos[derecho]
        rey = por_casilla.get(pos_rey)
        torre = por_casilla.get(pos_torre)
        if not isinstance(rey, clase_rey) or rey.color is not color:
            raise FenInvalidoError(
                f"El derecho {derecho!r} exige el rey {color.value} en {pos_rey.notacion}."
            )
        if not isinstance(torre, clase_torre) or torre.color is not color:
            raise FenInvalidoError(
                f"El derecho {derecho!r} exige una torre {color.value} en {pos_torre.notacion}."
            )


def _leer_al_paso(
    texto: str, turno: Color, por_casilla: dict[Posicion, Pieza]
) -> Movimiento | None:
    """Reconstruye la última jugada a partir de la casilla al paso del FEN.

    ``Tablero`` necesita el ``Movimiento`` completo (no solo la casilla) para
    saber si la captura al paso está disponible. El FEN guarda el destino del
    peón que acaba de avanzar dos casillas; el origen se deduce de la fila.
    """
    if texto == "-":
        return None

    try:
        objetivo = Posicion.desde_notacion(texto)
    except ErrorDominio as exc:
        raise FenInvalidoError(f"Casilla al paso inválida: {texto!r}.") from exc

    if turno is Color.BLANCO:
        if objetivo.fila != 5:
            raise FenInvalidoError("Con las blancas a mover, la casilla al paso debe estar en la fila 6.")
        fila_origen = 6
        fila_victima = 4
        color_victima = Color.NEGRO
    else:
        if objetivo.fila != 2:
            raise FenInvalidoError("Con las negras a mover, la casilla al paso debe estar en la fila 3.")
        fila_origen = 1
        fila_victima = 3
        color_victima = Color.BLANCO

    if objetivo in por_casilla:
        raise FenInvalidoError("La casilla al paso debe estar vacía.")

    victima = por_casilla.get(Posicion(objetivo.columna, fila_victima))
    if not isinstance(victima, Peon) or victima.color is not color_victima:
        raise FenInvalidoError(
            "La casilla al paso no corresponde a un peón rival que acabe de avanzar dos casillas."
        )

    return Movimiento(
        Posicion(objetivo.columna, fila_origen),
        Posicion(objetivo.columna, fila_victima),
    )


def _leer_entero(texto: str, nombre: str, *, minimo: int) -> int:
    """Convierte un contador del FEN, rechazando signos y valores bajos."""
    if not texto.isdigit():
        raise FenInvalidoError(f"El {nombre} del FEN debe ser un entero.")
    valor = int(texto)
    if valor < minimo:
        raise FenInvalidoError(f"El {nombre} del FEN debe ser >= {minimo}.")
    return valor


# ----------------------------------------------------------------------
# Escritura
# ----------------------------------------------------------------------


def _al_paso_fen(tablero: Tablero) -> str | None:
    """Casilla al paso que corresponde a la última jugada, si fue un avance doble."""
    ultima = tablero.ultima_jugada
    if ultima is None:
        return None
    if ultima.origen.columna != ultima.destino.columna:
        return None
    if abs(ultima.destino.fila - ultima.origen.fila) != 2:
        return None
    pieza = tablero.obtener(ultima.destino)
    if not isinstance(pieza, Peon):
        return None
    fila = (ultima.origen.fila + ultima.destino.fila) // 2
    return Posicion(ultima.destino.columna, fila).notacion


# ----------------------------------------------------------------------
# Validaciones de posición
# ----------------------------------------------------------------------


def _validar_reyes(tablero: Tablero) -> None:
    """Exige exactamente un rey de cada color."""
    for color in (Color.BLANCO, Color.NEGRO):
        reyes = [
            pieza
            for pieza in tablero.piezas(color)
            if isinstance(pieza, Rey)
        ]
        if len(reyes) != 1:
            raise FenInvalidoError(
                f"La posición debe tener exactamente un rey {color.value}."
            )


def _validar_turno_respecto_a_la_ultima_jugada(tablero: Tablero, turno: Color) -> None:
    """El turno debe ser del rival de la pieza que acaba de mover.

    Sin esta comprobación se podría escribir un FEN con la casilla al paso y un
    turno que no le corresponde; ``leer_fen`` lo rechazaría después. La pieza
    movida está en ``ultima_jugada.destino`` (también en enroque, promoción y
    captura al paso).
    """
    ultima = tablero.ultima_jugada
    if ultima is None:
        return
    pieza = tablero.obtener(ultima.destino)
    if pieza is not None and pieza.color is turno:
        raise FenInvalidoError(
            "El turno debe ser del rival de la pieza que acaba de mover."
        )


def _validar_posicion_legal(tablero: Tablero, turno: Color) -> None:
    """Rechaza posiciones donde el bando que NO mueve está en jaque.

    Ese bando acaba de mover; si su rey quedó amenazado, la posición es
    ilegal. El bando al que le toca sí puede estar en jaque.
    """
    try:
        if tablero.esta_en_jaque(turno.contrario):
            raise FenInvalidoError(
                "Posición ilegal: el bando que no mueve tiene el rey en jaque."
            )
    except FenInvalidoError:
        raise
    except ErrorDominio as exc:
        raise FenInvalidoError(f"Posición inválida: {exc}") from exc

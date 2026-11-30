"""Utilidades compartidas por las pruebas del tablero y del *perft*.

No es un módulo de producción: aquí vive el lector de FEN **de las pruebas**.
El FEN real (``persistence/fen_io.py``) es responsabilidad de Alejandro; para
comprobar las reglas contra posiciones conocidas basta este lector mínimo.

Se llama ``apoyo`` y no ``test_...`` para que pytest no intente ejecutarlo.
"""

from __future__ import annotations

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.pieza import Pieza, clase_de_pieza
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import Tablero


def tablero_desde_fen(fen: str) -> tuple[Tablero, Color]:
    """Construye ``(tablero, turno)`` desde un FEN completo.

    Solo se usa en pruebas: interpreta colocación, derechos de enroque y
    captura al paso. Los contadores de jugadas del FEN se ignoran.

    Para la captura al paso se reconstruye la última jugada (el avance doble
    del peón) porque ``Tablero`` la necesita para decidir si hay captura
    disponible; el FEN solo guarda la casilla de destino.
    """
    campos = fen.split()
    if len(campos) < 4:
        raise ValueError(f"FEN incompleto: {fen!r}")
    colocacion, turno, enroque, al_paso = campos[:4]

    filas = colocacion.split("/")
    if len(filas) != 8:
        raise ValueError(f"El FEN debe tener 8 filas: {colocacion!r}")

    piezas: list[Pieza] = []
    # El FEN empieza por la fila 8, así que se recorre al revés.
    for indice, fila in enumerate(reversed(filas)):
        columna = 0
        for simbolo in fila:
            if simbolo.isdigit():
                columna += int(simbolo)
                continue
            clase = clase_de_pieza(simbolo)
            color = Color.BLANCO if simbolo.isupper() else Color.NEGRO
            piezas.append(clase(color, Posicion(columna, indice)))
            columna += 1
        if columna != 8:
            raise ValueError(f"Cada fila del FEN debe describir 8 casillas: {fila!r}")

    derechos = set() if enroque == "-" else set(enroque)

    ultima_jugada = None
    if al_paso != "-":
        objetivo = Posicion.desde_notacion(al_paso)
        if objetivo.fila == 2:
            # Las blancas acaban de jugar el peón de la columna: e2-e4.
            ultima_jugada = Movimiento(Posicion(objetivo.columna, 1), Posicion(objetivo.columna, 3))
        else:
            # Las negras acaban de jugar el peón de la columna: e7-e5.
            ultima_jugada = Movimiento(Posicion(objetivo.columna, 6), Posicion(objetivo.columna, 4))

    return Tablero(piezas, derechos, ultima_jugada), Color.desde_texto(turno)


def tablero_a_fen(tablero: Tablero, turno: Color = Color.BLANCO) -> str:
    """Escribe un FEN a partir de un tablero. **Solo para pruebas.**

    Es el inverso del lector de arriba y sirve para comprobar que un FEN va y
    vuelve sin perder información (piezas, derechos y captura al paso). El
    adaptador real de producción es ``persistence/fen_io.py``.
    """
    filas: list[str] = []
    for fila in range(7, -1, -1):
        texto = ""
        vacias = 0
        for columna in range(8):
            pieza = tablero.obtener(Posicion(columna, fila))
            if pieza is None:
                vacias += 1
                continue
            if vacias:
                texto += str(vacias)
                vacias = 0
            texto += pieza.letra_fen
        if vacias:
            texto += str(vacias)
        filas.append(texto)

    enroque = "".join(sorted(tablero.derechos_enroque)) or "-"

    al_paso = "-"
    ultima = tablero.ultima_jugada
    if (
        ultima is not None
        and ultima.origen.columna == ultima.destino.columna
        and abs(ultima.destino.fila - ultima.origen.fila) == 2
    ):
        intermedia = (ultima.origen.fila + ultima.destino.fila) // 2
        al_paso = Posicion(ultima.destino.columna, intermedia).notacion

    return f"{'/'.join(filas)} {turno.letra_fen} {enroque} {al_paso} 0 1"


def perft(tablero: Tablero, color: Color, profundidad: int) -> int:
    """Número de rutas de ``profundidad`` jugadas legales desde la posición.

    Se aplica con ``_aplicar`` (sin revalidar) porque cada movimiento sale ya
    filtrado por ``movimientos_legales``; revalidarlo duplicaría el trabajo sin
    comprobar nada nuevo.
    """
    if profundidad == 0:
        return 1
    total = 0
    for movimiento in tablero.movimientos_legales(color):
        hijo = tablero.clonar()
        hijo._aplicar(movimiento)
        total += perft(hijo, color.contrario, profundidad - 1)
    return total


# Las seis posiciones de referencia y sus valores de python-chess, las mismas
# que usó el proyecto base. Entre una y otra se va quitando algo que la
# anterior sí tenía: enroque por los dos lados, captura al paso, promoción con
# y sin captura, y una posición donde el rey ya está en jaque.
POSICIONES_DE_REFERENCIA: tuple[tuple[str, str | None, tuple[int, ...]], ...] = (
    ("Inicial", None, (20, 400, 8902)),
    (
        "Kiwipete",
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        (48, 2039, 97862),
    ),
    ("Al paso", "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", (14, 191, 2812)),
    (
        "Promoción",
        "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
        (6, 264, 9467),
    ),
    (
        "Enroque mixto",
        "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
        (44, 1486, 62379),
    ),
    (
        "Jaque",
        "r4rk1/1pp1qppp/p1np1n2/1B2p1b1/4P3/1BN1P3/PPP2PPP/2KR3R w - - 0 1",
        (37, 1332, 46596),
    ),
)

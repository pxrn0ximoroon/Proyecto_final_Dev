"""Prueba de humo de la ventana jugable: ``python smoke_ventana.py``.

Comprueba lo que las pruebas de ``tests/`` no pueden comprobar, porque allí no
se abre ninguna ventana: que **lo que se ve y lo que se clican son la misma
casilla**.

Es la prueba que hizo falta cuando el tablero salía del revés. El síntoma era
que las piezas negras aparecían abajo y, al hacer clic en una de ellas, se movía
una blanca. Ni el modelo ni el controlador tienen nada que ver: el error estaba
en que el dibujo colocaba cada casilla en una fila de pantalla y el clic la
buscaba en la contraria. Por eso la comprobación es *visual*: se leen del
lienzo los números de fila y las letras de columna que se han dibujado de
verdad, y se deduce de ahí dónde ha quedado cada casilla, en vez de fiarse de la
función que hace el mapeo (que es justo lo que hay que demostrar).

Lo que se comprueba:

* los números y las letras dibujados dicen qué casilla hay en cada sitio,
* la pieza pintada en el centro de una casilla es la del modelo,
* un clic en el sitio donde se ve una pieza selecciona esa misma pieza,
* al girar el tablero sigue cumpliéndose (y ahora con el 180º correcto),
* con "los dos colores" el tablero no se atenúa nunca, porque siempre es tu turno,
* al entrar con un bando, el tablero se coloca solo con ese bando abajo.

Cada parte **abre su propia ventana con el bando que necesita**, en vez de cambiar
el bando de una ventana que ya está en pantalla. Es lo que hace
``main_ventana``: el bando se elige en la ventana de arranque y llega al
constructor, y dentro de la partida ya no se puede cambiar. Y abrir una ventana
por parte tiene una ventaja práctica: cada ``Tk()`` se destruye al terminar, así
que las partes no se pisan entre sí.

No forma parte de la batería de pruebas: necesita pantalla y abre ventanas. Se
ejecuta a mano con ``python smoke_ventana.py``.
"""

from __future__ import annotations

import sys
import tkinter as tk
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

RAIZ = Path(__file__).resolve().parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from models.enums import Color  # noqa: E402
from models.pieza import SIMBOLOS  # noqa: E402
from models.posicion import Posicion  # noqa: E402
from views.ventana import (  # noqa: E402
    FONDO,
    LADO_CASILLA,
    MARGEN,
    VentanaAjedrez,
)

fallos: list[str] = []


def comprobar(condicion: bool, descripcion: str) -> None:
    print(f"  {'OK   ' if condicion else 'FALLO'} {descripcion}")
    if not condicion:
        fallos.append(descripcion)


# ---------------------------------------------------------------------------
# Lectura del lienzo: qué se ve, según lo que se ha dibujado de verdad
# ---------------------------------------------------------------------------

SIMBOLOS_TODOS = set(SIMBOLOS.values())


def textos(ventana: VentanaAjedrez) -> list[tuple[float, float, str]]:
    """Los textos del lienzo como ``(x, y, texto)``, en orden de dibujo."""
    return [
        (
            float(ventana.lienzo.coords(item)[0]),
            float(ventana.lienzo.coords(item)[1]),
            str(ventana.lienzo.itemcget(item, "text")),
        )
        for item in ventana.lienzo.find_all()
        if ventana.lienzo.type(item) == "text"
    ]


def fila_de_pantalla(y: float) -> int:
    """Fila de pantalla (0 = arriba) en la que está algo a esa altura."""
    return int((y - MARGEN) // LADO_CASILLA)


def columna_de_pantalla(x: float) -> int:
    """Columna de pantalla (0 = izquierda) en la que está algo a ese ancho."""
    return int((x - MARGEN) // LADO_CASILLA)


def casilla_bajo(ventana: VentanaAjedrez, x: float, y: float) -> tuple[int, int]:
    """La casilla de *pantalla* (columna, fila) que hay bajo un punto."""
    return columna_de_pantalla(x), fila_de_pantalla(y)


def rotulo_de_fila(ventana: VentanaAjedrez, fila_pantalla: int) -> str | None:
    """El número de fila que se ha dibujado a la altura de esa fila."""
    for _, y, texto in textos(ventana):
        if texto in "12345678" and len(texto) == 1 and fila_de_pantalla(y) == fila_pantalla:
            return texto
    return None


def rotulos_de_columna(ventana: VentanaAjedrez) -> dict[int, str]:
    """Las letras de columna dibujadas, por columna de pantalla.

    Se leen **todas** las que hay fuera del tablero (las que se dibujan en el
    borde de arriba y en el de abajo). Las de arriba y las de abajo tienen que
    decir lo mismo: si no, el tablero está mal colocado en horizontal.
    """
    encontradas: dict[int, str] = {}
    for x, _, texto in textos(ventana):
        if len(texto) == 1 and texto in "abcdefgh":
            encontradas.setdefault(columna_de_pantalla(x), texto)
    return encontradas


def simbolo_en(ventana: VentanaAjedrez, x: float, y: float) -> str | None:
    """El símbolo de pieza pintado en el centro de una casilla, si hay alguno."""
    for px, py, texto in textos(ventana):
        if texto in SIMBOLOS_TODOS and abs(px - x) < LADO_CASILLA / 2 and abs(py - y) < LADO_CASILLA / 2:
            return texto
    return None


def atenuado(ventana: VentanaAjedrez) -> int:
    """Cuántas casillas están cubiertas por la capa de "no es tu turno".

    Se cuentan solo los rectángulos de ese color: el tablero también usa
    cuadrados con trama para marcar la última jugada y el jaque, y esos no
    cuentan.
    """
    return sum(
        1
        for item in ventana.lienzo.find_all()
        if ventana.lienzo.type(item) == "rectangle"
        and ventana.lienzo.itemcget(item, "fill") == FONDO
        and ventana.lienzo.itemcget(item, "stipple")
    )


def clic_en(ventana: VentanaAjedrez, x: float, y: float) -> None:
    """Simula un clic del ratón en un punto del lienzo."""
    ventana.lienzo.event_generate("<Button-1>", x=int(x), y=int(y))
    ventana.root.update()


def clic_en_casilla_de_pantalla(ventana: VentanaAjedrez, columna: int, fila: int) -> None:
    """Clica en el centro de la casilla que está en ese sitio de la pantalla."""
    x = MARGEN + columna * LADO_CASILLA + LADO_CASILLA / 2
    y = MARGEN + fila * LADO_CASILLA + LADO_CASILLA / 2
    clic_en(ventana, x, y)


@contextmanager
def ventana_abierta(color: Color | None) -> Iterator[VentanaAjedrez]:
    """Abre una ventana **entrando ya con ese bando** y la cierra al salir.

    Antes esta parte del guion cambiaba el bando de la ventana que ya estaba
    abierta, con el selector del panel. Ese selector ya no existe: el bando se
    elige en la ventana de arranque (``views/ventana_arranque.py``) y se pasa al
    constructor, y a partir de ahí no se puede cambiar. Por eso cada comprobación
    abre su propia ventana, que es exactamente lo que hace ``main_ventana``.

    Cada ventana vive en su propio ``Tk()`` y se destruye al terminar la parte, así
    que las partes no se pisan: si compartieran una, los tableros de la anterior
    seguirían encima y los clicsTropezarían con el que no es.

    La ventana tiene que estar **mapeada**: Tk no reparte a una ventana retirada
    los eventos generados con ``event_generate``, así que con ``withdraw()``
    ningún clic llegaría al tablero y la parte no comprobaría nada. Se deja fuera
    de la pantalla y sin opacidad para no molestar.
    """
    root = tk.Tk()
    root.attributes("-alpha", 0.0)
    root.geometry("+%d+%d" % (20000, 20000))
    root.update()
    try:
        ventana = VentanaAjedrez(root, color=color)
        # Tras construir la ventana hay que dejarla asentar: el primer
        # ``event_generate`` se pierde si Tk todavía no ha procesado el mapa de la
        # ventana, y la comprobación fallaría sin que nada esté roto.
        for _ in range(3):
            root.update()
        silenciar_dialogos()
        yield ventana
    finally:
        root.destroy()


def texto_de_aviso(ventana: VentanaAjedrez) -> list[str]:
    """Las líneas del panel de avisos, para poder buscar texto dentro."""
    return ventana.avisos.get("1.0", "end").splitlines()


def silenciar_dialogos() -> None:
    """Contesta sola a los diálogos, para que la prueba no se quede esperando.

    Hace falta desde que cambiar de bando con la partida empezada puede preguntar
    cosas: en una prueba de humo no hay nadie que conteste, y un ``askyesno`` sin
    responder deja el script colgado.

    Se parchea ``tkinter.messagebox`` y no el módulo de la ventana que lo
    importa, porque ese módulo se mueve con cada refactor de la vista y esto no
    tiene por qué enterarse.
    """
    tk.messagebox.askyesno = lambda *argumentos, **opciones: True
    tk.messagebox.askstring = lambda *argumentos, **opciones: "partida de prueba"



# ---------------------------------------------------------------------------
# Las comprobaciones
# ---------------------------------------------------------------------------


def parte_posicion_inicial(ventana: VentanaAjedrez) -> None:
    print("\n1) Posición inicial, sin girar")
    ventana.controlador.partida.reiniciar()
    ventana._nueva_partida()
    ventana._refrescar()

    comprobar(
        rotulo_de_fila(ventana, 0) == "8",
        "arriba del todo está la fila 8",
    )
    comprobar(rotulo_de_fila(ventana, 7) == "1", "abajo del todo está la fila 1")
    comprobar(
        [rotulo_de_fila(ventana, fila) for fila in range(8)] == list("87654321"),
        "las filas de arriba abajo son 8,7,6,5,4,3,2,1",
    )
    comprobar(
        [rotulos_de_columna(ventana).get(columna) for columna in range(8)] == list("abcdefgh"),
        "las columnas de izquierda a derecha son a,b,c,d,e,f,g,h",
    )

    # La casilla de abajo a la izquierda tiene que ser a1, con la torre blanca.
    simbolo = simbolo_en(
        ventana, MARGEN + LADO_CASILLA / 2, MARGEN + 7 * LADO_CASILLA + LADO_CASILLA / 2
    )
    comprobar(simbolo == "♖", f"abajo a la izquierda se ve la torre blanca (se ve {simbolo!r})")
    # Y la de arriba a la izquierda, a8, con la torre negra.
    simbolo = simbolo_en(ventana, MARGEN + LADO_CASILLA / 2, MARGEN + LADO_CASILLA / 2)
    comprobar(simbolo == "♜", f"arriba a la izquierda se ve la torre negra (se ve {simbolo!r})")

    # Un clic donde se ve el peón de e2 tiene que seleccionar el peón de e2.
    e2 = (4, 6)  # columna 4 (la "e"), fila de pantalla 6 (segunda desde abajo)
    clic_en_casilla_de_pantalla(ventana, *e2)
    comprobar(
        ventana.origen == Posicion(4, 1),
        f"el clic donde se ve e2 selecciona e2 (seleccionó {ventana.origen})",
    )
    destinos = sorted(movimiento.destino.notacion for movimiento in ventana.destinos)
    comprobar(destinos == ["e3", "e4"], f"se ofrecen los destinos de e2 (ofrece {destinos})")

    # Y un clic en e4 hace la jugada de verdad.
    clic_en_casilla_de_pantalla(ventana, 4, 4)
    historial = [movimiento.notacion for movimiento in ventana.controlador.partida.historial]
    comprobar(historial == ["e2-e4"], f"el clic en e4 juega e2-e4 (jugadas: {historial})")
    comprobar(ventana.origen is None, "la selección se limpia después de jugar")

    # Con un solo color, al pasar el turno el tablero se atenúa.
    comprobar(atenuado(ventana) == 64, f"el tablero se atenúa al pasar el turno ({atenuado(ventana)})")


def parte_los_dos_colores(ventana: VentanaAjedrez) -> None:
    print("\n2) Los dos colores")
    # La ventana de esta parte se abrió con ``color=None``, que es el modo multijugador de
    # la ventana de arranque: no hay bando propio y por eso el controlador deja
    # jugar la partida entera. Con un bando elegido solo se mueve la jugada que le
    # toca a ese bando, que es justo lo que se pierde aquí.
    comprobar(ventana.color is None, "el color jugador queda en ninguno")
    comprobar(
        ventana.controlador.color_jugador is None, "el controlador también juega con los dos"
    )
    comprobar(
        ventana.controlador.partida.turno is Color.BLANCO,
        "sin bando no hay a quién dar la primera jugada: empiezan las blancas",
    )
    comprobar(atenuado(ventana) == 0, f"el tablero NO se atenúa nunca ({atenuado(ventana)})")

    # Con los dos colores se puede mover el bando que tenga el turno... Con las
    # blancas, el tablero está derecho: la fila 8 arriba y las columnas de
    # izquierda a derecha a..h. Con las negras **está girado**, así que las
    # casillas que hay que clicar son otras y por eso los comentarios dicen
    # "girada": es el giro automático, no un descuido en las coordenadas.
    clic_en_casilla_de_pantalla(ventana, 4, 6)  # e2
    comprobar(ventana.origen == Posicion(4, 1), f"se elige el peón de e2 ({ventana.origen})")
    clic_en_casilla_de_pantalla(ventana, 4, 4)  # e4
    jugadas = [m.notacion for m in ventana.controlador.partida.historial]
    comprobar(jugadas == ["e2-e4"], f"y se juega e2-e4 (jugadas: {jugadas})")
    comprobar(ventana.girada is True, "y con el turno de las negras el tablero se gira")
    # Girada, la "e" es la cuarta columna desde la derecha: e7 está en la fila 7 de
    # la pantalla y e5 en la quinta.
    clic_en_casilla_de_pantalla(ventana, 3, 6)  # e7, girada
    comprobar(
        ventana.origen == Posicion(4, 6), f"se elige el peón de e7 ({ventana.origen})"
    )
    clic_en_casilla_de_pantalla(ventana, 3, 4)  # e5, girada
    comprobar(
        [m.notacion for m in ventana.controlador.partida.historial] == ["e2-e4", "e7-e5"],
        "y se juega e7-e5",
    )
    comprobar(atenuado(ventana) == 0, "y el tablero sigue sin atenuarse")
    comprobar(ventana.girada is False, "y con el turno de las blancas vuelve a estar derecho")

    # ...y el contrario, sin cambiar nada. Ya está derecho otra vez, así que las
    # columnas vuelven a ser a..h y el peón blanco está en la segunda columna.
    clic_en_casilla_de_pantalla(ventana, 1, 6)  # b2
    comprobar(ventana.origen == Posicion(1, 1), "y ahora se elige un peón blanco (b2)")
    clic_en_casilla_de_pantalla(ventana, 1, 4)  # b4
    comprobar(
        [m.notacion for m in ventana.controlador.partida.historial]
        == ["e2-e4", "e7-e5", "b2-b4"],
        "y se juega b2-b4",
    )
    # Y a la vez se ve cuál fue la última jugada, que es lo único que el panel
    # enseña sin que se pulse nada.
    comprobar(
        ventana.etiqueta_ultima.cget("text") == "Blancas b2-b4",
        f"y el panel dice cuál fue la última jugada ({ventana.etiqueta_ultima.cget('text')!r})",
    )


def parte_bando_negras(ventana: VentanaAjedrez) -> None:
    print("\n3) Entrar con negras: el tablero sale derecho y no se puede mover")
    # La ventana de esta parte se abrió con ``color=Color.NEGRO``, que es lo que
    # devuelve la ventana de arranque al pulsar SOLO y luego Negras. No hace falta
    # empezar una partida nueva ni confirmar nada: la partida está recién abierta
    # porque la ventana es nueva.
    #
    # En **solo el tablero no se gira nunca**, ni con Negras: no hay un segundo
    # jugador al que dejarle sitio, y el botón de girar ya no existe. Así que aquí
    # sale derecho, con la fila 8 arriba.
    comprobar(ventana.girada is False, "en solo con negras el tablero no se gira")
    comprobar(
        rotulo_de_fila(ventana, 0) == "8", "derecho, arriba del todo está la fila 8"
    )
    comprobar(rotulo_de_fila(ventana, 7) == "1", "derecho, abajo del todo está la fila 1")
    comprobar(
        [rotulos_de_columna(ventana).get(columna) for columna in range(8)] == list("abcdefgh"),
        "derecho, las columnas de izquierda a derecha son a,b,c,d,e,f,g,h",
    )
    # Y no hay forma de girarlo a mano: el botón se quitó de la interfaz.
    comprobar("girar" not in ventana.botones, "y no hay ningún botón para girarlo a mano")

    # Lo que decide este bando NO es el turno: en ajedrez siempre mueven las
    # blancas primero, y eso es una regla, no una preferencia. Elegir negras
    # cambia a quién le toca el ratón, pero no quién mueve.
    comprobar(ventana.controlador.color_jugador is Color.NEGRO, "el bando del jugador es negro")
    comprobar(
        ventana.controlador.partida.turno is Color.BLANCO,
        "pero el turno es el de las blancas: siempre empiezan las blancas",
    )
    comprobar(
        ventana.controlador.color_que_juega() is None,
        "y con negras sin rival no puede mover nadie",
    )
    comprobar(
        atenuado(ventana) == 64,
        f"el tablero se atenúa entero, porque no es tu turno ({atenuado(ventana)})",
    )
    # El peón de e7 se ve abajo del todo (columna 4, fila 1) pero no se puede
    # pulsar: no es el turno del bando elegido.
    clic_en_casilla_de_pantalla(ventana, 4, 1)  # e7
    comprobar(
        ventana.origen is None,
        "con negras sin rival el peón de e7 no se puede pulsar (mueven las blancas)",
    )
    # Ni por el atajo de la partida: el controlador lo rechaza con el aviso.
    comprobar(
        ventana.controlador.aplicar_jugada("e7e5") is False,
        "y la jugada de las negras se rechaza con el aviso de turno",
    )
    comprobar(
        any("no es su turno" in linea.lower() for linea in texto_de_aviso(ventana)),
        f"con el aviso de 'No es su turno...' ({texto_de_aviso(ventana)[-1]!r})",
    )


def parte_bando_blancas(ventana: VentanaAjedrez) -> None:
    print("\n4) Entrar con blancas: se juega la primera jugada y el turno se pasa")
    # Ventana nueva con ``color=Color.BLANCO`` (SOLO y luego Blancas): el tablero
    # va derecho y el turno es jugable.
    comprobar(ventana.girada is False, "con blancas el tablero queda derecho")
    comprobar(
        ventana.controlador.color_que_juega() is Color.BLANCO, "y con blancas se puede mover"
    )
    comprobar(atenuado(ventana) == 0, f"el tablero se ilumina ({atenuado(ventana)})")
    clic_en_casilla_de_pantalla(ventana, 4, 6)  # e2
    comprobar(ventana.origen == Posicion(4, 1), f"se elige e2 ({ventana.origen})")
    clic_en_casilla_de_pantalla(ventana, 4, 4)  # e4
    jugadas = [m.notacion for m in ventana.controlador.partida.historial]
    comprobar(jugadas == ["e2-e4"], f"y se juega e2-e4 (jugadas: {jugadas})")
    comprobar(
        ventana.etiqueta_ultima.cget("text") == "Blancas e2-e4",
        f"el panel dice 'Blancas e2-e4' ({ventana.etiqueta_ultima.cget('text')!r})",
    )
    comprobar(
        ventana.controlador.color_que_juega() is None,
        "y después de esa jugada ya no puede mover más (turno del otro bando)",
    )
    comprobar(
        atenuado(ventana) == 64,
        f"el tablero se atenúa: es el turno de las negras ({atenuado(ventana)})",
    )


def parte_panel_fen(ventana: VentanaAjedrez) -> None:
    print("\n6) El detalle de FEN e historial")
    # La ventana de esta parte se abrió con ``color=Color.BLANCO``, así que hay
    # una partida normal y sin jugadas de salida.
    comprobar(not ventana._panel_fen_visible, "el panel de FEN nace oculto")
    comprobar(
        ventana.boton_fen.cget("text") == "Mostrar FEN",
        f"el botón pone 'Mostrar FEN' ({ventana.boton_fen.cget('text')!r})",
    )
    comprobar(ventana.panel_fen.grid_info() == {}, "y no está colocado en pantalla")

    # Al pulsarlo aparece, con su botón de copiar, y el botón cambia de texto.
    ventana.boton_fen.invoke()
    comprobar(ventana._panel_fen_visible, "al pulsarlo el panel se muestra")
    comprobar(
        ventana.boton_fen.cget("text") == "Ocultar FEN",
        f"y el botón pasa a 'Ocultar FEN' ({ventana.boton_fen.cget('text')!r})",
    )
    comprobar(ventana.campo_fen.get() == ventana.controlador.partida.a_fen(), "el FEN es el de ahora")

    # Se actualiza en cada jugada mientras esté abierto.
    clic_en_casilla_de_pantalla(ventana, 4, 6)  # e2
    clic_en_casilla_de_pantalla(ventana, 4, 4)  # e4
    comprobar(
        ventana.campo_fen.get() == ventana.controlador.partida.a_fen(),
        "el FEN se actualiza al jugar, con el panel abierto",
    )
    comprobar(
        "e2-e4" in ventana.historial.get("1.0", "end"),
        "y el historial también",
    )

    # Y al pulsarlo otra vez se esconde.
    ventana.boton_fen.invoke()
    comprobar(not ventana._panel_fen_visible, "al pulsarlo otra vez se oculta")
    comprobar(ventana.boton_fen.cget("text") == "Mostrar FEN", "y el botón vuelve a su texto")

    # Empieza oculta en cada partida nueva.
    ventana.boton_fen.invoke()
    ventana._nueva_partida()
    comprobar(
        not ventana._panel_fen_visible, "una partida nueva lo deja oculto otra vez"
    )


def parte_girar(ventana: VentanaAjedrez) -> None:
    print("\n5) El giro automático en multijugador")
    # No se puede girar a mano: el botón «Girar tablero» ya no existe y la
    # orientación la decide el controlador a partir del turno. Esta parte se
    # abre con ``color=None`` (multijugador), que es el único modo en el que el
    # tablero se gira, y se comprueba que el 180º sigue siendo coherente en las
    # dos direcciones, que es lo que era fácil de romper.
    comprobar(ventana.girada is False, "en multijugador con turno de blancas va derecho")
    comprobar(rotulo_de_fila(ventana, 0) == "8", "arriba del todo la fila 8")
    comprobar(
        [rotulos_de_columna(ventana).get(columna) for columna in range(8)] == list("abcdefgh"),
        "y las columnas de izquierda a derecha son a..h",
    )

    # Al jugar, el turno pasa a las negras y el tablero **se gira solo**. El
    # 180º tiene que ser coherente: arriba del todo la fila 1 y las columnas al
    # revés.
    ventana._nueva_partida()
    clic_en_casilla_de_pantalla(ventana, 4, 6)  # e2
    comprobar(ventana.origen == Posicion(4, 1), "el clic en e2 sigue seleccionando e2")
    clic_en_casilla_de_pantalla(ventana, 4, 4)  # e4
    comprobar(
        [m.notacion for m in ventana.controlador.partida.historial] == ["e2-e4"],
        "y el clic en e4 sigue jugando e2-e4",
    )
    comprobar(ventana.girada is True, "al pasar el turno a las negras el tablero se gira")
    comprobar(rotulo_de_fila(ventana, 0) == "1", "girado: arriba del todo la fila 1")
    comprobar(
        [rotulos_de_columna(ventana).get(columna) for columna in range(8)] == list("hgfedcba"),
        "girado: las columnas son h..a",
    )

    # Y con el tablero girado el clic va a la casilla correcta. Ahora juega las
    # negras, así que lo que se puede mover es su peón de e7, y girada la "e" es
    # la cuarta columna desde la derecha: e7 está en la fila 7 de la pantalla
    # (segunda desde abajo) y e5 en la quinta.
    clic_en_casilla_de_pantalla(ventana, 3, 6)  # e7, girada
    comprobar(ventana.origen == Posicion(4, 6), "girado, el clic donde se ve e7 selecciona e7")
    clic_en_casilla_de_pantalla(ventana, 3, 4)  # e5, girada
    comprobar(
        [m.notacion for m in ventana.controlador.partida.historial] == ["e2-e4", "e7-e5"],
        "y el clic donde se ve e5 juega e7-e5 (el peón de negras)",
    )
    comprobar(ventana.girada is False, "al devolver el turno a las blancas se vuelve a girar")
    comprobar(rotulo_de_fila(ventana, 0) == "8", "y arriba del todo vuelve a estar la fila 8")

    # Deshacer devuelve el turno a las negras, y el tablero tiene que volver a
    # girarse con él: es el mismo ``tablero_girado()`` derivado del turno, así que
    # no hace falta ningún código extra para este caso.
    ventana._deshacer()
    comprobar(ventana.girada is True, "deshecha la jugada, el tablero vuelve a girarse")
    comprobar(rotulo_de_fila(ventana, 0) == "1", "y arriba del todo vuelve a estar la fila 1")
    comprobar(
        ventana.controlador.partida.turno is Color.NEGRO,
        "y el turno es el de las negras, que es de quien debe verse el tablero",
    )
    ventana._deshacer()
    comprobar(ventana.girada is False, "deshecha otra vez, el tablero vuelve a estar derecho")

    # Y una partida nueva deja el turno en las blancas, así que el tablero vuelve a
    # estar derecho aunque la anterior se acabara girada.
    ventana.controlador.aplicar_jugada("e2e4")
    ventana._refrescar()
    comprobar(ventana.girada is True, "otra vez con el turno de negras, girado")
    ventana._nueva_partida()
    comprobar(ventana.girada is False, "partida nueva: el tablero vuelve a estar derecho")
    comprobar(rotulo_de_fila(ventana, 0) == "8", "y arriba del todo la fila 8")


def parte_barra_de_menus(ventana: VentanaAjedrez) -> None:
    print("\n7) La barra de menús de arriba")
    # Todas las acciones están en menús desplegables arriba, no en botones sueltos
    # en el panel. Se comprueba que están **todos** y que invocan de verdad.
    comprobar(
        sorted(ventana.botones) == sorted(ESPERADAS),
        f"la barra tiene las ocho acciones ({sorted(ventana.botones)})",
    )
    comprobar(
        [ventana._barra.entrycget(i, "label") for i in range(3)] == ["Partida", "Archivo", "Ver"],
        "y tres menús: Partida, Archivo y Ver",
    )

    # Cada entrada tiene que poder invocarse (que es lo que hace ``_refrescar``
    # para deshabilitarlas y lo que hacen las pruebas para pulsarlas).
    for clave in ESPERADAS:
        entrada = ventana.botones[clave]
        comprobar(bool(entrada.cget("text")), f"la entrada '{clave}' tiene etiqueta")
        comprobar(
            entrada.cget("state") == "normal",
            f"y '{clave}' está activa con la partida en curso",
        )

    # El botón de FEN vive en el menú "Ver" y cambia de texto al abrir y cerrar.
    comprobar(
        ventana.boton_fen.cget("text") == "Mostrar FEN",
        "el botón del FEN está en el menú de arriba",
    )
    ventana.boton_fen.invoke()
    comprobar(
        ventana.boton_fen.cget("text") == "Ocultar FEN",
        "y al pulsarlo cambia de etiqueta",
    )
    ventana.boton_fen.invoke()

    # Con la partida terminada, las acciones que ya no tienen sentido se
    # deshabilitan. Aquí es una entrada de menú, no un botón: el mecanismo es otro,
    # pero el efecto tiene que ser el mismo.
    ventana.controlador.aplicar_jugada("e2e4")
    ventana.controlador.aplicar_jugada("e7e5")
    ventana.controlador.aplicar_jugada("g1f3")
    ventana.controlador.empatar()
    ventana._refrescar()
    comprobar(
        ventana.controlador.partida.esta_terminada(),
        "con la partida en tablas, se deshabilitan las acciones que ya no aplican",
    )
    for clave in ("deshacer", "guardar", "cargar", "borrar", "tablas", "abandonar"):
        comprobar(
            ventana.botones[clave].cget("state") == "disabled",
            f"la entrada '{clave}' queda deshabilitada",
        )
    comprobar(
        ventana.botones["nueva"].cget("state") == "normal",
        "pero 'Partida nueva' sigue activa (se puede volver a empezar)",
    )


# Las ocho acciones de la barra, en el orden en que se declaran. El smoke las
# nombra una a una para que, si alguien quita o renombra una, se note aquí y no
# solo al usar el programa.
ESPERADAS = (
    "nueva",
    "deshacer",
    "tablas",
    "abandonar",
    "guardar",
    "cargar",
    "listar",
    "borrar",
)


def main() -> int:
    # Cada parte abre su propia ventana con el bando que necesita, igual que hace
    # ``main_ventana`` al recibir el bando de la ventana de arranque. Aquí no se
    # pulsa SOLO ni multijugador de verdad: el bando se pasa directamente al constructor,
    # que es el mismo camino que sigue el programa al arrancar, sin el paso
    # intermedio de responder a la ventana de arranque (que ya tienen su propia
    # batería en ``tests/test_ventana_arranque.py``).
    with ventana_abierta(Color.BLANCO) as ventana:
        parte_posicion_inicial(ventana)
    with ventana_abierta(None) as ventana:
        parte_los_dos_colores(ventana)
    with ventana_abierta(Color.NEGRO) as ventana:
        parte_bando_negras(ventana)
    with ventana_abierta(Color.BLANCO) as ventana:
        parte_bando_blancas(ventana)
    with ventana_abierta(None) as ventana:
        parte_girar(ventana)
    with ventana_abierta(Color.BLANCO) as ventana:
        parte_panel_fen(ventana)
    with ventana_abierta(Color.BLANCO) as ventana:
        parte_barra_de_menus(ventana)

    print()
    if fallos:
        print(f"{len(fallos)} comprobaciones fallaron:")
        for una in fallos:
            print(f"  - {una}")
        return 1
    print("Todo correcto")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

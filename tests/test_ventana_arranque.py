"""La ventana de arranque: SOLO / multijugador y, si se pulsa SOLO, el color.

Estas pruebas **no pulsan nada de verdad con el ratón**. Se localiza cada botón por
su texto y se programa su ``invoke()`` con ``root.after(...)``, que es lo que
permite probar ``elegir_modo`` sin colgarse: esa función se queda esperando en
``wait_window``, y un ``after`` se ejecuta dentro del bucle de eventos anidado, así
que el clic programado ocurre mientras la ventana está esperando la respuesta.

Los botones se buscan **por su texto**, no por un atributo, para que el test falle
si alguien renombra un botón sin darse cuenta.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import pytest

from models.enums import Color
from tests.test_ventana import _todos_los_widgets
from views import ventana_arranque as arranque

# Cada pulsación programada se separa este tiempo de la anterior. Poco, pero
# suficiente para que Tk haya pintado y los widgets existan.
PASO_MS = 40

# Margen para responder a las cuatro pulsaciones de la prueba más lenta. Es
# holgado a propósito: si el reloj saltara por poco, fallaría una prueba que sí
# funciona, que es peor que tardar un poco más.
RELOJ_MS = 4000

# El diálogo se construye con botones de ``ttk`` (los del tema del sistema), y
# eso no es lo mismo que un ``tk.Button``: en ``tkinter`` son **clases
# distintas** y ``ttk.Button`` **no** hereda de ``tk.Button``. Buscar solo por
# ``tk.Button`` hacía que no se encontrara ningún botón y que la prueba se
# quedara esperando para siempre. Se comparan las dos clases en los dos
# sentidos: si algún día alguien cambia el diálogo a botonesclassic, estas
# pruebas siguen funcionando.
TIPOS_DE_BOTON = (tk.Button, ttk.Button)


def _cerrar_si_sigue_abierta(root) -> None:
    """Cierra el diálogo si nobody lo ha cerrado ya: es el reloj de seguridad.

    Sin esto, un fallo dentro de un manejador de Tk **cuelga la prueba sin decir
    nada**: Tk se come la excepción, el diálogo no llega a cerrarse y
    ``wait_window`` se queda esperando para siempre. Con el reloj, la prueba
    termina, falla y enseña qué pasó.
    """
    for hijo in root.winfo_children():
        if isinstance(hijo, tk.Toplevel):
            hijo.destroy()


@pytest.fixture
def root():
    try:
        ventana = tk.Tk()
    except tk.TclError as error:  # pragma: no cover - depende del entorno
        pytest.skip(f"no hay pantalla disponible: {error}")
    ventana.withdraw()
    ventana.after(RELOJ_MS, lambda: _cerrar_si_sigue_abierta(ventana))
    yield ventana
    try:
        ventana.destroy()
    except tk.TclError:  # pragma: no cover
        pass


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _dialogo(root):
    """El ``Toplevel`` de arranque que está esperando respuesta."""
    for hijo in root.winfo_children():
        if isinstance(hijo, tk.Toplevel):
            return hijo
    raise AssertionError("no hay ninguna ventana de arranque abierta")


def _esta_en_pantalla(widget) -> bool:
    """¿Se ve este widget, o está construido pero escondido?

    No basta con preguntar por el widget: un botón dentro de un marco que nunca
    se hizo ``grid`` sigue teniendo ``winfo_manager() == "grid"`` (lo que se le
    dijo que lo hiciera, no que se vea), así que hay que **subir por los padres**
    y mirar que ninguno esté fuera de la rejilla.

    El recorrido para en la primera ventana (``Tk`` o ``Toplevel``), que es donde
    empieza el diálogo: la ventana se enseña siempre y en estas pruebas la
    principal está escondida con ``withdraw`` a propósito, así que seguir hacia
    arriba miraría la principal y daría ``False`` para todo.
    """
    while not isinstance(widget, (tk.Tk, tk.Toplevel)):
        if not widget.winfo_manager():
            return False
        widget = widget.master
    return True


def _boton(raiz, texto):
    for widget in _todos_los_widgets(raiz):
        if isinstance(widget, TIPOS_DE_BOTON) and widget.cget("text") == texto:
            if not _esta_en_pantalla(widget):
                raise AssertionError(
                    f"el botón {texto!r} existe pero está oculto: "
                    "no se puede pulsar lo que no se ve"
                )
            return widget
    raise AssertionError(f"no hay ningún botón con el texto {texto!r}")


def _textos_de_botones(widget):
    """Los textos de los botones que **están en pantalla**.

    El filtro es lo que hace que esto sea "lo que se ve" y no "lo que existe".
    La pregunta del color se construye entera al abrir el diálogo pero **nace
    sin hacer ``grid``**, así que existe desde el primer momento y no se ve hasta
    pulsar SOLO. Sin el filtro, estas pruebas mirarían los cuatro botones desde el
    principio y no comprobarían nada.
    """
    return {
        hijo.cget("text")
        for hijo in _todos_los_widgets(widget)
        if isinstance(hijo, TIPOS_DE_BOTON) and _esta_en_pantalla(hijo)
    }


def _responder(root, *textos):
    """Programa un clic por cada texto y devuelve lo que contesta ``elegir_modo``.

    Es el corazón de estas pruebas: sin esto, llamar a ``elegir_modo`` directamente
    se quedaría esperando para siempre, porque nadie pulsaría nada.
    """
    for indice, texto in enumerate(textos):
        root.after(
            PASO_MS * (indice + 1),
            lambda t=texto: _boton(_dialogo(root), t).invoke(),
        )
    return arranque.elegir_modo(root)


# ---------------------------------------------------------------------------
# Lo que se ve al arrancar
# ---------------------------------------------------------------------------


class TestLoQueSeVe:
    def test_lo_primero_que_aparece_son_solo_y_multijugador(self, root):
        # Se comprueba que están los dos **y que son los únicos**. Si apareciera un
        # tercero, el arranque ya no sería la pantalla que se pidió.
        vistos = []

        def espiar():
            vistos.append(_textos_de_botones(_dialogo(root)))

        root.after(PASO_MS, espiar)
        root.after(PASO_MS * 2, lambda: _boton(_dialogo(root), arranque.TEXTO_MULTIJUGADOR).invoke())
        arranque.elegir_modo(root)

        assert vistos, "no se pudo inspeccionar el diálogo"
        assert vistos[0] == {arranque.TEXTO_SOLO, arranque.TEXTO_MULTIJUGADOR}

    def test_la_pregunta_del_color_no_se_ve_hasta_pulsar_solo(self, root):
        # El color es consecuencia de "jugar solo", así que no está en la pantalla
        # de arranque: si se viera, habría que decidir el color de alguien que va a
        # jugar los dos bandos.
        al_abrir = []
        tras_solo = []

        root.after(
            PASO_MS, lambda: al_abrir.append(_textos_de_botones(_dialogo(root)))
        )
        root.after(
            PASO_MS * 2, lambda: _boton(_dialogo(root), arranque.TEXTO_SOLO).invoke()
        )
        root.after(
            PASO_MS * 3,
            lambda: tras_solo.append(_textos_de_botones(_dialogo(root))),
        )
        root.after(
            PASO_MS * 4, lambda: _boton(_dialogo(root), arranque.TEXTO_BLANCAS).invoke()
        )
        arranque.elegir_modo(root)

        assert arranque.TEXTO_BLANCAS not in al_abrir[0]
        assert arranque.TEXTO_NEGRAS not in al_abrir[0]
        # Y tras pulsar SOLO, la pregunta sí está: los dos colores aparecen.
        assert {arranque.TEXTO_BLANCAS, arranque.TEXTO_NEGRAS} <= tras_solo[0]

    def test_el_dialogo_se_enseña_de_verdad(self, root):
        # Esta es la comprobación que faltaba y que más dolía: que la ventana
        # aparezca **en pantalla**, no solo que exista. ``elegir_modo`` marcaba el
        # diálogo como ``transient`` de la ventana principal, que en el arranque
        # está escondida con ``withdraw``; en Windows eso deja la ventana en
        # ``withdrawn``, con ``ismapped == 0`` y sin error ni aviso. El programa se
        # quedaba esperando en ``wait_window`` muy tranquilo y no se veía nada.
        #
        # Todas las demás pruebas de este archivo pasaban igual: buscar un botón
        # con ``cget`` o invocarlo con ``invoke()`` funciona aunque el widget no
        # esté en pantalla, así que la única forma de pescarlo es preguntar si la
        # ventana está visible.
        estado = []

        def mirar():
            dialogo = _dialogo(root)
            estado.append((dialogo.winfo_ismapped(), dialogo.state()))

        root.after(PASO_MS, mirar)
        root.after(PASO_MS * 2, lambda: _boton(_dialogo(root), arranque.TEXTO_MULTIJUGADOR).invoke())
        arranque.elegir_modo(root)

        assert estado == [(1, "normal")], (
            f"el diálogo se abrió sin enseñar: ismapped/state = {estado}"
        )

    def test_el_dialogo_agarra_el_foco_para_que_no_se_usa_el_tablero_detras(self, root):
        # El tablero de detrás **no** se puede tocar mientras no se ha elegido. Sin
        # esto se podría jugar sin bando, y entonces no habría forma de saber con
        # qué color se está jugando. Por eso el diálogo es modal.
        cogido = []

        root.after(
            PASO_MS, lambda: cogido.append(_dialogo(root).grab_current() is _dialogo(root))
        )
        root.after(
            PASO_MS * 2, lambda: _boton(_dialogo(root), arranque.TEXTO_MULTIJUGADOR).invoke()
        )
        arranque.elegir_modo(root)

        assert cogido == [True], "el diálogo debería tener el foco cogido (modal)"


# ---------------------------------------------------------------------------
# Las respuestas: qué bando sale de cada botón
# ---------------------------------------------------------------------------


class TestLasRespuestas:
    def test_multijugador_devuelve_los_dos_bandos(self, root):
        # ``None`` es el modo multijugador: sin bando propio, y por eso se puede jugar la
        # partida entera, que es justo lo que se pierde al elegir un color.
        assert _responder(root, arranque.TEXTO_MULTIJUGADOR) is None

    def test_solo_blancas_devuelve_blanco(self, root):
        assert _responder(root, arranque.TEXTO_SOLO, arranque.TEXTO_BLANCAS) is Color.BLANCO

    def test_solo_negras_devuelve_negro(self, root):
        assert _responder(root, arranque.TEXTO_SOLO, arranque.TEXTO_NEGRAS) is Color.NEGRO

    def test_cerrar_con_la_x_no_es_lo_mismo_que_jugar_a_dos(self, root):
        # Cancelar **no** es elegir "los dos colores", que también vale ``None``: es
        # no querer jugar. Si se confundieran, cerrar con la X abriría el programa
        # en multijugador sin que nadie lo hubiera pedido, y no se podría salir limpio.
        def cerrar():
            _dialogo(root).destroy()  # lo que hace la X, sin elegir nada

        root.after(PASO_MS, cerrar)
        assert arranque.elegir_modo(root) is arranque.CANCELADO

    def test_cancelado_no_parece_ningun_color(self, root):
        # El centinela tiene que ser distinto de todo lo demás: si ``CANCELADO``
        # fuera ``None``, cerrar con la X y jugar a dos serían lo mismo.
        assert arranque.CANCELADO is not None
        assert arranque.CANCELADO not in (Color.BLANCO, Color.NEGRO, None)


# ---------------------------------------------------------------------------
# Que el bando elegido llegue de verdad a la ventana del tablero
# ---------------------------------------------------------------------------


class TestComoSeUsa:
    def _ventana(self, root, *textos):
        from views.ventana import VentanaAjedrez

        bando = _responder(root, *textos)
        return VentanaAjedrez(root, color=bando)

    def test_solo_negras_nace_con_negras_y_sin_girar(self, root):
        ventana = self._ventana(root, arranque.TEXTO_SOLO, arranque.TEXTO_NEGRAS)
        try:
            assert ventana.color is Color.NEGRO
            assert ventana.girada is False, "en solo el tablero nunca se gira, ni con negras"
            assert ventana.controlador.color_jugador is Color.NEGRO
        finally:
            ventana.root.destroy()

    def test_multijugador_nace_sin_bando_y_derecho(self, root):
        ventana = self._ventana(root, arranque.TEXTO_MULTIJUGADOR)
        try:
            assert ventana.color is None
            assert ventana.girada is False, "multijugador arranca con turno de blancas: derecho"
        finally:
            ventana.root.destroy()

    def test_solo_blancas_permite_una_jugada_y_luego_para(self, root):
        # El caso bueno, y el que sale al abrir el programa con Blancas.
        ventana = self._ventana(root, arranque.TEXTO_SOLO, arranque.TEXTO_BLANCAS)
        try:
            assert ventana.controlador.aplicar_jugada("e2e4") is True
            assert ventana.controlador.aplicar_jugada("e7e5") is False
        finally:
            ventana.root.destroy()

    def test_solo_negras_no_deja_mover_nada(self, root):
        # Aviso honesto, porque es la contrapartida de "siempre mueven las
        # blancas": si se elige jugar con negras **sin rival**, el turno es de las
        # blancas y no hay jugada posible. No es un fallo del código, es lo que
        # pasa con esa elección; por eso el arranque pregunta antes.
        ventana = self._ventana(root, arranque.TEXTO_SOLO, arranque.TEXTO_NEGRAS)
        try:
            assert ventana.controlador.color_que_juega() is None
            assert ventana.controlador.aplicar_jugada("e2e4") is False
        finally:
            ventana.root.destroy()

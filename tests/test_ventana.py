"""Pruebas de la ventana con pantalla: el bando, el giro y los paneles.

A diferencia de ``test_ventana_mapeo.py``, que es cálculo puro y corre en
cualquier sitio, aquí **se abre una ventana de verdad**. Por eso estas pruebas
necesitan un servidor gráfico:

* en Linux, sin pantalla:  ``xvfb-run -a python -m pytest tests/test_ventana.py``
* en Windows o macOS:     ``python -m pytest`` (hay escritorio)

Si ``tkinter`` no puede abrir una pantalla, las pruebas se saltan con un motivo
claro en vez de fallar: es preferible no comprobar nada a que la batería entera
se caiga en un equipo sin escritorio.

Lo que se comprueba aquí es lo que **no** se puede comprobar sin pantalla: que la
ventana llame al controlador, que el botón de "Mostrar FEN" abra y cierre su
panel, y que la última jugada se actualice al mover y al deshacer. Todo lo demás
de la ventana (dónde cae cada casilla) está en ``test_ventana_mapeo.py``, que no
necesita nada de esto.
"""

from __future__ import annotations

import pytest

tk = pytest.importorskip("tkinter", reason="esta plataforma no trae tkinter")
ttk = pytest.importorskip("tkinter.ttk", reason="esta plataforma no trae ttk")
messagebox = pytest.importorskip("tkinter.messagebox", reason="esta plataforma no trae messagebox")

from models.enums import Color  # noqa: E402
from views.interfaz import InterfazVista  # noqa: E402
from views.ventana import SalidaDeConsola, VentanaAjedrez  # noqa: E402


def _atributos_del_protocolo(protocolo: type) -> set[str]:
    """Los nombres que un ``Protocol`` declara, en cualquier versión de Python.

    ``Protocol.__protocol_attrs__`` es la forma oficial, pero **solo existe desde
    la 3.12**. En la 3.10 y la 3.11 el acceso da ``AttributeError``, que es
    exactamente lo que pasó en la CI al probar la 3.10 con este archivo.

    El recurso es el atributo oficial cuando existe y, si no, la lista de
    miembros del propio ``Protocol``. Sale lo mismo en los dos casos **para este
    contrato**, porque sus seis miembros son métodos definidos con ``def`` y no
    hay miembros de datos. Por eso el recurso va aquí y no en
    ``views/interfaz.py``: es una compatibilidad de la comprobación, no una
    diferencia en el contrato.
    """
    declarados = getattr(protocolo, "__protocol_attrs__", None)
    if declarados is not None:
        return set(declarados)
    return {
        nombre
        for nombre, valor in vars(protocolo).items()
        if not nombre.startswith("_") and (callable(valor) or isinstance(valor, property))
    }


def _todos_los_widgets(widget):
    """Todos los widgets del árbol, en profundidad.

    Se usa para comprobar que **no queda ningún** botón de radio en la ventana, en
    vez de mirar si el atributo del selector existe: así el test sigue valiendo si
    alguien colara un selector nuevo con otro nombre, que es justo lo que pasó
    cuando se quitó el selector de bando.
    """
    encontrados = [widget]
    for hijo in widget.winfo_children():
        encontrados.extend(_todos_los_widgets(hijo))
    return encontrados


class TestElContrato:
    """El ``Protocol`` tiene que ser cierto, y esto es lo que lo vigila.

    El contrato declaraba 17 métodos (los de la consola y sus tres menús)
    cuando la única vista que existía implementaba seis. Un ``Protocol`` que su
    propia implementación incumple no es documentación, es una mentira; y como
    ``runtime_checkable`` solo comprueba que existan los métodos,
    ``isinstance`` devolvía ``False`` sin que nada lo delatara.

    Estos dos tests son la red que lo evita: si alguien añade un método al
    contrato y no lo implementa la pantalla, o al revés, fallan aquí.
    """

    def test_la_pantalla_cumple_el_contrato_completo(self, ventana):
        # El que de verdad importa: se instancia y se pregunta.
        assert isinstance(SalidaDeConsola(ventana), InterfazVista)

    def test_la_pantalla_no_declara_metodos_de_menus(self, ventana):
        # El otro lado del mismo acuerdo: el contrato no pide menús, porque no
        # hay ninguna pantalla que los tenga. Si alguien los vuelve a meter sin una
        # pantalla que los cumpla, esto salta.
        declarados = _atributos_del_protocolo(InterfazVista)
        assert declarados == {
            "escribir",
            "titulo",
            "mostrar_mensaje",
            "mostrar_error",
            "pedir_confirmacion",
            "elegir_color",
        }
        assert not [m for m in declarados if m.startswith(("menu_", "pedir_jugada", "mostrar_tablero"))]

    def test_la_confirmacion_se_pregunta_de_verdad(self, ventana, monkeypatch):
        # ``isinstance`` mira que el método **exista**, no que funcione, y por eso
        # no vio que ``pedir_confirmacion`` llamaba a ``messagebox.askyesno`` sin
        # haber importado ``messagebox``: reventaba con ``NameError`` y, como Tk
        # se come la excepción de un manejador, "Abandonar" y "Declarar tablas" no
        # hacían nada. Aquí se llama al método, que es lo que faltaba.
        llamadas = []

        def askyesno(titulo, pregunta, **opciones):
            llamadas.append((titulo, pregunta, opciones))
            return True

        monkeypatch.setattr(messagebox, "askyesno", askyesno)
        salida = SalidaDeConsola(ventana)

        assert salida.pedir_confirmacion("¿Seguro que quiere abandonar la partida?") is True
        assert llamadas == [
            ("Confirmar", "¿Seguro que quiere abandonar la partida?", {"parent": ventana.root})
        ]

        # Y que el "no" se devuelve como "no": un diálogo que siempre contesta sí
        # sería tan inservible como uno que no aparece.
        monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: False)
        assert salida.pedir_confirmacion("¿Seguro?") is False



@pytest.fixture
def root():
    """Una ``Tk()`` real, o la prueba se salta si no hay pantalla.

    Se esconde con ``withdraw`` para no dejar ventanas abiertas mientras corren
    las pruebas, pero la ventana sí se construye entera: los widgets existen y se
    pueden preguntar por ellos (``winfo_ismapped``, ``cget("text")``...), que es
    justo lo que se quiere comprobar.
    """
    try:
        ventana = tk.Tk()
    except tk.TclError as error:  # pragma: no cover - depende del entorno
        pytest.skip(f"no hay pantalla disponible: {error}")
    ventana.withdraw()
    yield ventana
    try:
        ventana.destroy()
    except tk.TclError:  # pragma: no cover
        pass


@pytest.fixture
def ventana(root):
    return VentanaAjedrez(root)


@pytest.fixture
def ventana_de_bando(root):
    """Construye una ventana con un bando concreto.

    Existe porque **el bando ya no se puede cambiar desde la ventana**: se elige en
    la de arranque y llega en el constructor. Así que una prueba que necesita
    jugar con negras (o con los dos bandos) tiene que construir su propia ventana,
    igual que hace ``main_ventana`` al arrancar. Antes estas pruebas mutaban
    ``ventana.opciones_color`` a mitad del test, y eso ya no existe.
    """

    def construir(color):
        return VentanaAjedrez(root, color=color)

    return construir


@pytest.fixture
def ambos(ventana_de_bando):
    """La ventana en modo "los dos colores", que es el único que deja jugar la
    partida entera.

    Hace falta porque con un bando elegido el controlador no deja mover el color
    contrario, así que una jugada y su respuesta no se pueden hacer seguidas. Es
    el límite del modo "un solo color" sin rival, que está anotado en el README;
    aquí se elude arrancando en multijugador, que es lo que hace quien quiere practicar
    de verdad.
    """
    return ventana_de_bando(None)


# ---------------------------------------------------------------------------
# Bando y giro del tablero
# ---------------------------------------------------------------------------

class TestBandoYGiro:
    def test_por_defecto_se_juega_con_blancas_y_sin_girar(self, ventana):
        # Sin bando explícito se usa ``BANDO_POR_DEFECTO`` (Blancas), que es lo que
        # necesitan las pruebas que no carecen del bando. Lo que elige el usuario
        # llega por el constructor; esto es solo el respaldo.
        assert ventana.color is Color.BLANCO
        assert ventana.girada is False
        assert ventana.controlador.color_jugador is Color.BLANCO
        assert ventana.controlador.partida.turno is Color.BLANCO

    def test_negras_no_gira_el_tablero(self, ventana_de_bando):
        # En solo **no se gira nunca**, tampoco con Negras. No hay un segundo
        # jugador al que dejarle sitio, así que la orientación no se decide por el
        # bando: la decide el controlador, y ``tablero_girado()`` devuelve False
        # en cuanto hay bando elegido.
        ventana = ventana_de_bando(Color.NEGRO)
        assert ventana.color is Color.NEGRO
        assert ventana.girada is False

    def test_blancas_no_gira_el_tablero(self, ventana_de_bando):
        ventana = ventana_de_bando(Color.BLANCO)
        assert ventana.girada is False

    def test_en_solo_no_hay_forma_de_girar_a_mano(self, ventana_de_bando):
        # No solo no se gira: es que **no se puede**. El botón «Girar tablero» se
        # quitó de la interfaz, así que no queda ninguna forma de girarlo a mano en
        # ningún modo.
        ventana = ventana_de_bando(Color.NEGRO)
        assert "girar" not in ventana.botones
        assert not hasattr(ventana, "_girar")

    def test_en_multijugador_el_tablero_empieza_derecho(self, ambos):
        # Multijugador arranca con turno de blancas, y las blancas van abajo, así
        # que lo natural es derecho.
        assert ambos.color is None
        assert ambos.girada is False

    def test_en_multijugador_el_tablero_gira_al_cambiar_el_turno(self, ambos):
        # Al pasar el turno a las negras el tablero se gira solo, sin que nadie
        # pulse nada. Y al volver a las blancas, se devuelve.
        assert ambos.girada is False
        ambos.controlador.aplicar_jugada("e2e4")
        ambos._refrescar()
        assert ambos.controlador.partida.turno is Color.NEGRO
        assert ambos.girada is True

        ambos.controlador.aplicar_jugada("e7e5")
        ambos._refrescar()
        assert ambos.controlador.partida.turno is Color.BLANCO
        assert ambos.girada is False

    def test_al_deshacer_el_tablero_vuelve_a_girarse(self, ambos):
        # El caso que más fácil se rompe: deshacer devuelve el turno al color
        # anterior, y el tablero tiene que volver con él.
        ambos.controlador.aplicar_jugada("e2e4")
        ambos._refrescar()
        assert ambos.girada is True

        ambos._deshacer()
        assert ambos.girada is False

        ambos.controlador.aplicar_jugada("e2e4")
        ambos.controlador.aplicar_jugada("e7e5")
        ambos._refrescar()
        assert ambos.girada is False

        ambos._deshacer()
        assert ambos.girada is True

    def test_una_partida_nueva_vuelve_a_empezar_derecha(self, ambos):
        # Aunque se termine la partida con el tablero girado, "Partida nueva" deja
        # el turno en las blancas y con él la orientación derecha.
        ambos.controlador.aplicar_jugada("e2e4")
        ambos._refrescar()
        assert ambos.girada is True
        ambos._nueva_partida()
        assert ambos.girada is False

    def test_el_panel_no_tiene_selector_de_bando(self, ventana):
        # Lo que se pidió: los tres botones de radio de arriba a la izquierda
        # desaparecen, porque el bando se elige al arrancar. Se comprueba que no
        # queda **ningún** botón de radio en toda la ventana, no solo que falte el
        # atributo, para que nadie vuelva a colarlo con otro nombre.
        #
        # Se miran las dos clases: el selector era de ``ttk``, y en ``tkinter``
        # ``ttk.Radiobutton`` no hereda de ``tk.Radiobutton``. Buscar solo una
        # haría que la comprobación no mirara nada y siempre pasara.
        assert not [
            widget
            for widget in _todos_los_widgets(ventana.root)
            if isinstance(widget, (tk.Radiobutton, ttk.Radiobutton))
        ], "no debe quedar ningún botón de radio: el bando se elige al arrancar"

    def test_con_negras_no_se_puede_mover_nada(self, ventana_de_bando):
        # Elegir Negras sin rival: mueven las blancas y nadie las mueve, así que
        # no hay jugada posible. El tablero sale atenuado, y eso lo comprueba el
        # humo de la ventana; aquí se comprueba la regla.
        ventana = ventana_de_bando(Color.NEGRO)
        control = ventana.controlador
        assert control.color_jugador is Color.NEGRO
        assert control.partida.turno is Color.BLANCO
        assert control.color_que_juega() is None
        assert control.aplicar_jugada("e7e5") is False

    def test_con_blancas_se_juega_una_jugada_y_se_acaba_el_turno(self, ventana):
        # El caso bueno, y el que se ve al abrir el programa: con Blancas se juega
        # la primera jugada. Después el turno es del otro bando y la segunda no
        # entra. Es el límite del modo de un jugador.
        ventana.controlador.aplicar_jugada("e2e4")
        ventana._refrescar()
        assert ventana.controlador.partida.turno is Color.NEGRO
        assert ventana.controlador.color_que_juega() is None
        assert ventana.controlador.aplicar_jugada("e7e5") is False

    def test_partida_nueva_vuelve_a_dejarse_mover(self, ventana):
        # Tras una jugada (y solo esa), "Partida nueva" devuelve el turno.
        ventana.controlador.aplicar_jugada("e2e4")
        ventana._nueva_partida()
        control = ventana.controlador
        assert control.partida.historial == []
        assert control.partida.turno is Color.BLANCO
        assert control.aplicar_jugada("e2e4") is True

    def test_el_bando_se_fija_al_arrancar_y_no_cambia_durante_la_partida(self, ambos):
        # Lo que se resolvió al quitar el selector del panel: **el bando ya no se
        # puede cambiar a mitad de partida**, porque se elige en la ventana de
        # arranque. Antes se comprobaba que cambiarlo no tocara la partida; ahora
        # lo que se comprueba es que no hay forma de hacerlo desde la ventana.
        #
        # Este test deja constancia de por qué: cambiar de bando con la partida en
        # marcha obligaría a decidir qué hacer con la posición, y no compensa.
        # Quien quiera otro bando, "Partida nueva".
        ambos.controlador.aplicar_jugada("e2e4")
        ambos.controlador.aplicar_jugada("e7e5")
        assert len(ambos.controlador.partida.historial) == 2

        # Ni atributo del selector, ni manejador que lo cambie.
        assert not hasattr(ambos, "opciones_color")
        assert not hasattr(ambos, "_al_cambiar_color")

        # Y las dos jugadas siguen ahí: nada se reinició al construir la ventana.
        assert len(ambos.controlador.partida.historial) == 2


# ---------------------------------------------------------------------------
# El detalle de FEN e historial: oculto de salida
# ---------------------------------------------------------------------------

class TestPanelDeFen:
    """El boton "Mostrar FEN" y lo que hay detras.

    Lo que se comprueba aqui es la razon de existir del boton: sin pulsar nada no
    se ve el FEN ni el historial, y lo unico que se ve sobre la partida es la
    ultima jugada. Antes esas dos cosas estaban siempre a la vista, que es mucha
    informacion para alguien que solo quiere mover una pieza.
    """

    def test_el_panel_nace_oculto(self, ventana):
        assert ventana._panel_fen_visible is False
        assert ventana.boton_fen.cget("text") == "Mostrar FEN"
        # grid_info() dice si un widget esta colocado en la rejilla: vacio
        # significa que no lo esta, que es como se comprueba "oculto" en tkinter.
        assert ventana.panel_fen.grid_info() == {}

    def test_el_boton_muestra_el_panel(self, ventana):
        ventana.boton_fen.invoke()
        assert ventana._panel_fen_visible is True
        assert ventana.boton_fen.cget("text") == "Ocultar FEN"
        assert ventana.panel_fen.grid_info() != {}

    def test_el_boton_lo_vuelve_a_ocultar(self, ventana):
        ventana.boton_fen.invoke()
        ventana.boton_fen.invoke()
        assert ventana._panel_fen_visible is False
        assert ventana.boton_fen.cget("text") == "Mostrar FEN"
        assert ventana.panel_fen.grid_info() == {}

    def test_al_abrirlo_muestra_el_fen_de_esa_partida(self, ventana):
        ventana.controlador.aplicar_jugada("e2e4")
        ventana.boton_fen.invoke()
        assert ventana.campo_fen.get() == ventana.controlador.partida.a_fen()

    def test_se_actualiza_en_cada_jugada_mientras_esta_abierto(self, ventana):
        ventana.boton_fen.invoke()
        antes = ventana.campo_fen.get()
        ventana.controlador.aplicar_jugada("e2e4")
        ventana._refrescar()
        assert ventana.campo_fen.get() != antes
        assert ventana.campo_fen.get() == ventana.controlador.partida.a_fen()

    def test_empieza_oculto_tras_partida_nueva(self, ventana):
        ventana.boton_fen.invoke()
        assert ventana._panel_fen_visible is True
        ventana._nueva_partida()
        assert ventana._panel_fen_visible is False
        assert ventana.boton_fen.cget("text") == "Mostrar FEN"


class TestUltimaJugada:
    def test_al_empezar_dice_que_no_hay_jugadas(self, ventana):
        assert ventana.etiqueta_ultima.cget("text") == "Todavía no hay jugadas"

    def test_despues_de_mover_dice_el_color_y_la_casilla(self, ventana):
        ventana.controlador.aplicar_jugada("e2e4")
        ventana._refrescar()
        assert ventana.etiqueta_ultima.cget("text") == "Blancas e2-e4"

    def test_se_actualiza_en_cada_jugada(self, ambos):
        ambos.controlador.aplicar_jugada("e2e4")
        ambos._refrescar()
        ambos.controlador.aplicar_jugada("e7e5")
        ambos._refrescar()
        assert ambos.etiqueta_ultima.cget("text") == "Negras e7-e5"

    def test_tras_deshacer_vuelve_a_la_anterior(self, ambos):
        ambos.controlador.aplicar_jugada("e2e4")
        ambos.controlador.aplicar_jugada("e7e5")
        ambos._refrescar()
        ambos._deshacer()
        assert ambos.etiqueta_ultima.cget("text") == "Blancas e2-e4"

    def test_tras_deshacer_todas_vuelve_a_no_haber_jugadas(self, ventana):
        ventana.controlador.aplicar_jugada("e2e4")
        ventana._refrescar()
        ventana._deshacer()
        assert ventana.etiqueta_ultima.cget("text") == "Todavía no hay jugadas"
        assert ventana.controlador.partida.historial == []

    def test_con_los_dos_colores_dice_el_color_de_quien_movio(self, ambos):
        # La etiqueta dice quién movió, que se deduce del turno. En "los dos
        # colores" se juega entera, así que se ven los dos bandos.
        ambos.controlador.aplicar_jugada("e2e4")
        ambos._refrescar()
        assert ambos.etiqueta_ultima.cget("text") == "Blancas e2-e4"
        ambos.controlador.aplicar_jugada("e7e5")
        ambos._refrescar()
        assert ambos.etiqueta_ultima.cget("text") == "Negras e7-e5"

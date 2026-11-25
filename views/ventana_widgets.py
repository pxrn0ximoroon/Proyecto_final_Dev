"""Construcción de la ventana: qué widgets hay y cómo se colocan.

Este módulo tiene la mitad "estructural" de la ventana jugable: crea el árbol de
widgets (la barra de menús, el lienzo, el panel lateral, el bloque de FEN) y sabe
mostrarlos y ocultarlos. También vive aquí la configuración que decide cómo se ve
el tablero —el lado de la casilla, los colores, el margen— y **el bando por
defecto**.

Las acciones (partida nueva, deshacer, guardar...) **no son botones del panel**:
son entradas de menús desplegables en la barra de arriba. Ver ``EntradaMenu``,
que es lo que permite que se usen igual que un botón.

Está separado del dibujo y de los eventos por una razón práctica: son tres
cambios que se hacen por motivos distintos y a manos distintas. Retocar el color
de una casilla, añadir un botón o cambiar quién puede mover no se tocan entre sí.

El resto de la ventana está en:

* ``views/ventana_dibujo.py`` — pintar el tablero y refrescar los paneles.
* ``views/ventana_eventos.py`` — qué pasa al hacer clic o al pulsar un botón.
* ``views/ventana.py`` — la clase ``VentanaAjedrez``, que es la que las junta.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from controllers.partida_controller import PartidaController
from models.enums import Color, TipoPieza
from models.partida import Partida
from storage.base_storage import BaseStorage

# Lado de cada casilla, en píxeles. Son deliberadamente grandes porque aquí las
# casillas se pulsan con el ratón y tienen que ser cómodas de acertar.
LADO_CASILLA = 56
MARGEN = 24

# Fila del panel lateral donde se coloca el bloque de FEN e historial cuando se
# muestra. Es una constante y no un número suelto porque la usan dos: al
# construirlo y al mostrarlo.
#
# Antes los botones vivían en el panel y por eso estaba debajo del bloque de FEN,
# que se despliega y se recoge. Ahora los botones están en la barra de menús de
# arriba, así que el panel no tiene nada desplegable más abajo y el bloque puede
# subir a su sitio natural.
FILA_PANEL_FEN = 4

CLARA = "#ecd9bd"
OSCURA = "#a9784f"
FONDO = "#313131"
TEXTO = "#f2f2f2"
SELECCION = "#f7ec74"
ULTIMA = "#b7d47a"
JAQUE = "#e05c5c"
DESTINO_ACTIVO = "#f0d264"
DESTINO_INACTIVO = "#8a8a8a"

# --------------------------------------------------------------------------
# EL BANDO POR DEFECTO
# --------------------------------------------------------------------------
# Ojo con lo que esta línea significa hoy: **ya no decide con qué color se juega al
# abrir el programa**, porque eso se pregunta en la ventana de arranque
# (``main_ventana.elegir_modo``) y la elección llega en el constructor de
# ``VentanaAjedrez``.
#
# Es lo que se usa cuando alguien construye una ventana **sin decir bando**, que es
# sobre todo el código de prueba. Por eso está aquí y no en un literal suelto en el
# constructor: las pruebas heredan un bando sensato y nadie se equivoca al escribir
# una.
#
# Poner ``Color.BLANCO`` (y no ``None``) es deliberado, y la diferencia se nota a
# la primera jugada. Como en ajedrez **siempre mueven las blancas primero**:
#
#   BANDO_POR_DEFECTO = Color.BLANCO  -> se puede jugar e2e4 y ahí se acaba.
#   BANDO_POR_DEFECTO = None          -> se juega la partida entera con los dos
#                                      bandos, porque no hay bando que esperar.
#
# Es decir: con un bando elegido solo se mueve la jugada que le toca a ese bando,
# que es exactamente lo que pide el reglamento. Para practicar una partida
# completa hay que arrancar en modo multijugador.
BANDO_POR_DEFECTO: Color | None = Color.BLANCO

# Letra de promoción de cada pieza. Es el inverso de
# ``models.pieza.LETRAS_PROMOCION`` (que va de texto a tipo): aquí hace falta al
# revés, porque quien elige promoción tiene un ``TipoPieza`` y necesita escribir
# la jugada que el controlador va a leer.
LETRA_DE_PROMOCION = {
    TipoPieza.DAMA: "q",
    TipoPieza.TORRE: "r",
    TipoPieza.ALFIL: "b",
    TipoPieza.CABALLO: "n",
}


class EntradaMenu:
    """Una entrada de un menú que se maneja **igual que un botón**.

    Por qué existe: las acciones estaban en botones del panel lateral y ahora
    están en menús desplegables de la barra superior. Los menús de tkinter no son
    widgets -- son filas dentro de un ``Menu``, a las que se llega por número
    (``entryconfigure``, ``invoke``) y no por atributo. Sin esta clase, todos los
    sitios que usan los botones (``_refrescar`` para deshabilitarlos, y las
    pruebas) tendrían que saber si cada acción está en un menú o en un botón.

    Con el adaptador, las dos cosas se hablan con el mismo vocabulario
    (``invoke``, ``cget("text")``, ``configure(text=..., state=...)``) y mover una
    acción de sitio no obliga a tocar a quien la usa.

    Guarda el **número de fila** dentro del menú, no el ``Menu`` solo, porque es
    el índice lo que permite invocarla. El número se fija al crearla y no cambia
    después, así que no hay que buscar la fila por su texto cada vez.
    """

    def __init__(self, menu: tk.Menu, indice: int, etiqueta: str) -> None:
        self._menu = menu
        self._indice = indice
        self._etiqueta = etiqueta

    def invoke(self):
        """Ejecuta la acción, como ``ttk.Button.invoke()``."""
        return self._menu.invoke(self._indice)

    def cget(self, clave: str):
        """Devuelve una propiedad de la entrada; ``text`` es la etiqueta."""
        if clave == "text":
            return self._etiqueta
        return self._menu.entrycget(self._indice, clave)

    def configure(self, **opciones) -> None:
        """Cambia etiqueta o estado, como ``ttk.Button.configure()``."""
        if "text" in opciones:
            self._etiqueta = opciones.pop("text")
            self._menu.entryconfigure(self._indice, label=self._etiqueta)
        if opciones:
            self._menu.entryconfigure(self._indice, **opciones)


class WidgetsVentana:
    """Mezcla de widgets: ver el docstring del módulo."""

    def _construir(self) -> None:
        self.root.title("Ajedrez")
        self.root.configure(background=FONDO)

        # -- barra de menús --
        # Va **antes** de todo lo demás y se fija a la ventana con
        # ``config(menu=...)``. Así tkinter la coloca encima del contenido, con
        # la barra del sistema incluida, en vez de tener que reservedespacio a
        # mano con un ``grid``: menos una fila que mantener.
        #
        # ``tearoff=0`` quita el tirador punteado de los menus antiguos de
        # Windows, que no sirve para nada.
        self._barra = tk.Menu(self.root, tearoff=0)
        self.root.config(menu=self._barra)

        contenedor = ttk.Frame(self.root, padding=10)
        contenedor.grid(row=0, column=0, sticky="nsew")

        # -- tablero --
        self.lienzo = tk.Canvas(
            contenedor,
            width=LADO_CASILLA * 8 + MARGEN * 2,
            height=LADO_CASILLA * 8 + MARGEN * 2,
            background=FONDO,
            highlightthickness=0,
        )
        self.lienzo.grid(row=0, column=0, sticky="nsew")
        self.lienzo.bind("<Button-1>", self._al_hacer_clic)
        self.lienzo.bind("<Motion>", self._al_mover_el_raton)

        # -- panel lateral --
        panel = ttk.Frame(contenedor, padding=(14, 0, 0, 0))
        panel.grid(row=0, column=1, sticky="ns")

        # Aquí ya NO hay selector de bando. Se elige en la ventana de arranque
        # (ver ``main_ventana.elegir_modo``) y se pasa a ``VentanaAjedrez``, así
        # que durante la partida no se puede cambiar a medio juego: el bando
        # queda fijado desde el principio. Eso además simplifica el panel entero,
        # que se queda con lo que importa mientras se juega.
        self.etiqueta_estado = ttk.Label(panel, text="", font=("Segoe UI", 12, "bold"))
        self.etiqueta_estado.grid(row=0, column=0, sticky="w")

        self.etiqueta_turno = ttk.Label(panel, text="", font=("Segoe UI", 10))
        self.etiqueta_turno.grid(row=1, column=0, sticky="w", pady=(2, 12))

        # -- última jugada --
        # Lo único sobre la partida que se ve sin pedir nada. Antes esto no
        # estaba: el panel enseñaba el historial entero y el FEN de golpe, que es
        # mucha información para lo que se quiere de verdad al mover una pieza
        # ("qué acabo de hacer"). El historial completo y el FEN siguen estando,
        # pero detrás de **Ver → Mostrar FEN**, en la barra de arriba.
        ttk.Label(panel, text="Última jugada:", font=("Segoe UI", 9, "bold")).grid(
            row=2, column=0, sticky="w"
        )
        self.etiqueta_ultima = ttk.Label(panel, text="Todavía no hay jugadas", font=("Segoe UI", 9))
        self.etiqueta_ultima.grid(row=3, column=0, sticky="w", pady=(2, 10))

        # -- el detalle: FEN e historial, oculto de entrada --
        # El botón que lo abre y lo cierra ya **no** está aquí: vive en la barra
        # de menús de arriba, en "Ver", junto a "Copiar FEN". El panel se queda
        # solo con lo que se ve mientras se juega.
        #
        # Se construye entero pero **nace sin hacer grid**: por eso no se ve
        # nada hasta que se pulsa el botón. ``_panel_fen_visible`` es la que
        # manda, y se actualiza en los dos métodos de mostrar y ocultar, para no
        # tener que preguntarle a tkinter si algo está en pantalla.
        self._panel_fen_visible = False
        self.panel_fen = ttk.Frame(panel)
        ttk.Label(self.panel_fen, text="FEN", font=("Segoe UI", 9, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        self.campo_fen = ttk.Entry(self.panel_fen, font=("Consolas", 9))
        self.campo_fen.grid(row=1, column=0, sticky="ew", pady=(2, 4))
        # El botón "Copiar FEN" también está en el menú "Ver" de arriba, así que
        # aquí **no** se repite: dos botones para lo mismo invitan a pulsar el
        # que no toca.
        ttk.Label(self.panel_fen, text="Jugadas", font=("Segoe UI", 9, "bold")).grid(
            row=2, column=0, sticky="w", pady=(12, 0)
        )
        self.historial = tk.Text(
            self.panel_fen, width=32, height=12, wrap="word", font=("Consolas", 10)
        )
        barra = ttk.Scrollbar(self.panel_fen, orient="vertical", command=self.historial.yview)
        self.historial.configure(yscrollcommand=barra.set, state="disabled")
        self.historial.grid(row=4, column=0, sticky="nsew", pady=(2, 0))
        barra.grid(row=4, column=1, sticky="ns")

        # -- barra de menús --
        # Todas las acciones están arriba, en menús desplegables, en vez de
        # repartidas en el panel lateral.
        #
        # ``self.botones`` sigue siendo un diccionario clave -> acción, igual que
        # cuando eran botones: no cambia quién guarda las acciones, cambia lo que
        # hay debajo. Ver la nota de ``EntradaMenu``.
        self.botones: dict[str, EntradaMenu] = {}
        menus = (
            (
                "Partida",
                (
                    ("nueva", "Partida nueva", self._nueva_partida),
                    ("deshacer", "Deshacer", self._deshacer),
                    ("tablas", "Declarar tablas", self._tablas),
                    ("abandonar", "Abandonar", self._abandonar),
                ),
            ),
            (
                "Archivo",
                (
                    ("guardar", "Guardar", self._guardar),
                    ("cargar", "Cargar", self._cargar),
                    ("listar", "Ver guardadas", self._listar),
                    ("borrar", "Borrar", self._borrar),
                ),
            ),
        )
        for titulo, acciones in menus:
            menu = tk.Menu(self.root, tearoff=0)
            # Se lleva la cuenta a mano en vez de usar ``menu.index("end") + 1``:
            # en un menú recién creado ``index("end")`` devuelve ``None``, y
            # además los separadores también ocupan fila, así que hay que sumarlos
            # igual. El contador evita las dos cosas.
            fila = 0
            for clave, texto, accion in acciones:
                menu.add_command(label=texto, command=accion)
                self.botones[clave] = EntradaMenu(menu, fila, texto)
                fila += 1
            self._barra.add_cascade(label=titulo, menu=menu)

        # "Ver" es un menú aparte y va el último porque su contenido cambia de
        # sentido al abrirse el panel: el botón pasa de "Mostrar FEN" a "Ocultar
        # FEN". Guardarlo aquí (y no rehacerlo cada vez) es lo que hace que
        # ``boton_fen`` siga siendo una sola entrada que cambia de etiqueta.
        menu_ver = tk.Menu(self.root, tearoff=0)
        menu_ver.add_command(label="Mostrar FEN", command=self._alternar_panel_fen)
        self.boton_fen = EntradaMenu(menu_ver, 0, "Mostrar FEN")
        menu_ver.add_separator()
        menu_ver.add_command(label="Copiar FEN", command=self._copiar_fen)
        self._barra.add_cascade(label="Ver", menu=menu_ver)

        # -- avisos --
        # Van justo debajo del bloque de FEN, que es justo donde estaba cuando
        # los botones ocupaban el hueco intermedio.
        ttk.Label(panel, text="Avisos", font=("Segoe UI", 9, "bold")).grid(
            row=FILA_PANEL_FEN + 1, column=0, sticky="w", pady=(12, 0)
        )
        self.avisos = tk.Text(panel, width=32, height=6, wrap="word", font=("Segoe UI", 9))
        self.avisos.grid(row=FILA_PANEL_FEN + 2, column=0, sticky="ew")
        self.avisos.tag_configure("error", foreground="#ff8080")

        panel.columnconfigure(0, weight=1)
        self.root.minsize(720, 580)

    def _mostrar_panel_fen(self) -> None:
        """Enseña el panel de FEN e historial y pone el botón en "Ocultar FEN"."""
        self.panel_fen.grid(
            row=FILA_PANEL_FEN, column=0, sticky="nsew", pady=(0, 12)
        )
        self.boton_fen.configure(text="Ocultar FEN")
        self._panel_fen_visible = True
        # Se rellena al abrirlo, no solo al mover: así nunca se puede ver un
        # FEN o un historial de la jugada anterior.
        self._refrescar_panel_fen(self.controlador.partida)

    def _ocultar_panel_fen(self) -> None:
        """Esconde el panel y vuelve a poner el botón en "Mostrar FEN"."""
        self.panel_fen.grid_remove()
        self.boton_fen.configure(text="Mostrar FEN")
        self._panel_fen_visible = False

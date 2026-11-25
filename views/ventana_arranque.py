"""La ventana de arranque: con qué color se entra al programa.

Al abrir el programa **no aparece el tablero**. Primero sale esta ventana, con dos
botones:

* **SOLO** — una persona contra la máquina (de momento la máquina no juega; la
  partida se queda en la jugada del bando elegido).
* **Multiplayer** — dos personas en el mismo teclado, y se juega la partida entera
  con los dos bandos.

Si se pulsa **SOLO**, la misma ventana pregunta con qué color se juega, porque
elegir un bando tiene una consecuencia que no es obvia: en ajedrez **siempre
mueven las blancas primero**, así que

* con **blancas** se puede jugar la primera jugada y ahí se acaba;
* con **negras** no hay nada que jugar todavía, porque le toca a las blancas.

Esta pregunta se hace **una vez, al arrancar**, y por eso el panel del tablero ya
no tiene el selector de bando: se fijó al entrar. Cambiarlo en mitad de la partida
obligaría a decidir qué hacer con la posición del tablero, y no compensa.

Está en un módulo aparte y no dentro de ``views/ventana.py`` por un motivo práctico:
esta ventana se destruye en cuanto se elige, mientras que la del tablero se
reconstruye cada vez que se pulsa "Partida nueva". Son dos pantallas con vidas
distintas, y esconder una dentro de la otra acabaría siendo confuso.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from models.enums import Color

# Lo que devuelve ``elegir_modo`` cuando el usuario cierra la ventana con la X sin
# elegir nada. Es un valor aparte de los dos bandos porque "no quiero jugar" no es
# ningún color.
CANCELADO = object()

# Textos de los botones. Se usan también en las pruebas, que buscan los botones por
# su texto en vez de guardar referencias, para no tener que mantener un registro.
TEXTO_SOLO = "SOLO"
TEXTO_MULTIJUGADOR = "Multiplayer"
TEXTO_BLANCAS = "Blancas"
TEXTO_NEGRAS = "Negras"

TITULO = "¿Cómo quieres jugar?"


def elegir_modo(root: tk.Misc) -> Color | None | object:
    """Pregunta cómo se va a jugar y devuelve el bando con el que se entra.

    Devuelve:

    * ``Color.BLANCO`` — SOLO con blancas.
    * ``Color.NEGRO`` — SOLO con negras.
    * ``None`` — multijugador, los dos bandos.
    * ``CANCELADO`` — se cerró la ventana sin elegir (la X). El que llama decide
      qué hacer; ``main_ventana`` cierra el programa.

    La ventana es modal y se queda esperando: la respuesta no se puede leer hasta
    que el usuario pulse un botón, así que el bando se guarda en un atributo y se
    devuelve al final, no en el propio manejador. Los manejadores solo escriben;
    quien decide es este método.

    Por qué modal y no solo "por encima": si se pudiera seguir usando la ventana
    principal mientras esta está abierta, el tablero aparecería sin bando elegido
    y no habría forma de saber cuál se usó. Modal obliga a responder primero.
    """
    eleccion: dict[str, object] = {"bando": CANCELADO}

    dialogo = tk.Toplevel(root)
    # El diálogo se guarda en el mismo diccionario que la respuesta para que los
    # manejadores puedan cerrarlo:``wait_window`` se desbloquea cuando la ventana
    # **desaparece**, así que alguien tiene que hacer el ``destroy()`` y los
    # manejadores de botón son el sitio natural.
    eleccion["dialogo"] = dialogo
    dialogo.title(TITULO)
    dialogo.resizable(False, False)

    # ``transient`` **no** se puede usar aquí, y es tentador. ``main_ventana``
    # esconde la ventana principal con ``withdraw`` antes de preguntar, y en
    # Windows una ventana marcada como transitoria de otra que está escondida no
    # se enseña nunca: se queda en ``withdrawn`` con ``winfo_ismapped() == 0`` y
    # un tamaño de 1x1, sin error ni aviso. Es peor que no hacer nada, porque
    # ``wait_window`` se queda esperando muy tranquilo y el programa parece
    # arrancado, solo que no aparece nada. Se comprobó: con la principal
    # escondida, ``transient`` + ``deiconify`` + ``update`` sigue sin enseñar la
    # ventana, y sin ``transient`` se enseña sola. Los diálogos de
    # ``ventana_eventos.py`` sí pueden usar ``transient``, porque ahí la ventana
    # principal ya está a la vista.
    #
    # Lo que sí hace falta es esto: al no haber ninguna ventana del proyecto a la
    # que quedar por detrás, la única forma de que el diálogo salga encima es
    # pedirlo. Se quita sola al destruirse la ventana.
    dialogo.attributes("-topmost", True)

    # ``grab_set`` es lo que hace que sea modal: mientras esté cogido, los clics
    # van a esta ventana y no a la de detrás. Sin esto, el tablero de detrás
    # seguiría vivo y se podría jugar sin haber elegido bando.
    dialogo.grab_set()
    dialogo.protocol("WM_DELETE_WINDOW", lambda: _cancelar(eleccion))

    marco = ttk.Frame(dialogo, padding=20)
    marco.grid(row=0, column=0, sticky="nsew")

    ttk.Label(marco, text=TITULO, font=("Segoe UI", 13, "bold")).grid(
        row=0, column=0, columnspan=2, pady=(0, 14)
    )

    # -- SOLO / multijugador --
    # ``solo`` y ``multijugador`` son los nombres de los dos caminos. Al pulsar
    # SOLO no se elige bando todavía: se enseña la segunda pregunta, porque es la
    # que se hace "si se juega solo".
    ttk.Button(
        marco, text=TEXTO_SOLO, width=14, command=lambda: _preguntar_color(dialogo, marco, eleccion)
    ).grid(row=1, column=0, padx=(0, 8), pady=2)
    ttk.Button(
        marco, text=TEXTO_MULTIJUGADOR, width=14, command=lambda: _elegir(eleccion, None)
    ).grid(row=1, column=1, padx=(8, 0), pady=2)

    # -- la pregunta del color, oculta de entrada --
    # Nace construida pero **sin hacer grid**, igual que el panel de FEN del
    # tablero: solo se ve si se pulsa SOLO. Así el multijugador no tarda un instante
    # de más en abrirse.
    marco_color = ttk.Frame(marco)
    ttk.Label(
        marco_color, text="¿Con qué color juegas?", font=("Segoe UI", 10, "bold")
    ).grid(row=0, column=0, columnspan=2, pady=(0, 10))
    ttk.Button(
        marco_color, text=TEXTO_BLANCAS, width=14, command=lambda: _elegir(eleccion, Color.BLANCO)
    ).grid(row=1, column=0, padx=(0, 8))
    ttk.Button(
        marco_color, text=TEXTO_NEGRAS, width=14, command=lambda: _elegir(eleccion, Color.NEGRO)
    ).grid(row=1, column=1, padx=(8, 0))

    # Sin esto el diálogo se queda con un tamaño de 1x1 y se ve aplastado. Se fija
    # **después** de construir los widgets, nunca antes, porque si no mide lo que
    # hay y se queda con el tamaño que le dé la gana.
    root.wait_window(dialogo)
    return eleccion["bando"]


def _preguntar_color(dialogo: tk.Toplevel, marco: ttk.Frame, eleccion: dict[str, object]) -> None:
    """Cambia la ventana de "¿cómo quieres jugar?" a "¿con qué color?".

    Se cambia a ``grid`` la segunda pregunta y **no se esconden los botones de
    SOLO y multijugador**: dejarlos puestos deja claro que se puede volver atrás
    escribiendo encima lo que ya se eligió.
    """
    marco.grid_rowconfigure(0, weight=1)
    # Los botones de arriba se hunden un poco para que el ojo baje a la pregunta
    # nueva, que es la que importa. Sin esto parece que solo hay dos botones y la
    # segunda pregunta aparece por sorpresa.
    for widget in marco.grid_slaves(row=1):
        widget.grid_configure(pady=12)
    marco_color = next(
        widget for widget in marco.winfo_children() if isinstance(widget, ttk.Frame)
    )
    marco_color.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(12, 0))
    dialogo.update_idletasks()


def _cancelar(eleccion: dict[str, object]) -> None:
    """Cierra el diálogo dejando ``CANCELADO``: es lo que hace la X de la ventana.

    Cerrar con la X **no** es como no haber elegido nada de momento: se devuelve
    ``CANCELADO`` para que quien llama pueda distinguir "cerré sin querer" de
    "elegí multijugador", que también vale ``None``.
    """
    eleccion["bando"] = CANCELADO
    ventana = eleccion.get("dialogo")
    if ventana is not None:
        ventana.destroy()


def _elegir(eleccion: dict[str, object], bando: Color | None) -> None:
    """Guarda el bando elegido y cierra el diálogo.

    Guarda primero y cierra después, para que si el ``destroy()`` falla (que en
    pruebas simuladas a veces pasa) la respuesta ya esté puesta.
    """
    eleccion["bando"] = bando
    ventana = eleccion.get("dialogo")
    if ventana is not None:
        ventana.destroy()

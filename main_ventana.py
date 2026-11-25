"""Arranque del programa: ``python main_ventana.py``.

Esta es **la única** forma de arrancar. Antes había tres (la consola, la ventana
de menús y esta) y se elegía una al arrancar; ahora no hay nada que elegir.

La vista es ``VentanaAjedrez`` y **no** cumple ``InterfazVista``: no tiene
menús. Quien sí lo cumple es ``SalidaDeConsola``, el adaptador que le pasa el
controlador (ver ``views/interfaz.py``). En lugar de preguntar, la pantalla llama
directamente a los métodos del controlador cuando alguien pulsa un botón o hace
clic en una casilla
(``aplicar_jugada``, ``guardar``, ``cargar``, ``deshacer``, etc.). El controlador
ya estaba preparado: lo único que hizo falta fue ``aplicar_jugada(texto)`` para
que no tuviera que pasar por ``pedir_jugada()``.

Por eso no hay ningún puente de hilos. Todo corre en el hilo principal de
``tkinter``, y eso es lo correcto: un clic llama a un método, ese método actualiza
la partida y la ventana se redibuja. No hay esperas entre hilos, no hay eventos
cruzados y no hay nada que sincronizar. El bucle es el de siempre:
``root.mainloop()``.

Antes de construir el tablero se pregunta **con qué color se entra**, en
``views/ventana_arranque.py``: primero salen los botones SOLO y Multiplayer y, si
se pulsa SOLO, la pregunta del color. Es aquí, y no en el panel del tablero, porque
elegir bando tiene una consecuencia que no es obvia (siempre mueven las blancas
primero) y conviene decidirla antes de abrir el tablero, no con la partida ya a la
vista. Por eso el panel no tiene selector de bando: el bando queda fijado al
entrar.

El almacenamiento se decide aquí y sin preguntar: **JSON**. Antes se ofrecían
JSON y FEN con un diálogo al arrancar, y con la consola y la ventana de menús
fuera ya no hay a quién darle la elección. Se queda el JSON, que es el formato por
defecto del programa y el único que guarda el historial (y por tanto el único que
permite deshacer). ``FENStorage`` y ``storage/fen_storage.py`` **se conservan**,
con sus pruebas: siguen siendo la forma de exportar una posición a otro
programa, aunque la ventana ya no los ofrezca.
"""

from __future__ import annotations

import sys
from pathlib import Path

import tkinter as tk
from tkinter import messagebox

RAIZ = Path(__file__).resolve().parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from storage.json_storage import JSONStorage  # noqa: E402
from views.ventana import VentanaAjedrez  # noqa: E402
from views.ventana_arranque import CANCELADO, elegir_modo  # noqa: E402

# Carpeta donde se guardan las partidas. Se resuelve a partir de la ubicación de
# este archivo, y no del directorio desde el que se ejecute, para que las
# partidas se guarden siempre en el mismo sitio.
CARPETA_DATOS = RAIZ / "data"


def main() -> int:
    root = tk.Tk()
    # La ventana principal **no se enseña todavía**: primero sale la de arranque
    # (SOLO / multijugador y, si se pulsa SOLO, el color). Por eso está oculta con
    # ``withdraw`` en vez de abrirse normal, y por eso el bando se pregunta antes
    # de construir el tablero. Así no se ve nunca un tablero sin bando elegido.
    root.withdraw()

    bando = elegir_modo(root)

    if bando is CANCELADO:
        # Se cerró la ventana de arranque con la X sin elegir nada. No es un
        # error ni un fallo: es el usuario quitando el programa, así que se sale
        # con 0 y sin avisar de nada.
        root.destroy()
        return 0

    # Se construye la ventana del tablero con el bando ya elegido y se le pasa un
    # almacenamiento provisional, que se sustituye justo después. Se hace en este
    # orden porque ``VentanaAjedrez`` necesita un almacenamiento en el
    # constructor, y porque así la ventana ya está construida cuando se
    # configura el definitivo.
    ventana = VentanaAjedrez(root, color=bando)
    root.deiconify()
    root.lift()
    root.attributes('-topmost', True)
    root.after(0, lambda: root.attributes('-topmost', False))
    root.focus_force()
    root.update()

    try:
        storage = JSONStorage(CARPETA_DATOS / "partidas.json")
    except OSError as error:
        # Si la carpeta de datos no se puede crear no hay nada que hacer: avisar
        # y terminar es mejor que dejar una traza de error. Se cierra ``root``
        # antes de volver, o el proceso se queda con una ventana muerta.
        messagebox.showerror(
            "Error", f"No se pudo preparar la carpeta de datos ({error})", parent=root
        )
        root.destroy()
        return 1

    ventana.storage = storage
    ventana.controlador.storage = storage
    ventana._anotar(f"Las partidas se guardarán en: {storage.ruta}")

    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

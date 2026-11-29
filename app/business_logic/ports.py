"""Puertos (contratos) de la capa de negocio.

Un **puerto** es una clase abstracta que la lógica define y la persistencia
implementa. Es el "D" de SOLID (inversión de dependencias): ``business_logic``
no importa ``persistence``; es ``persistence`` la que se adapta al contrato que
la lógica dicta. Por eso este archivo vive aquí y no en ``persistence/``.

Consecuencias prácticas:

- El ``PartidaController`` recibe un ``BaseStorage`` por constructor y no sabe
  si detrás hay SQLite o JSON. En las pruebas se le pasa un almacenamiento en
  memoria; en producción, ``SQLiteStorage``. Eso es **LSP**: ambos son
  intercambiables donde se espera ``BaseStorage``.
- La interfaz (Flask) no importa este módulo: depende de un ``Protocol`` con
  pocos métodos (ISP), así que cambiar el almacenamiento no toca las rutas.

Contrato de identificadores: los ``id`` son enteros y los asigna el
almacenamiento. ``guardar_*`` hace *upsert*: si la entidad trae ``id`` nulo
inserta y devuelve el id nuevo; si trae id, actualiza esa fila. Así el
controlador no necesita distinguir "crear" de "actualizar" en cada ruta.

Contrato de errores: pedir algo inexistente lanza ``NoEncontradoError``
(definido en ``errors.py``), nunca una excepción propia de SQLAlchemy ni de
``json``. La interfaz traduce ese tipo a 404 sin saber qué base de datos hay
detrás.

Nota: ``FenCodec`` (conversión Tablero <-> FEN) se añadirá a este módulo cuando
Alejandro revise el contrato; de momento FEN se resuelve dentro del adaptador
de persistencia para no ampliar los contratos sin aprobación de ambos.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # Se importa solo para el chequeo de tipos: en tiempo de ejecución no se
    # importan las entidades, así que ``ports.py`` se puede cargar aunque las
    # entidades todavía no existan (y no se crean ciclos de importación).
    from app.business_logic.entidades.apertura import Apertura
    from app.business_logic.entidades.ejercicio import Ejercicio
    from app.business_logic.entidades.partida import Partida

__all__ = ["BaseStorage"]


class BaseStorage(ABC):
    """Contrato único de los almacenamientos de ChessLab.

    Hereda de ``ABC``: una subclase que olvide implementar un método falla al
    instanciarse (no al usarse), que es donde el error se encuentra de
    inmediato. ``SQLiteStorage`` y ``JsonStorage`` son las dos implementaciones
    previstas y deben ser intercambiables (LSP).
    """

    # ------------------------------------------------------------------
    # Partidas
    # ------------------------------------------------------------------

    @abstractmethod
    def guardar_partida(self, partida: Partida) -> int:
        """Guarda una partida completa (con sus jugadas y errores) y devuelve su id.

        Es un *upsert*: si ``partida.id`` es ``None`` inserta una fila nueva y
        devuelve el id asignado; si ya trae id, actualiza esa partida. El
        controlador asigna el resultado a ``partida.id``.

        Se guarda la partida entera (agregado) y no jugada por jugada para que
        una partida a medias no quede con jugadas huérfanas en la base.
        """

    @abstractmethod
    def obtener_partida(self, partida_id: int) -> Partida:
        """Devuelve la partida con ese id.

        Lanza
        -----
        NoEncontradoError
            Si no existe. La interfaz lo convierte en 404.
        """

    @abstractmethod
    def listar_partidas(self) -> list[Partida]:
        """Todas las partidas, de la más reciente a la más antigua.

        El orden importa porque es el que se muestra en el inicio: lo último
        que se jugó va primero. Si no hay ninguna devuelve ``[]`` (nunca
        ``None``): "no hay partidas" es el estado normal de un usuario nuevo.
        """

    @abstractmethod
    def eliminar_partida(self, partida_id: int) -> bool:
        """Borra la partida y devuelve ``True`` si existía, ``False`` si no.

        Devolver un booleano en vez de lanzar excepción es deliberado: borrar
        algo que ya no está es un caso normal (dos pestañas abiertas), no un
        fallo del programa.
        """

    # ------------------------------------------------------------------
    # Ejercicios (mazo de repaso espaciado)
    # ------------------------------------------------------------------

    @abstractmethod
    def guardar_ejercicio(self, ejercicio: Ejercicio) -> int:
        """Guarda un ejercicio y devuelve su id (mismo *upsert* que las partidas).

        Se llama al crear el ejercicio (al clasificar un error grave) y cada
        vez que el mazo actualiza su intervalo, su fecha de revisión o su racha.
        """

    @abstractmethod
    def obtener_ejercicio(self, ejercicio_id: int) -> Ejercicio:
        """Devuelve el ejercicio con ese id.

        Lanza
        -----
        NoEncontradoError
            Si no existe.
        """

    @abstractmethod
    def listar_ejercicios(self) -> list[Ejercicio]:
        """Todos los ejercicios guardados, sin filtrar.

        Se usa para las estadísticas de progreso (errores por tipo y apertura)
        y para la vista de administración del mazo.
        """

    @abstractmethod
    def listar_ejercicios_pendientes(self, hasta: date) -> list[Ejercicio]:
        """Ejercicios cuya ``proxima_revision`` es anterior o igual a ``hasta``.

        Es la consulta de ``GET /entrenar``: el mazo solo ofrece lo que toca
        repasar hoy. ``hasta`` se recibe como parámetro (y no se lee
        ``date.today()`` aquí) para que la prueba pueda fijar la fecha y no
        dependa del reloj de la máquina.

        Deben venir ordenados por ``proxima_revision`` ascendente: primero lo
        más atrasado.
        """

    # ------------------------------------------------------------------
    # Aperturas (catálogo ECO)
    # ------------------------------------------------------------------

    @abstractmethod
    def listar_aperturas(self) -> list[Apertura]:
        """Todo el catálogo de aperturas, para construir el árbol en memoria.

        El árbol es pequeño (cientos de nodos) y se consulta en cada partida,
        así que se carga una vez y se filtra en ``business_logic`` en vez de
        hacer una consulta por jugada.
        """

    @abstractmethod
    def obtener_apertura(self, eco: str) -> Apertura | None:
        """Devuelve la apertura con ese código ECO, o ``None`` si no existe.

        Devuelve ``None`` (y no lanza ``NoEncontradoError``) porque se usa
        mientras se recorre una partida: una apertura desconocida es un dato
        normal, no un error que deba cortar el análisis.
        """

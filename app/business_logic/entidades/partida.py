"""La partida: el tablero, el turno, el historial y el resultado.

``Partida`` es la entidad que orquesta una partida de ajedrez completa. No
valida reglas de movimiento (eso es ``Tablero``): su trabajo es llevar el turno,
anotar cada jugada con su SAN, detectar el final y permitir deshacer.

Por qué el final se recalcula y no se "avisa" desde fuera: después de cada
jugada el estado se deriva de la posición (¿hay jugadas legales?, ¿hay material
suficiente?, ¿se repitió tres veces?). Así no puede quedar desincronizado, y
``deshacer`` funciona sin guardar estados intermedios.

Cómo se detecta el final (FIDE):

- **Jaque mate**: el bando al que le toca no tiene jugadas legales y su rey
  está en jaque.
- **Ahogado**: no tiene jugadas legales y su rey no está en jaque.
- **Tablas por material insuficiente**: ningún bando puede dar mate con lo que
  queda (rey solo, rey + una pieza menor, o alfiles todos del mismo color).
- **Tablas por repetición triple**: la misma posición con el mismo turno
  aparece tres veces.
- **Abandono**: lo declara un jugador; no se deduce del tablero.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.jugada import Jugada
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.notacion import a_san
from app.business_logic.entidades.pieza import (
    Alfil,
    Caballo,
    Dama,
    Peon,
    Pieza,
    Rey,
    Torre,
)
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import (
    EntradaInvalidaError,
    ErrorDominio,
    JugadaIlegalError,
    PartidaTerminadaError,
)

__all__ = ["EstadoPartida", "Partida"]

# Letras y nombres que el usuario puede mandar para promocionar. Se aceptan las
# dos notaciones (la inglesa del FEN y la española) porque la interfaz es en
# español pero los FEN importados vienen en inglés.
_PROMOCIONES: dict[str, type[Pieza]] = {
    "Q": Dama,
    "D": Dama,
    "DAMA": Dama,
    "R": Torre,
    "T": Torre,
    "TORRE": Torre,
    "B": Alfil,
    "A": Alfil,
    "ALFIL": Alfil,
    "N": Caballo,
    "C": Caballo,
    "CABALLO": Caballo,
}

_PIEZAS_DE_PROMOCION = (Dama, Torre, Alfil, Caballo)


class EstadoPartida(Enum):
    """En qué punto está la partida."""

    EN_CURSO = "en curso"
    JAQUE_MATE = "jaque mate"
    AHOGADO = "ahogado"
    TABLAS = "tablas"
    ABANDONO = "abandono"

    @property
    def terminada(self) -> bool:
        """True si ya no se puede jugar."""
        return self is not EstadoPartida.EN_CURSO


class Partida:
    """Una partida en curso o terminada.

    Se construye con la posición inicial, o con cualquier ``Tablero`` y turno
    (útil para ejercicios y pruebas). ``fecha`` se inyecta para poder fijarla
    en las pruebas; por defecto es el momento de creación.
    """

    def __init__(
        self,
        tablero: Tablero | None = None,
        turno: Color = Color.BLANCO,
        fecha: datetime | None = None,
        partida_id: int | None = None,
        apertura: Apertura | None = None,
    ) -> None:
        self.id = partida_id
        self.fecha = fecha if fecha is not None else datetime.now()
        self.tablero = tablero if tablero is not None else Tablero.posicion_inicial()
        self.turno = turno
        if apertura is not None and not isinstance(apertura, Apertura):
            raise ErrorDominio("La apertura de una partida debe ser una Apertura.")
        # Apertura a la que pertenece la partida (1-N en el modelo de datos).
        # Es opcional: una partida recién creada todavía no tiene apertura.
        self.apertura = apertura
        self.estado = EstadoPartida.EN_CURSO
        self.ganador: Color | None = None
        self.jugadas: list[Jugada] = []

        # Posición de partida, para poder reconstruir al deshacer.
        self._tablero_inicial = self.tablero.clonar()
        self._turno_inicial = turno

        # Cuántas veces ha aparecido cada posición (tablero + turno).
        self._repeticiones: dict[str, int] = {}
        self._registrar_posicion()
        self.recalcular_estado()

    # ------------------------------------------------------------------
    # Consulta
    # ------------------------------------------------------------------
    @property
    def esta_terminada(self) -> bool:
        """True si ya no se puede jugar (mate, tablas o abandono)."""
        return self.estado.terminada

    @property
    def resultado(self) -> str:
        """Resultado en formato de PGN: ``1-0``, ``0-1``, ``1/2-1/2`` o ``*``."""
        if self.estado is EstadoPartida.EN_CURSO:
            return "*"
        if self.estado in (EstadoPartida.AHOGADO, EstadoPartida.TABLAS):
            return "1/2-1/2"
        return "1-0" if self.ganador is Color.BLANCO else "0-1"

    @property
    def ultima_jugada(self) -> Jugada | None:
        """La última jugada, o ``None`` si aún no se ha jugado."""
        return self.jugadas[-1] if self.jugadas else None

    @property
    def tablero_inicial(self) -> Tablero:
        """Copia del tablero con el que empezó la partida.

        Se devuelve un clon para que el análisis (que recorre la partida desde
        el principio) no pueda modificar la posición de partida.
        """
        return self._tablero_inicial.clonar()

    @property
    def turno_inicial(self) -> Color:
        """Color que movía al empezar (normalmente blancas)."""
        return self._turno_inicial

    def movimientos_disponibles(self) -> list[Movimiento]:
        """Jugadas legales del bando al que le toca (para la interfaz)."""
        return self.tablero.movimientos_legales(self.turno)

    # ------------------------------------------------------------------
    # Jugadas
    # ------------------------------------------------------------------
    def mover(
        self,
        origen: Posicion | str,
        destino: Posicion | str,
        promocion: type[Pieza] | str | None = None,
    ) -> Jugada:
        """Juega ``origen`` -> ``destino`` y devuelve la jugada anotada.

        Si un peón llega a la última fila sin promoción indicada, se corona
        dama por defecto (la elección más común y la que espera el usuario al
        hacer doble clic). Si la jugada es ilegal, lanza ``JugadaIlegalError``
        **sin tocar el tablero**: el usuario puede intentar otra.
        """
        if self.esta_terminada:
            raise PartidaTerminadaError(
                f"La partida terminó ({self.estado.value}); no se puede jugar."
            )

        origen_pos = self._a_posicion(origen)
        destino_pos = self._a_posicion(destino)
        clase_promocion = self._a_promocion(promocion)

        pieza = self.tablero.obtener(origen_pos)
        if pieza is None or pieza.color is not self.turno:
            # ``Tablero`` no sabe de turnos: valida movimientos para cualquier
            # color. El turno es responsabilidad de la partida.
            bando = "blancas" if self.turno is Color.BLANCO else "negras"
            raise JugadaIlegalError(
                f"Jugada ilegal: mueven las {bando} y no hay pieza propia en "
                f"{origen_pos.notacion}."
            )

        if (
            clase_promocion is None
            and isinstance(pieza, Peon)
            and destino_pos.fila in (0, 7)
        ):
            clase_promocion = Dama

        movimiento = Movimiento(origen_pos, destino_pos, clase_promocion)
        if not self.tablero.es_legal(movimiento):
            raise JugadaIlegalError(f"Jugada ilegal: {movimiento.notacion}.")

        # El SAN se calcula ANTES de aplicar: necesita la posición de origen.
        san = a_san(self.tablero, movimiento)
        self.tablero.aplicar(movimiento)

        jugada = Jugada(
            numero=len(self.jugadas) // 2 + 1,
            color=self.turno,
            movimiento=movimiento,
            san=san,
        )
        self.jugadas.append(jugada)
        self.turno = self.turno.contrario
        self._registrar_posicion()
        self.recalcular_estado()
        return jugada

    def deshacer(self) -> Movimiento | None:
        """Retira la última jugada y devuelve su movimiento.

        Reconstruye la partida desde la posición inicial en lugar de guardar
        copias del tablero por jugada: es más simple y no puede quedar una copia
        desactualizada. El coste es O(n) por deshacer, aceptable para partidas
        de entrenamiento.
        """
        if not self.jugadas:
            return None

        ultima = self.jugadas.pop()
        self._reconstruir()
        return ultima.movimiento

    def abandonar(self, color: Color | None = None) -> None:
        """El jugador ``color`` abandona; gana el rival.

        Si no se indica color, abandona quien tiene el turno (lo natural en la
        interfaz: pulsas "abandonar" cuando te toca a ti).
        """
        if self.esta_terminada:
            raise PartidaTerminadaError("La partida ya había terminado.")
        quien = color if color is not None else self.turno
        self.estado = EstadoPartida.ABANDONO
        self.ganador = quien.contrario

    # ------------------------------------------------------------------
    # Detección del final
    # ------------------------------------------------------------------
    def recalcular_estado(self) -> EstadoPartida:
        """Deduce el estado a partir de la posición actual y lo guarda."""
        if self.estado is EstadoPartida.ABANDONO:
            return self.estado

        if not self.tablero.movimientos_legales(self.turno):
            if self.tablero.esta_en_jaque(self.turno):
                self.estado = EstadoPartida.JAQUE_MATE
                self.ganador = self.turno.contrario
            else:
                self.estado = EstadoPartida.AHOGADO
                self.ganador = None
        elif self._material_insuficiente():
            self.estado = EstadoPartida.TABLAS
            self.ganador = None
        elif self._repeticiones.get(self._clave_actual(), 0) >= 3:
            self.estado = EstadoPartida.TABLAS
            self.ganador = None
        else:
            self.estado = EstadoPartida.EN_CURSO
            self.ganador = None
        return self.estado

    def _material_insuficiente(self) -> bool:
        """True si ningún bando puede dar mate con las piezas que quedan.

        Casos de tablas: rey solo, rey + una pieza menor, y cualquier número de
        alfiles siempre que estén todos en casillas del mismo color (no pueden
        cubrir las dos diagonales necesarias para el mate).
        """
        piezas = [pieza for pieza in self.tablero.piezas() if not isinstance(pieza, Rey)]
        if any(isinstance(pieza, (Peon, Torre, Dama)) for pieza in piezas):
            return False
        if len(piezas) <= 1:
            return True
        if all(isinstance(pieza, Alfil) for pieza in piezas):
            return len({pieza.posicion.es_oscura for pieza in piezas}) == 1
        return False

    # ------------------------------------------------------------------
    # Utilidades internas
    # ------------------------------------------------------------------
    def _clave_actual(self) -> str:
        """Identifica la posición: tablero + turno."""
        return f"{self.tablero.clave()}|{self.turno.value}"

    def _registrar_posicion(self) -> None:
        clave = self._clave_actual()
        self._repeticiones[clave] = self._repeticiones.get(clave, 0) + 1

    def _reconstruir(self) -> None:
        """Vuelve a la posición inicial y reaplica las jugadas que quedan."""
        self.tablero = self._tablero_inicial.clonar()
        self.turno = self._turno_inicial
        self._repeticiones = {}
        self.estado = EstadoPartida.EN_CURSO
        self.ganador = None
        self._registrar_posicion()
        for jugada in self.jugadas:
            # Ya se validaron al jugarlas: se aplican directo, sin recalcular
            # la legalidad, para no gastar tiempo ni depender del historial.
            self.tablero._aplicar(jugada.movimiento)
            self.turno = self.turno.contrario
            self._registrar_posicion()
        self.recalcular_estado()

    @staticmethod
    def _a_posicion(valor: Posicion | str) -> Posicion:
        """Convierte ``"e4"`` o ``Posicion`` a ``Posicion``."""
        if isinstance(valor, Posicion):
            return valor
        if isinstance(valor, str):
            try:
                return Posicion.desde_notacion(valor)
            except ErrorDominio as exc:
                raise EntradaInvalidaError(f"Casilla inválida: {valor!r}.") from exc
        raise EntradaInvalidaError(f"Casilla inválida: {valor!r}.")

    @staticmethod
    def _a_promocion(valor: type[Pieza] | str | None) -> type[Pieza] | None:
        """Normaliza la promoción a una clase de pieza.

        Acepta la clase (``Dama``), la letra del FEN (``"q"``) o el nombre en
        español (``"dama"``). Solo se permite dama, torre, alfil o caballo.
        """
        if valor is None:
            return None
        if isinstance(valor, type) and issubclass(valor, Pieza):
            clase = valor
        elif isinstance(valor, str):
            clase = _PROMOCIONES.get(valor.strip().upper())
            if clase is None:
                raise EntradaInvalidaError(f"Promoción inválida: {valor!r}.")
        else:
            raise EntradaInvalidaError(f"Promoción inválida: {valor!r}.")

        if clase not in _PIEZAS_DE_PROMOCION:
            raise EntradaInvalidaError(
                f"Promoción inválida: {valor!r}; debe ser dama, torre, alfil o caballo."
            )
        return clase

    def __str__(self) -> str:
        turno = "blancas" if self.turno is Color.BLANCO else "negras"
        return f"Partida {self.id or 'nueva'} ({len(self.jugadas)} jugadas, {self.estado.value}, mueven {turno})"

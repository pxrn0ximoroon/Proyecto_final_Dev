"""PartidaController: el punto donde el dominio se encuentra con el almacenamiento.

Es la capa que usan las rutas de Flask. Su trabajo:

- **Orquestar** entidades, motor, clasificador y mazo.
- **Persistir** a través del puerto ``BaseStorage`` (nunca de SQL ni de Flask).
- **Lanzar el análisis en segundo plano** con ``ThreadPoolExecutor`` para que
  ``POST /partidas/<id>/analizar`` responda enseguida y
  ``GET /partidas/<id>/analisis`` consulte el avance.

Concurrencia (lo que hay que poder explicar):

- Un ``threading.Lock`` **por partida**: mientras se analiza una partida nadie
  la mueve ni la analiza dos veces. Los diccionarios de *locks* y de progreso
  se protegen con un **lock global** propio, porque ``dict`` no es seguro entre
  hilos para crear entradas nuevas.
- Dos partidas distintas se analizan a la vez (hasta ``trabajadores``).
- Los contadores de progreso usan un lock corto aparte para que consultar el
  estado no espere a que termine el análisis.

El GIL: el análisis es trabajo de CPU en Python puro, así que **no** se espera
una mejora lineal al subir hilos. Eso se mide, no se supone (ver
``app/utilities/benchmark_hilos.py``).

FEN: el dominio no sabe escribir FEN. El controlador recibe dos funciones
inyectadas (``de_fen`` y ``a_fen``) que la interfaz conecta con
``persistence/fen_io.py``. En las pruebas se usan las de ``tests/apoyo.py``.
Así no se amplía el contrato ``BaseStorage`` sin aprobación de los dos.

``a_fen`` recibe el tablero **y el color al que le toca mover**, porque el
turno no está en el ``Tablero`` (lo lleva la ``Partida``) y un FEN sin el turno
correcto se lee mal: un ejercicio de una jugada de negras aparecería con las
blancas a mover.
"""

from __future__ import annotations

import random
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Callable

from app.business_logic.aperturas import CatalogoAperturas
from app.business_logic.clasificador import Clasificador
from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.jugada import Jugada, TipoClasificacion
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.partida import Partida
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import (
    EntradaInvalidaError,
    ErrorDominio,
    NoEncontradoError,
    RespuestaInvalidaError,
)
from app.business_logic.mazo import Mazo
from app.business_logic.motor import Motor
from app.business_logic.ports import BaseStorage
from app.business_logic.progreso import ResumenProgreso, calcular_resumen

__all__ = ["EstadoAnalisis", "PartidaController", "ProgresoAnalisis"]


class EstadoAnalisis(Enum):
    """Estado de la tarea de análisis de una partida."""

    PENDIENTE = "pendiente"
    EN_CURSO = "en curso"
    TERMINADO = "terminado"
    ERROR = "error"


@dataclass(slots=True)
class ProgresoAnalisis:
    """Instantánea del avance, apta para devolver como JSON."""

    estado: EstadoAnalisis = EstadoAnalisis.PENDIENTE
    hechas: int = 0
    total: int = 0
    error: str | None = None

    @property
    def porcentaje(self) -> int:
        """Avance de 0 a 100 (0 si la partida no tiene jugadas)."""
        if self.total == 0:
            return 100 if self.estado is EstadoAnalisis.TERMINADO else 0
        return int(100 * self.hechas / self.total)


class PartidaController:
    """Casos de uso de la aplicación, independientes de Flask y de SQL."""

    def __init__(
        self,
        storage: BaseStorage,
        motor: Motor | None = None,
        clasificador: Clasificador | None = None,
        de_fen: Callable[[str], Tablero] | None = None,
        a_fen: Callable[[Tablero, Color], str] | None = None,
        trabajadores: int = 2,
        reloj: Callable[[], date] = date.today,
    ) -> None:
        self._storage = storage
        self._motor = motor if motor is not None else Motor()
        self._clasificador = (
            clasificador if clasificador is not None else Clasificador(self._motor)
        )
        self._de_fen = de_fen
        self._a_fen = a_fen
        self._reloj = reloj

        self._executor = ThreadPoolExecutor(
            max_workers=max(1, trabajadores), thread_name_prefix="analisis"
        )
        self._locks: dict[int, threading.Lock] = {}
        self._locks_guarda = threading.Lock()

        self._progreso: dict[int, ProgresoAnalisis] = {}
        self._futuros: dict[int, Future[None]] = {}
        self._progreso_guarda = threading.Lock()

    # ------------------------------------------------------------------
    # Context manager: cierra el pool al salir del ``with``
    # ------------------------------------------------------------------
    def __enter__(self) -> PartidaController:
        return self

    def __exit__(self, *_: object) -> None:
        self.cerrar()

    def cerrar(self, esperar: bool = True) -> None:
        """Apaga el pool de hilos (por defecto espera a que terminen)."""
        self._executor.shutdown(wait=esperar)

    # ------------------------------------------------------------------
    # Partidas
    # ------------------------------------------------------------------
    def crear_partida(
        self,
        tablero: Tablero | None = None,
        turno: Color = Color.BLANCO,
        fecha: datetime | date | None = None,
    ) -> Partida:
        """Crea y guarda una partida nueva; devuelve la entidad con su id.

        ``fecha`` es opcional y existe para **conservar la fecha original** de
        una partida importada (CSV). Si se omite, se usa el reloj inyectado y la
        hora actual, como antes.

        Acepta ``datetime`` (se usa tal cual) o ``date`` (se toma a las 00:00 de
        ese día). Cualquier otra cosa es ``EntradaInvalidaError``: la fecha
        viene del usuario y no debe romper la partida con un ``AttributeError``.
        """
        partida = Partida(
            tablero=tablero,
            turno=turno,
            fecha=self._fecha_de_creacion(fecha),
        )
        partida.id = self._storage.guardar_partida(partida)
        return partida

    def listar_partidas(self) -> list[Partida]:
        return self._storage.listar_partidas()

    def obtener_partida(self, partida_id: int) -> Partida:
        """Carga la partida o lanza ``NoEncontradoError`` (404 en la ruta)."""
        return self._storage.obtener_partida(partida_id)

    def eliminar_partida(self, partida_id: int) -> bool:
        """Borra la partida; devuelve si existía."""
        with self._lock_de(partida_id):
            return self._storage.eliminar_partida(partida_id)

    def mover(
        self,
        partida_id: int,
        origen: str,
        destino: str,
        promocion: str | None = None,
    ) -> Jugada:
        """Juega y guarda. Una jugada ilegal no deja la partida a medias."""
        with self._lock_de(partida_id):
            partida = self._storage.obtener_partida(partida_id)
            jugada = partida.mover(origen, destino, promocion)
            self._storage.guardar_partida(partida)
            return jugada

    def deshacer(self, partida_id: int) -> Movimiento | None:
        """Retira la última jugada, la persiste y devuelve su movimiento.

        Devuelve ``None`` si la partida no tiene jugadas (no es un error:
        pulsar "deshacer" en una partida vacía es normal). Se hace bajo el
        lock de la partida para no competir con ``mover`` ni con el análisis.
        """
        with self._lock_de(partida_id):
            partida = self._storage.obtener_partida(partida_id)
            movimiento = partida.deshacer()
            if movimiento is not None:
                self._storage.guardar_partida(partida)
            return movimiento

    def abandonar(self, partida_id: int, color: Color | None = None) -> Partida:
        with self._lock_de(partida_id):
            partida = self._storage.obtener_partida(partida_id)
            partida.abandonar(color)
            self._storage.guardar_partida(partida)
            return partida

    # ------------------------------------------------------------------
    # Bot, sugerencias y mapa de calor
    # ------------------------------------------------------------------
    def jugar_bot(self, partida_id: int, nivel: int = 2) -> Jugada | None:
        """Juega por el bando al que le toca con el motor propio.

        ``nivel`` 1 (fácil) elige entre las mejores jugadas a profundidad 1 con
        algo de azar; 2 y 3 buscan con alfa-beta a esa profundidad. Devuelve
        ``None`` si la partida ya terminó o no hay jugadas legales.
        """
        nivel = self._nivel_valido(nivel)
        with self._lock_de(partida_id):
            partida = self._storage.obtener_partida(partida_id)
            if partida.esta_terminada:
                return None
            movimiento = self._elegir_para_bot(partida.tablero, partida.turno, nivel)
            if movimiento is None:
                return None
            promocion = (
                movimiento.promocion.LETRA if movimiento.promocion is not None else None
            )
            jugada = partida.mover(
                movimiento.origen.notacion, movimiento.destino.notacion, promocion
            )
            self._storage.guardar_partida(partida)
            return jugada

    def sugerir(
        self, partida_id: int, profundidad: int = 2
    ) -> tuple[Movimiento, int] | None:
        """Mejor jugada para el bando que mueve: ``(movimiento, evaluación)``."""
        partida = self._storage.obtener_partida(partida_id)
        if partida.esta_terminada:
            return None
        valor, mejor = self._motor.mejor_jugada(
            partida.tablero, partida.turno, profundidad
        )
        return (mejor, valor) if mejor is not None else None

    def mapa_calor(
        self,
        partida_id: int,
        origen: str | None = None,
        profundidad: int = 2,
    ) -> list[tuple[str, str, int]]:
        """Valor de cada destino posible para el bando que mueve.

        Con ``origen`` solo cuenta las jugadas de esa pieza. Sin él, se queda
        con la mejor jugada hacia cada casilla (dónde conviene jugar).
        Devuelve ``(origen, destino, valor)`` con el valor desde el punto de
        vista de quien mueve.
        """
        partida = self._storage.obtener_partida(partida_id)
        if partida.esta_terminada:
            return []
        tablero, turno = partida.tablero, partida.turno
        mejores: dict[str, tuple[str, int]] = {}
        for movimiento in tablero.movimientos_legales(turno):
            if origen is not None and movimiento.origen.notacion != origen:
                continue
            valor = self._motor.valor_de_jugada(tablero, movimiento, turno, profundidad)
            destino = movimiento.destino.notacion
            actual = mejores.get(destino)
            if actual is None or valor > actual[1]:
                mejores[destino] = (movimiento.origen.notacion, valor)
        return [(desde, destino, valor) for destino, (desde, valor) in mejores.items()]

    def mejor_alternativa(
        self, partida_id: int, indice: int
    ) -> tuple[Movimiento, int] | None:
        """Lo que el motor habría jugado en lugar de la jugada ``indice`` (desde 0)."""
        partida = self._storage.obtener_partida(partida_id)
        if not 0 <= indice < len(partida.jugadas):
            raise NoEncontradoError(
                f"La partida {partida_id} no tiene la jugada {indice}."
            )
        tablero = partida.tablero_inicial.clonar()
        turno = partida.turno_inicial
        for jugada in partida.jugadas[:indice]:
            tablero.aplicar(jugada.movimiento)
            turno = turno.contrario
        valor, mejor = self._motor.mejor_jugada(tablero, turno)
        return (mejor, valor) if mejor is not None else None

    @staticmethod
    def _nivel_valido(nivel: int) -> int:
        if nivel not in (1, 2, 3):
            raise EntradaInvalidaError("El nivel del bot debe ser 1, 2 o 3.")
        return nivel

    def _elegir_para_bot(
        self, tablero: Tablero, turno: Color, nivel: int
    ) -> Movimiento | None:
        if nivel >= 2:
            return self._motor.mejor_jugada(tablero, turno, nivel)[1]
        valoradas = [
            (self._motor.valor_de_jugada(tablero, movimiento, turno, 1), movimiento)
            for movimiento in tablero.movimientos_legales(turno)
        ]
        if not valoradas:
            return None
        valoradas.sort(key=lambda par: par[0], reverse=True)
        return random.choice(valoradas[:4])[1]

    # ------------------------------------------------------------------
    # Aperturas
    # ------------------------------------------------------------------
    def catalogo_aperturas(self) -> CatalogoAperturas:
        """Construye el árbol ECO con las aperturas del almacenamiento.

        El puerto entrega una lista plana y ``CatalogoAperturas`` la convierte
        en árbol consultable (familias y variantes). Se arma en cada llamada a
        partir de una sola consulta porque el catálogo es pequeño; si el
        adaptador todavía no tiene datos, devuelve un árbol vacío en vez de
        fallar.
        """
        return CatalogoAperturas(self._storage.listar_aperturas())

    def asignar_apertura(self, partida_id: int, eco: str) -> Partida:
        """Asigna una apertura del catálogo a ``partida_id`` y la guarda.

        El ECO se normaliza (``"c50"`` -> ``"C50"``) para que la interfaz no
        tenga que conocer el formato del catálogo.

        Lanza
        -----
        NoEncontradoError
            Si la partida no existe o el ECO no está en el catálogo.
        """
        with self._lock_de(partida_id):
            partida = self._storage.obtener_partida(partida_id)
            apertura = self._apertura(eco)
            if apertura is None:
                raise NoEncontradoError(f"No existe la apertura {eco!r}.")
            partida.apertura = apertura
            self._storage.guardar_partida(partida)
            return partida

    def _apertura(self, eco: str) -> Apertura | None:
        """Busca un ECO en el almacenamiento y comprueba el tipo recibido."""
        if not isinstance(eco, str) or not eco.strip():
            return None
        apertura = self._storage.obtener_apertura(eco.strip().upper())
        if apertura is None:
            return None
        if not isinstance(apertura, Apertura):
            raise ErrorDominio(
                "El almacenamiento devolvió una apertura que no es del dominio."
            )
        return apertura

    # ------------------------------------------------------------------
    # Análisis en segundo plano
    # ------------------------------------------------------------------
    def analizar(self, partida_id: int, profundidad: int | None = None) -> ProgresoAnalisis:
        """Lanza el análisis y responde de inmediato con el estado.

        Si ya hay un análisis en curso para esa partida no se lanza otro: se
        devuelve el que está. Eso hace la ruta idempotente ante doble clic.
        """
        # Cargar primero: si no existe, el 404 sale antes de lanzar nada.
        partida = self._storage.obtener_partida(partida_id)

        with self._progreso_guarda:
            actual = self._progreso.get(partida_id)
            if actual is not None and actual.estado is EstadoAnalisis.EN_CURSO:
                return replace(actual)
            self._progreso[partida_id] = ProgresoAnalisis(
                estado=EstadoAnalisis.EN_CURSO, total=len(partida.jugadas)
            )
            futuro = self._executor.submit(
                self._analizar_en_segundo_plano, partida_id, profundidad
            )
            self._futuros[partida_id] = futuro
            return replace(self._progreso[partida_id])

    def estado_analisis(self, partida_id: int) -> ProgresoAnalisis:
        """Consulta el avance sin esperar al hilo de análisis."""
        with self._progreso_guarda:
            actual = self._progreso.get(partida_id)
            return replace(actual) if actual is not None else ProgresoAnalisis()

    def esperar_analisis(self, partida_id: int, timeout: float | None = None) -> ProgresoAnalisis:
        """Bloquea hasta que termine el análisis (lo usan las pruebas)."""
        with self._progreso_guarda:
            futuro = self._futuros.get(partida_id)
        if futuro is not None:
            futuro.result(timeout=timeout)
        return self.estado_analisis(partida_id)

    def _analizar_en_segundo_plano(self, partida_id: int, profundidad: int | None) -> None:
        try:
            # El lock por partida impide que la muevan mientras se analiza.
            with self._lock_de(partida_id):
                partida = self._storage.obtener_partida(partida_id)
                self._analizar_partida(partida, profundidad)
                self._storage.guardar_partida(partida)
            self._marcar(partida_id, EstadoAnalisis.TERMINADO)
        except Exception as exc:  # noqa: BLE001 - se reporta al usuario, no se oculta
            self._marcar(partida_id, EstadoAnalisis.ERROR, error=str(exc))

    def _analizar_partida(self, partida: Partida, profundidad: int | None) -> None:
        """Recorre la partida desde el inicio y completa evaluación y error."""
        tablero = partida.tablero_inicial
        turno = partida.turno_inicial
        fenes = {ejercicio.fen for ejercicio in self._storage.listar_ejercicios()}

        for jugada in partida.jugadas:
            clasificacion = self._clasificador.clasificar(
                tablero, jugada.movimiento, turno, profundidad
            )
            jugada.error = clasificacion.error

            despues = tablero.clonar()
            despues.aplicar(jugada.movimiento)
            jugada.evaluacion = self._motor.evaluar(despues, Color.BLANCO)
            if jugada.fen is None and self._a_fen is not None:
                jugada.fen = self._a_fen(despues, turno.contrario)

            if (
                clasificacion.tipo is TipoClasificacion.ERROR_GRAVE
                and clasificacion.mejor_jugada is not None
            ):
                self._crear_ejercicio(tablero, turno, clasificacion.mejor_jugada, fenes)

            tablero = despues
            turno = turno.contrario
            self._avanzar(partida.id)

    def _crear_ejercicio(
        self,
        tablero: Tablero,
        turno: Color,
        mejor_jugada: Movimiento,
        fenes: set[str],
    ) -> None:
        """Convierte un error grave en un ejercicio, sin duplicar posiciones."""
        if self._a_fen is None:
            raise ErrorDominio(
                "El controlador necesita un codificador de FEN para crear ejercicios."
            )
        fen = self._a_fen(tablero, turno)
        if fen in fenes:
            return
        ejercicio = Ejercicio(
            fen=fen,
            mejor_jugada=mejor_jugada,
            proxima_revision=self._hoy() + timedelta(days=1),
        )
        ejercicio.id = self._storage.guardar_ejercicio(ejercicio)
        fenes.add(fen)

    # ------------------------------------------------------------------
    # Entrenamiento
    # ------------------------------------------------------------------
    def pendientes(self, hoy: date | None = None) -> list[Ejercicio]:
        """Ejercicios que toca repasar (el mazo de hoy)."""
        return self._storage.listar_ejercicios_pendientes(hoy if hoy is not None else self._hoy())

    def responder(
        self,
        ejercicio_id: int,
        movimiento: Movimiento,
        hoy: date | None = None,
    ) -> tuple[bool, int, Ejercicio]:
        """Registra la respuesta a un ejercicio.

        Devuelve ``(acierto, intervalo_dias, ejercicio_actualizado)``. Acierta
        si el movimiento coincide con la mejor jugada guardada; una jugada
        ilegal es ``RespuestaInvalidaError`` (el ejercicio no toca o el
        movimiento no existe en esa posición).

        El usuario puede fallar jugando otra jugada legal: eso no es un error
        de entrada, es un fallo de entrenamiento y reprograma a 1 día.
        """
        fecha = hoy if hoy is not None else self._hoy()
        ejercicio = self._storage.obtener_ejercicio(ejercicio_id)

        if not ejercicio.toca_hoy(fecha):
            raise RespuestaInvalidaError("Este ejercicio no toca repasar hoy.")
        if self._de_fen is None:
            raise ErrorDominio(
                "El controlador necesita un decodificador de FEN para validar respuestas."
            )

        tablero = self._de_fen(ejercicio.fen)
        if not tablero.es_legal(movimiento):
            raise RespuestaInvalidaError(
                f"Jugada inválida para este ejercicio: {movimiento.notacion}."
            )

        acierto = self._es_la_mejor(ejercicio, movimiento)
        intervalo = Mazo([ejercicio]).responder(ejercicio, acierto, fecha)
        self._storage.guardar_ejercicio(ejercicio)
        return acierto, intervalo, ejercicio

    @staticmethod
    def _es_la_mejor(ejercicio: Ejercicio, movimiento: Movimiento) -> bool:
        esperado = ejercicio.mejor_jugada
        if (movimiento.origen, movimiento.destino) != (esperado.origen, esperado.destino):
            return False
        if esperado.promocion is not None:
            return movimiento.promocion is esperado.promocion
        return True

    # ------------------------------------------------------------------
    # Progreso y locks
    # ------------------------------------------------------------------
    def resumen_progreso(self) -> ResumenProgreso:
        """Estadísticas de progreso sobre todas las partidas guardadas.

        Carga las partidas del almacenamiento y delega el cálculo en
        ``progreso.calcular_resumen``. El controlador no analiza de nuevo: usa
        los errores que ya se guardaron al analizar.
        """
        return calcular_resumen(self._storage.listar_partidas())

    def _lock_de(self, partida_id: int) -> threading.Lock:
        """Lock por partida, creado bajo el lock global del diccionario."""
        with self._locks_guarda:
            lock = self._locks.get(partida_id)
            if lock is None:
                lock = threading.Lock()
                self._locks[partida_id] = lock
            return lock

    def _marcar(
        self,
        partida_id: int,
        estado: EstadoAnalisis,
        error: str | None = None,
    ) -> None:
        with self._progreso_guarda:
            progreso = self._progreso.get(partida_id, ProgresoAnalisis())
            progreso.estado = estado
            progreso.error = error
            self._progreso[partida_id] = progreso

    def _avanzar(self, partida_id: int) -> None:
        with self._progreso_guarda:
            progreso = self._progreso.get(partida_id)
            if progreso is not None:
                progreso.hechas += 1

    def _hoy(self) -> date:
        return self._reloj()

    def _fecha_hora(self) -> datetime:
        """Momento de creación usando el reloj inyectado para el día.

        ``reloj`` solo fija la fecha (es lo que necesitan las pruebas de
        repaso espaciado); la hora real se conserva para ordenar partidas del
        mismo día. Así ``crear_partida`` no ignora el reloj de las pruebas.
        """
        return datetime.combine(self._hoy(), datetime.now().time())

    def _fecha_de_creacion(self, fecha: datetime | date | None) -> datetime:
        """Normaliza la fecha de una partida nueva.

        ``None`` -> reloj inyectado + hora actual (comportamiento histórico).
        ``datetime`` -> se respeta tal cual (puede traer hora).
        ``date`` -> medianoche de ese día (lo que entrega el lector CSV).
        """
        if fecha is None:
            return self._fecha_hora()
        # ``datetime`` hereda de ``date``: hay que comprobarlo primero.
        if isinstance(fecha, datetime):
            return fecha
        if isinstance(fecha, date):
            return datetime.combine(fecha, datetime.min.time())
        raise EntradaInvalidaError(
            f"La fecha de la partida debe ser date o datetime, no {type(fecha).__name__}."
        )

"""Conversión entre las entidades de dominio y los modelos ORM.

Esta es la frontera de ``persistence``: fuera de aquí no se ven
``PartidaModelo``, ``JugadaModelo`` ni ``ErrorModelo``. El resto del programa
trabaja siempre con ``Partida``, ``Jugada`` y ``ErrorJugada``.

Decisiones:

- **La partida se guarda entera.** ``partida_a_modelo`` devuelve un agregado
  nuevo (los hijos no llevan ``id``); el almacenamiento decide si borra las
  filas viejas y las reinserta. Así una partida nunca queda a medias.
- **El FEN que falte se completa aquí.** ``Jugada.fen`` es responsabilidad de
  persistencia (lo dice la propia entidad); al guardar se reproduce la partida
  y se rellena el FEN de cada jugada que no lo traiga.
- **La posición inicial se obtiene con API pública.** Se clona la partida y se
  deshace hasta el principio; no se tocan atributos privados de ``Partida``.
- **Al cargar se reproduce la partida con ``Partida.mover``.** Eso reconstruye
  el tablero, el turno, los derechos de enroque y el contador de repeticiones.
  Después se restauran los metadatos del análisis (SAN, FEN, evaluación y
  error) y el estado final guardado (abandono, tablas por acuerdo, etc.).

Los mapeadores se usan dentro de una sesión de SQLAlchemy: ``modelo.jugadas``
es una relación perezosa y, si el modelo está separado de la sesión, hay que
cargarla antes.
"""

from __future__ import annotations

import copy
from datetime import date

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.jugada import ErrorJugada, Jugada, TipoClasificacion
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.partida import EstadoPartida, Partida
from app.business_logic.entidades.pieza import PIEZAS_PROMOCION, Pieza, clase_de_pieza
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import Tablero
from app.business_logic.errors import ErrorDominio
from app.persistence.fen_io import escribir_fen, leer_fen
from app.persistence.models import (
    AperturaModelo,
    EjercicioModelo,
    ErrorModelo,
    JugadaModelo,
    PartidaModelo,
)

__all__ = [
    "apertura_desde_modelo",
    "datos_de_apertura",
    "datos_de_ejercicio",
    "datos_de_partida",
    "ejercicio_a_modelo",
    "ejercicio_desde_modelo",
    "error_a_modelo",
    "error_desde_modelo",
    "jugadas_a_modelo",
    "partida_a_modelo",
    "partida_desde_modelo",
]


# ----------------------------------------------------------------------
# Dominio -> ORM
# ----------------------------------------------------------------------


def datos_de_apertura(apertura: Apertura) -> dict[str, object]:
    """Campos de la fila ``aperturas`` que no son la relación con el padre.

    El padre se enlaza en el repositorio porque hay que resolver el ECO a la
    fila real (el modelo usa un ``id`` entero y el dominio usa el ECO).
    """
    if not isinstance(apertura, Apertura):
        raise ErrorDominio("Se esperaba una Apertura para guardarla.")
    return {"eco": apertura.eco, "nombre": apertura.nombre}


def datos_de_partida(
    partida: Partida, *, apertura_id: int | None = None
) -> dict[str, object]:
    """Campos de la fila ``partidas``, sin tocar las jugadas.

    Se separa de ``partida_a_modelo`` para que una actualización pueda copiar
    los campos sobre el modelo que ya está en la sesión, sin crear un segundo
    ``PartidaModelo`` con el mismo ``id`` (SQLAlchemy lo vería como una fila
    nueva y chocaría con la existente).
    """
    if not isinstance(partida, Partida):
        raise ErrorDominio("Se esperaba una Partida para guardarla.")

    tablero_inicial, turno_inicial = _posicion_inicial(partida)
    _completar_fen(partida, tablero_inicial, turno_inicial)

    return {
        "fecha": partida.fecha,
        "resultado": partida.resultado,
        "estado": partida.estado.value,
        "ganador": partida.ganador.value if partida.ganador is not None else None,
        "fen_inicial": escribir_fen(tablero_inicial, turno_inicial),
        "apertura_id": apertura_id,
    }


def jugadas_a_modelo(partida: Partida) -> list[JugadaModelo]:
    """Convierte el historial completo, en orden, sin crear la fila de partida."""
    if not isinstance(partida, Partida):
        raise ErrorDominio("Se esperaba una Partida para guardarla.")
    return [
        jugada_a_modelo(jugada, orden=orden)
        for orden, jugada in enumerate(partida.jugadas)
    ]


def partida_a_modelo(partida: Partida, *, apertura_id: int | None = None) -> PartidaModelo:
    """Convierte una ``Partida`` completa en un agregado ORM nuevo.

    ``apertura_id`` es el id ya resuelto contra el catálogo ECO. Se acepta
    aparte para que el repositorio pueda reutilizar el mapper al insertar y al
    actualizar sin depender de una sesión abierta aquí.
    """
    datos = datos_de_partida(partida, apertura_id=apertura_id)
    modelo = PartidaModelo(id=partida.id, **datos)
    modelo.jugadas = jugadas_a_modelo(partida)
    return modelo


def jugada_a_modelo(jugada: Jugada, *, orden: int) -> JugadaModelo:
    """Convierte una ``Jugada`` en su fila ORM (sin ``partida_id`` todavía)."""
    if not isinstance(jugada, Jugada):
        raise ErrorDominio("Se esperaba una Jugada para guardarla.")
    if not isinstance(orden, int) or isinstance(orden, bool) or orden < 0:
        raise ErrorDominio("El orden de una jugada debe ser un entero >= 0.")

    promocion = jugada.movimiento.promocion
    return JugadaModelo(
        orden=orden,
        numero=jugada.numero,
        color=jugada.color.value,
        san=jugada.san,
        fen=jugada.fen,
        evaluacion=jugada.evaluacion,
        origen=jugada.movimiento.origen.notacion,
        destino=jugada.movimiento.destino.notacion,
        promocion=promocion.LETRA if promocion is not None else None,
        error=error_a_modelo(jugada.error),
    )


def error_a_modelo(error: ErrorJugada | None) -> ErrorModelo | None:
    """Convierte un ``ErrorJugada`` en su fila ORM, o ``None`` si no hay error."""
    if error is None:
        return None
    if not isinstance(error, ErrorJugada):
        raise ErrorDominio("Se esperaba un ErrorJugada o None.")
    return ErrorModelo(tipo=error.tipo.value, perdida=error.perdida)


def datos_de_ejercicio(ejercicio: Ejercicio) -> dict[str, object]:
    """Campos de la fila ``ejercicios``, sin incluir el ``id``.

    La mejor jugada se guarda en **notación de coordenadas** (``e2-e4``,
    ``e7-e8=Q``) y no en SAN: ``Ejercicio`` no guarda el tablero, así que no hay
    contexto para generar SAN ni para volver a parsearlo. La notación de
    coordenadas es completa y se reconstruye sin ambigüedad.
    """
    if not isinstance(ejercicio, Ejercicio):
        raise ErrorDominio("Se esperaba un Ejercicio para guardarlo.")
    if not isinstance(ejercicio.proxima_revision, date):
        raise ErrorDominio("El ejercicio necesita una fecha de próxima revisión.")

    return {
        "fen": ejercicio.fen,
        "mejor_jugada": ejercicio.mejor_jugada.notacion,
        "indice_intervalo": ejercicio.indice_intervalo,
        "proxima_revision": ejercicio.proxima_revision,
        "racha": ejercicio.racha,
    }


def ejercicio_a_modelo(ejercicio: Ejercicio) -> EjercicioModelo:
    """Convierte un ``Ejercicio`` en su fila ORM."""
    if not isinstance(ejercicio, Ejercicio):
        raise ErrorDominio("Se esperaba un Ejercicio para guardarlo.")
    return EjercicioModelo(id=ejercicio.id, **datos_de_ejercicio(ejercicio))


# ----------------------------------------------------------------------
# ORM -> Dominio
# ----------------------------------------------------------------------


def apertura_desde_modelo(modelo: AperturaModelo) -> Apertura:
    """Reconstruye una ``Apertura``; el padre se expresa como ECO."""
    if not isinstance(modelo, AperturaModelo):
        raise ErrorDominio("Se esperaba una AperturaModelo para cargarla.")

    padre = modelo.padre
    try:
        return Apertura(
            eco=modelo.eco,
            nombre=modelo.nombre,
            padre_id=padre.eco if padre is not None else None,
        )
    except (ErrorDominio, TypeError, ValueError) as exc:
        raise ErrorDominio(
            f"Apertura inválida en la base ({modelo.eco!r}): {exc}"
        ) from exc


def partida_desde_modelo(modelo: PartidaModelo) -> Partida:
    """Reconstruye una ``Partida`` de dominio a partir de su agregado ORM."""
    if not isinstance(modelo, PartidaModelo):
        raise ErrorDominio("Se esperaba una PartidaModelo para cargarla.")

    tablero_inicial, turno_inicial = _tablero_inicial_desde_modelo(modelo)
    partida = Partida(
        tablero=tablero_inicial,
        turno=turno_inicial,
        fecha=modelo.fecha,
        partida_id=modelo.id,
        apertura=(
            apertura_desde_modelo(modelo.apertura)
            if modelo.apertura is not None
            else None
        ),
    )

    for fila in sorted(modelo.jugadas, key=lambda jugada: jugada.orden):
        _reproducir_jugada(partida, fila)

    _restaurar_estado(partida, modelo)
    return partida


def error_desde_modelo(modelo: ErrorModelo) -> ErrorJugada:
    """Convierte una fila de error en ``ErrorJugada``, validando el contenido."""
    if not isinstance(modelo, ErrorModelo):
        raise ErrorDominio("Se esperaba un ErrorModelo para cargarlo.")

    try:
        tipo = TipoClasificacion(modelo.tipo)
    except ValueError as exc:
        raise ErrorDominio(f"Tipo de error desconocido en la base: {modelo.tipo!r}.") from exc

    try:
        return ErrorJugada(tipo=tipo, perdida=modelo.perdida)
    except ErrorDominio as exc:
        raise ErrorDominio(
            f"Error inválido en la base para la jugada {modelo.jugada_id}: {exc}"
        ) from exc


def ejercicio_desde_modelo(modelo: EjercicioModelo) -> Ejercicio:
    """Reconstruye un ``Ejercicio`` validando lo que viene de la base."""
    if not isinstance(modelo, EjercicioModelo):
        raise ErrorDominio("Se esperaba un EjercicioModelo para cargarlo.")

    try:
        mejor_jugada = _movimiento_desde_notacion(modelo.mejor_jugada)
    except ErrorDominio as exc:
        raise ErrorDominio(
            f"Mejor jugada inválida en el ejercicio {modelo.id}: {exc}"
        ) from exc

    try:
        return Ejercicio(
            fen=modelo.fen,
            mejor_jugada=mejor_jugada,
            indice_intervalo=modelo.indice_intervalo,
            proxima_revision=modelo.proxima_revision,
            racha=modelo.racha,
            id=modelo.id,
        )
    except (ErrorDominio, TypeError, ValueError) as exc:
        # Un ``NULL`` en indice_intervalo/racha (possible con SQL crudo) llega
        # hasta __post_init__ como TypeError. No debe salir de persistence como
        # TypeError: es un dato corrupto en la base.
        raise ErrorDominio(
            f"Ejercicio inválido en la base (id {modelo.id}): {exc}"
        ) from exc


# ----------------------------------------------------------------------
# Utilidades internas
# ----------------------------------------------------------------------


def _movimiento_desde_notacion(texto: str) -> Movimiento:
    """Parsea la notación de coordenadas guardada en ``ejercicios``.

    Acepta exactamente ``origen-destino`` con promoción opcional
    (``e2-e4``, ``e7-e8=Q``). Cualquier otra forma es un dato corrupto en la
    base, no una entrada del usuario, y se reporta como ``ErrorDominio``.
    """
    if not isinstance(texto, str):
        raise ErrorDominio("La mejor jugada guardada no es texto.")

    partes = texto.strip().split("-")
    if len(partes) != 2:
        raise ErrorDominio(
            f"Formato de movimiento inválido: {texto!r}. Esperado 'e2-e4'."
        )
    origen_texto, destino_texto = partes

    promocion_texto: str | None = None
    if "=" in destino_texto:
        destino_texto, promocion_texto = destino_texto.split("=", 1)

    try:
        origen = Posicion.desde_notacion(origen_texto)
        destino = Posicion.desde_notacion(destino_texto)
    except ErrorDominio as exc:
        raise ErrorDominio(f"Casilla inválida en {texto!r}: {exc}") from exc

    promocion = None
    if promocion_texto is not None:
        try:
            promocion = clase_de_pieza(promocion_texto)
        except ErrorDominio as exc:
            raise ErrorDominio(
                f"Promoción inválida en {texto!r}: {exc}"
            ) from exc
        if promocion not in PIEZAS_PROMOCION:
            raise ErrorDominio(f"Promoción inválida en {texto!r}.")

    try:
        return Movimiento(origen, destino, promocion)
    except ErrorDominio as exc:
        raise ErrorDominio(f"Movimiento inválido en {texto!r}: {exc}") from exc


def _posicion_inicial(partida: Partida) -> tuple[Tablero, Color]:
    """Obtiene el tablero y turno iniciales deshaciendo una copia de la partida.

    Se usa una copia para no alterar la partida que el usuario está viendo. Es
    O(n²) en el número de jugadas, pero una partida de entrenamiento tiene
    decenas de jugadas y solo se paga al guardar.
    """
    copia = copy.deepcopy(partida)
    while copia.jugadas:
        copia.deshacer()
    return copia.tablero, copia.turno


def _completar_fen(partida: Partida, tablero_inicial: Tablero, turno_inicial: Color) -> None:
    """Rellena ``Jugada.fen`` para las jugadas que no lo traigan.

    Se reproduce la partida desde la posición inicial. El FEN guardado es el de
    la posición **después** de la jugada, con el turno del rival, que es lo que
    espera el historial y la exportación.
    """
    tablero = tablero_inicial.clonar()
    turno = turno_inicial
    for jugada in partida.jugadas:
        tablero.aplicar(jugada.movimiento)
        turno = turno.contrario
        if jugada.fen is None:
            jugada.fen = escribir_fen(tablero, turno)


def _tablero_inicial_desde_modelo(modelo: PartidaModelo) -> tuple[Tablero, Color]:
    """Lee el FEN inicial; si la fila es antigua y no lo tiene, usa el estándar."""
    if modelo.fen_inicial:
        try:
            return leer_fen(modelo.fen_inicial)
        except ErrorDominio as exc:
            # Un FEN corrupto en la base no es culpa del usuario: se envuelve
            # como error de almacenamiento, no como ``FenInvalidoError`` (400).
            raise ErrorDominio(
                f"FEN inicial inválido en la partida {modelo.id}: {exc}"
            ) from exc
    return Tablero.posicion_inicial(), Color.BLANCO


def _reproducir_jugada(partida: Partida, fila: JugadaModelo) -> None:
    """Aplica una jugada guardada y le devuelve sus metadatos de análisis."""
    color_guardado = _color_guardado(fila.color, fila)
    promocion = _promocion_desde_texto(fila.promocion, fila)

    try:
        jugada = partida.mover(fila.origen, fila.destino, promocion)
    except ErrorDominio as exc:
        raise ErrorDominio(
            f"No se pudo reconstruir la jugada {fila.orden} "
            f"({fila.origen}-{fila.destino}): {exc}"
        ) from exc

    if jugada.color is not color_guardado:
        raise ErrorDominio(
            f"La jugada {fila.orden} está guardada como {color_guardado.value}, "
            f"pero en la partida mueve {jugada.color.value}."
        )

    # ``mover`` calcula número y SAN; se restauran los valores guardados porque
    # son los que se muestran y pueden venir de una partida que empezó en una
    # posición personalizada.
    jugada.numero = fila.numero
    jugada.san = fila.san
    jugada.fen = fila.fen
    jugada.evaluacion = fila.evaluacion
    jugada.error = error_desde_modelo(fila.error) if fila.error is not None else None


def _color_guardado(texto: str, fila: JugadaModelo) -> Color:
    try:
        return Color.desde_texto(texto)
    except ErrorDominio as exc:
        raise ErrorDominio(
            f"Color inválido en la jugada {fila.orden}: {texto!r}."
        ) from exc


def _promocion_desde_texto(
    texto: str | None, fila: JugadaModelo
) -> type[Pieza] | None:
    """Convierte la letra guardada (``Q``) en la clase de pieza (``Dama``)."""
    if not texto:
        return None
    try:
        clase = clase_de_pieza(texto)
    except ErrorDominio as exc:
        raise ErrorDominio(
            f"Promoción inválida en la jugada {fila.orden}: {texto!r}."
        ) from exc
    if clase not in PIEZAS_PROMOCION:
        raise ErrorDominio(
            f"Promoción inválida en la jugada {fila.orden}: {texto!r}."
        )
    return clase


def _restaurar_estado(partida: Partida, modelo: PartidaModelo) -> None:
    """Restaura el estado final guardado, que no siempre se deduce del tablero.

    Un abandono o unas tablas por acuerdo no dejan rastro en la posición. Si el
    estado guardado es ``EN_CURSO`` se respeta lo que haya deducido la propia
    partida al reproducir las jugadas (así un mate no se pierde por un dato
    viejo).
    """
    try:
        estado = EstadoPartida(modelo.estado)
    except ValueError as exc:
        raise ErrorDominio(f"Estado de partida desconocido: {modelo.estado!r}.") from exc

    if estado is EstadoPartida.EN_CURSO:
        return

    ganador = _ganador_desde_modelo(modelo.ganador)
    if estado in (EstadoPartida.JAQUE_MATE, EstadoPartida.ABANDONO) and ganador is None:
        raise ErrorDominio(
            f"La partida {modelo.id} está en {estado.value} pero no tiene ganador."
        )
    if estado in (EstadoPartida.AHOGADO, EstadoPartida.TABLAS) and ganador is not None:
        raise ErrorDominio(
            f"La partida {modelo.id} está en {estado.value} y no puede tener ganador."
        )

    partida.estado = estado
    partida.ganador = ganador


def _ganador_desde_modelo(texto: str | None) -> Color | None:
    if texto is None:
        return None
    try:
        return Color(texto)
    except ValueError as exc:
        raise ErrorDominio(f"Ganador desconocido en la base: {texto!r}.") from exc

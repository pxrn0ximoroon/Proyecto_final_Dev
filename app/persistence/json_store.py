"""Almacenamiento JSON que implementa el puerto ``BaseStorage``.

Es el adaptador portable para pruebas y exportaciones: un solo archivo con
partidas y ejercicios, sin servidor de base de datos. Respeta el mismo contrato
que ``MemoriaStorage`` y ``SQLiteStorage`` (*upsert*, ids propios, copias
frescas, orden de listados y errores de dominio), pero sobrevive al reinicio.

El formato es propiedad de ``persistence``. Las entidades se reconstruyen
reproduciendo las jugadas desde el FEN inicial con ``Partida.mover``; el SAN y
los datos del análisis se restauran después, igual que hace el mapper SQLite.
Una fila corrupta se traduce a ``ErrorDominio`` para que no salga un
``KeyError`` o un ``ValueError`` de ``json`` hacia la interfaz.
"""

from __future__ import annotations

import json
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.jugada import ErrorJugada, TipoClasificacion
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.partida import EstadoPartida, Partida
from app.business_logic.entidades.pieza import PIEZAS_PROMOCION, clase_de_pieza
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import ErrorDominio, NoEncontradoError
from app.business_logic.ports import BaseStorage
from app.persistence.aperturas import CATALOGO_INICIAL
from app.persistence.fen_io import leer_fen
from app.persistence.mappers import datos_de_ejercicio, datos_de_partida

__all__ = ["JsonStorage"]

VERSION = 1


class JsonStorage(BaseStorage):
    """``BaseStorage`` sobre un archivo JSON atómico."""

    def __init__(self, ruta: str | Path) -> None:
        self._ruta = Path(ruta).expanduser()
        # El controlador analiza en un hilo aparte; el candado evita que una
        # lectura recorra el diccionario mientras otra la modifica o escribe.
        self._lock = threading.RLock()
        self._datos = self._leer()
        self._sembrar_aperturas()

    # ------------------------------------------------------------------
    # Archivo
    # ------------------------------------------------------------------
    def _leer(self) -> dict[str, Any]:
        if not self._ruta.exists():
            return {
                "version": VERSION,
                "siguiente_partida": 1,
                "siguiente_ejercicio": 1,
                "partidas": {},
                "ejercicios": {},
                "aperturas": {},
            }
        try:
            datos = json.loads(self._ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ErrorDominio(f"No se pudo leer el almacenamiento JSON: {exc}") from exc

        requeridos = {
            "version",
            "siguiente_partida",
            "siguiente_ejercicio",
            "partidas",
            "ejercicios",
        }
        if not isinstance(datos, dict) or not requeridos <= set(datos):
            raise ErrorDominio("El archivo JSON no tiene la estructura de ChessLab.")
        if not isinstance(datos["partidas"], dict) or not isinstance(
            datos["ejercicios"], dict
        ):
            raise ErrorDominio("Las colecciones del JSON deben ser objetos.")
        # Compatibilidad con archivos anteriores a la persistencia de
        # aperturas: se añade la colección sin reescribir el archivo.
        if "aperturas" not in datos:
            datos["aperturas"] = {}
        if not isinstance(datos["aperturas"], dict):
            raise ErrorDominio("La colección de aperturas debe ser un objeto.")
        return datos

    def _escribir(self) -> None:
        self._ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = self._ruta.with_name(self._ruta.name + ".tmp")
        try:
            temporal.write_text(
                json.dumps(self._datos, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporal.replace(self._ruta)
        except OSError as exc:
            raise ErrorDominio(f"No se pudo guardar el almacenamiento JSON: {exc}") from exc

    def _sembrar_aperturas(self) -> None:
        """Añade al catálogo las aperturas semilla que falten.

        Se hace en memoria y no se escribe el archivo: igual que el resto del
        adaptador, el JSON solo se crea en el primer guardado real.
        """
        aperturas = self._datos["aperturas"]
        for apertura in CATALOGO_INICIAL:
            aperturas.setdefault(apertura.eco, _apertura_a_dict(apertura))

    # ------------------------------------------------------------------
    # Partidas
    # ------------------------------------------------------------------
    def guardar_partida(self, partida: Partida) -> int:
        with self._lock:
            if partida.id is None:
                partida.id = int(self._datos["siguiente_partida"])
                self._datos["siguiente_partida"] = partida.id + 1
            elif str(partida.id) not in self._datos["partidas"]:
                raise NoEncontradoError(
                    f"No existe la partida {partida.id}; no se puede actualizar."
                )
            self._datos["partidas"][str(partida.id)] = _partida_a_dict(partida)
            self._escribir()
            return partida.id

    def obtener_partida(self, partida_id: int) -> Partida:
        with self._lock:
            fila = self._datos["partidas"].get(str(partida_id))
            if fila is None:
                raise NoEncontradoError(f"No existe la partida {partida_id}.")
            return _partida_desde_dict(fila, self._datos["aperturas"])

    def listar_partidas(self) -> list[Partida]:
        with self._lock:
            partidas = [
                _partida_desde_dict(fila, self._datos["aperturas"])
                for fila in self._datos["partidas"].values()
            ]
        partidas.sort(
            key=lambda partida: (partida.fecha, partida.id or 0), reverse=True
        )
        return partidas

    def eliminar_partida(self, partida_id: int) -> bool:
        with self._lock:
            if self._datos["partidas"].pop(str(partida_id), None) is None:
                return False
            self._escribir()
            return True

    # ------------------------------------------------------------------
    # Ejercicios
    # ------------------------------------------------------------------
    def guardar_ejercicio(self, ejercicio: Ejercicio) -> int:
        datos_de_ejercicio(ejercicio)
        with self._lock:
            if ejercicio.id is None:
                ejercicio.id = int(self._datos["siguiente_ejercicio"])
                self._datos["siguiente_ejercicio"] = ejercicio.id + 1
            elif str(ejercicio.id) not in self._datos["ejercicios"]:
                raise NoEncontradoError(
                    f"No existe el ejercicio {ejercicio.id}; no se puede actualizar."
                )
            self._datos["ejercicios"][str(ejercicio.id)] = _ejercicio_a_dict(
                ejercicio
            )
            self._escribir()
            return ejercicio.id

    def obtener_ejercicio(self, ejercicio_id: int) -> Ejercicio:
        with self._lock:
            fila = self._datos["ejercicios"].get(str(ejercicio_id))
            if fila is None:
                raise NoEncontradoError(f"No existe el ejercicio {ejercicio_id}.")
            return _ejercicio_desde_dict(fila)

    def listar_ejercicios(self) -> list[Ejercicio]:
        with self._lock:
            return [
                _ejercicio_desde_dict(fila)
                for fila in self._datos["ejercicios"].values()
            ]

    def listar_ejercicios_pendientes(self, hasta: date) -> list[Ejercicio]:
        if not isinstance(hasta, date):
            raise ErrorDominio("La fecha de consulta debe ser un date.")
        pendientes = [
            ejercicio
            for ejercicio in self.listar_ejercicios()
            if ejercicio.toca_hoy(hasta)
        ]
        pendientes.sort(
            key=lambda ejercicio: (
                ejercicio.proxima_revision,
                ejercicio.indice_intervalo,
                ejercicio.id or 0,
            )
        )
        return pendientes

    # ------------------------------------------------------------------
    # Aperturas (catálogo ECO)
    # ------------------------------------------------------------------
    def listar_aperturas(self) -> list[Apertura]:
        with self._lock:
            return [
                _apertura_desde_dict(datos)
                for _, datos in sorted(self._datos["aperturas"].items())
            ]

    def obtener_apertura(self, eco: str) -> Apertura | None:
        if not isinstance(eco, str) or not eco.strip():
            return None
        with self._lock:
            datos = self._datos["aperturas"].get(eco.strip().upper())
            if datos is None:
                return None
            return _apertura_desde_dict(datos)


# ----------------------------------------------------------------------
# Serialización de partidas
# ----------------------------------------------------------------------
def _partida_a_dict(partida: Partida) -> dict[str, Any]:
    datos = datos_de_partida(partida)
    return {
        "id": partida.id,
        "fecha": datos["fecha"].isoformat(),
        "resultado": datos["resultado"],
        "estado": datos["estado"],
        "ganador": datos["ganador"],
        "fen_inicial": datos["fen_inicial"],
        "apertura": partida.apertura.eco if partida.apertura is not None else None,
        "jugadas": [_jugada_a_dict(jugada) for jugada in partida.jugadas],
    }


def _jugada_a_dict(jugada) -> dict[str, Any]:
    error = None
    if jugada.error is not None:
        error = {"tipo": jugada.error.tipo.value, "perdida": jugada.error.perdida}
    return {
        "numero": jugada.numero,
        "color": jugada.color.value,
        "origen": jugada.movimiento.origen.notacion,
        "destino": jugada.movimiento.destino.notacion,
        "promocion": (
            jugada.movimiento.promocion.LETRA
            if jugada.movimiento.promocion is not None
            else None
        ),
        "san": jugada.san,
        "fen": jugada.fen,
        "evaluacion": jugada.evaluacion,
        "error": error,
    }


def _partida_desde_dict(
    fila: dict[str, Any], aperturas: dict[str, Any]
) -> Partida:
    try:
        fecha = datetime.fromisoformat(fila["fecha"])
        tablero, turno = leer_fen(fila["fen_inicial"])
        eco = fila.get("apertura")
        apertura = None
        if eco is not None:
            datos = aperturas.get(str(eco))
            if datos is None:
                raise ErrorDominio(
                    f"La partida apunta a una apertura desconocida ({eco})."
                )
            apertura = _apertura_desde_dict(datos)
        partida = Partida(
            tablero=tablero,
            turno=turno,
            fecha=fecha,
            partida_id=int(fila["id"]),
            apertura=apertura,
        )
        for jugada_fila in fila["jugadas"]:
            _reproducir_jugada(partida, jugada_fila)
        _restaurar_estado(partida, fila)
    except (ErrorDominio, KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ErrorDominio(f"Partida corrupta en el almacenamiento JSON: {exc}") from exc
    return partida


def _reproducir_jugada(partida: Partida, fila: dict[str, Any]) -> None:
    color = Color.desde_texto(fila["color"])
    promocion = None
    if fila["promocion"]:
        clase = clase_de_pieza(fila["promocion"])
        if clase not in PIEZAS_PROMOCION:
            raise ErrorDominio(f"Promoción inválida: {fila['promocion']!r}.")
        promocion = clase

    jugada = partida.mover(fila["origen"], fila["destino"], promocion)
    if jugada.color is not color:
        raise ErrorDominio(
            f"La jugada {fila['numero']} está guardada como {color.value} "
            f"pero mueve {jugada.color.value}."
        )

    jugada.numero = int(fila["numero"])
    jugada.san = fila["san"]
    jugada.fen = fila["fen"]
    jugada.evaluacion = fila["evaluacion"]
    if fila["error"] is not None:
        jugada.error = ErrorJugada(
            tipo=TipoClasificacion(fila["error"]["tipo"]),
            perdida=int(fila["error"]["perdida"]),
        )


def _restaurar_estado(partida: Partida, fila: dict[str, Any]) -> None:
    estado = EstadoPartida(fila["estado"])
    if estado is EstadoPartida.EN_CURSO:
        return
    ganador = None
    if fila["ganador"] is not None:
        ganador = Color(fila["ganador"])
    if estado in (EstadoPartida.JAQUE_MATE, EstadoPartida.ABANDONO) and ganador is None:
        raise ErrorDominio(f"La partida está en {estado.value} pero no tiene ganador.")
    if estado in (EstadoPartida.AHOGADO, EstadoPartida.TABLAS) and ganador is not None:
        raise ErrorDominio(f"La partida está en {estado.value} y no puede tener ganador.")
    partida.estado = estado
    partida.ganador = ganador


# ----------------------------------------------------------------------
# Serialización de aperturas
# ----------------------------------------------------------------------
def _apertura_a_dict(apertura: Apertura) -> dict[str, Any]:
    return {
        "eco": apertura.eco,
        "nombre": apertura.nombre,
        "padre_id": apertura.padre_id,
    }


def _apertura_desde_dict(fila: dict[str, Any]) -> Apertura:
    try:
        return Apertura(
            eco=fila["eco"],
            nombre=fila["nombre"],
            padre_id=fila.get("padre_id"),
        )
    except (ErrorDominio, KeyError, TypeError, ValueError) as exc:
        raise ErrorDominio(f"Apertura corrupta en el almacenamiento JSON: {exc}") from exc


# ----------------------------------------------------------------------
# Serialización de ejercicios
# ----------------------------------------------------------------------
def _ejercicio_a_dict(ejercicio: Ejercicio) -> dict[str, Any]:
    datos = datos_de_ejercicio(ejercicio)
    return {
        "id": ejercicio.id,
        "fen": datos["fen"],
        "mejor_jugada": datos["mejor_jugada"],
        "indice_intervalo": datos["indice_intervalo"],
        "proxima_revision": datos["proxima_revision"].isoformat(),
        "racha": datos["racha"],
    }


def _ejercicio_desde_dict(fila: dict[str, Any]) -> Ejercicio:
    try:
        return Ejercicio(
            fen=fila["fen"],
            mejor_jugada=_movimiento_desde_notacion(fila["mejor_jugada"]),
            indice_intervalo=int(fila["indice_intervalo"]),
            proxima_revision=date.fromisoformat(fila["proxima_revision"]),
            racha=int(fila["racha"]),
            id=int(fila["id"]),
        )
    except (ErrorDominio, KeyError, TypeError, ValueError) as exc:
        raise ErrorDominio(f"Ejercicio corrupto en el almacenamiento JSON: {exc}") from exc


def _movimiento_desde_notacion(texto: str) -> Movimiento:
    partes = texto.split("-")
    if len(partes) != 2:
        raise ErrorDominio(f"Movimiento inválido: {texto!r}.")
    origen_texto, destino_texto = partes
    promocion_texto = None
    if "=" in destino_texto:
        destino_texto, promocion_texto = destino_texto.split("=", 1)
    origen = Posicion.desde_notacion(origen_texto)
    destino = Posicion.desde_notacion(destino_texto)
    promocion = None
    if promocion_texto:
        clase = clase_de_pieza(promocion_texto)
        if clase not in PIEZAS_PROMOCION:
            raise ErrorDominio(f"Promoción inválida: {promocion_texto!r}.")
        promocion = clase
    return Movimiento(origen, destino, promocion)

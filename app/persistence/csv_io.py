"""Lectura del CSV de importación de partidas.

Esquema **propuesto** por esta capa, pendiente de validación del contrato con
Andrés. Se deja implementado y probado para no frenar el trabajo: si el equipo
decide otra cabecera, solo cambia este adaptador.

Una fila equivale a una jugada. Las filas se agrupan por ``partida`` y se
ordenan por ``orden``:

```csv
partida,orden,fecha,fen,origen,destino,promocion
amistoso-1,1,2026-11-30,rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1,e2,e4,
amistoso-1,2,,rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1,e7,e5,
```

- ``partida``: clave del agrupador; una misma clave crea una sola partida.
- ``orden``: entero positivo, único dentro de la partida.
- ``fecha``: ISO ``AAAA-MM-DD``; si se deja vacía se usa hoy.
- ``fen``: posición inicial; debe ser la misma en todas las filas del grupo.
- ``origen``/``destino``: notación de casilla.
- ``promocion``: vacía o ``Q``/``R``/``B``/``N``.

El adaptador **no juega**: valida el archivo y devuelve datos. La interfaz
recrea cada partida con ``PartidaController.crear_partida`` + ``mover`` para
que las reglas sigan viviendo en ``business_logic``.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date

from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import CsvInvalidoError, ErrorDominio
from app.persistence.fen_io import leer_fen

__all__ = ["MovimientoImportado", "PartidaImportada", "leer_partidas_csv"]

CABECERAS = ("partida", "orden", "fecha", "fen", "origen", "destino", "promocion")
PROMOCIONES = {"Q", "R", "B", "N"}


@dataclass(frozen=True, slots=True)
class MovimientoImportado:
    """Jugada en notación de coordenadas, lista para ``controller.mover``."""

    origen: str
    destino: str
    promocion: str | None = None

    @property
    def notacion(self) -> str:
        texto = f"{self.origen}-{self.destino}"
        return f"{texto}={self.promocion}" if self.promocion else texto


@dataclass(frozen=True, slots=True)
class PartidaImportada:
    """Partida reconstruible a partir de un FEN inicial y una lista de jugadas."""

    clave: str
    fecha: date
    fen: str
    movimientos: tuple[MovimientoImportado, ...]


def leer_partidas_csv(
    texto: str,
    *,
    hoy: date | None = None,
) -> list[PartidaImportada]:
    """Valida el CSV y devuelve las partidas en orden de aparición.

    ``hoy`` permite inyectar la fecha que se usa cuando una fila deja la
    columna ``fecha`` vacía. Sin él se toma ``date.today()``, lo que hace que
    una prueba que compare contra una fecha fija dependa del día en que corre.
    """
    if not isinstance(texto, str):
        raise CsvInvalidoError("El contenido del CSV debe ser texto.")
    if hoy is not None and not isinstance(hoy, date):
        raise CsvInvalidoError("'hoy' debe ser una fecha.")

    try:
        lector = csv.DictReader(io.StringIO(texto.lstrip("\ufeff")))
        if lector.fieldnames is None:
            raise CsvInvalidoError("El CSV está vacío.")
        cabeceras = [campo.strip() for campo in lector.fieldnames]
        if sorted(cabeceras) != sorted(CABECERAS):
            raise CsvInvalidoError(
                "Cabeceras incorrectas. Se esperan: " + ",".join(CABECERAS) + "."
            )
        # ``DictReader`` usa los nombres originales como claves; se normalizan
        # para que una cabecera con espacios no pase la validación y luego
        # reviente con ``KeyError`` al leer la primera fila.
        lector.fieldnames = cabeceras

        grupos: dict[str, dict[str, object]] = {}
        orden_de_entrada: list[str] = []

        for numero_fila, fila in enumerate(lector, start=2):
            if None in fila:
                raise CsvInvalidoError(f"Fila {numero_fila}: hay columnas de más.")
            valores = {
                campo: (fila[campo] or "").strip()
                for campo in CABECERAS
            }

            clave = valores["partida"]
            if not clave:
                raise CsvInvalidoError(f"Fila {numero_fila}: falta la clave 'partida'.")

            try:
                orden = int(valores["orden"])
            except ValueError as exc:
                raise CsvInvalidoError(
                    f"Fila {numero_fila}: 'orden' debe ser un entero."
                ) from exc
            if orden < 1:
                raise CsvInvalidoError(f"Fila {numero_fila}: 'orden' debe ser >= 1.")

            fecha = _leer_fecha(valores["fecha"], numero_fila, hoy)
            fen = valores["fen"]
            _validar_fen(fen, numero_fila)
            origen = _leer_casilla(valores["origen"], "origen", numero_fila)
            destino = _leer_casilla(valores["destino"], "destino", numero_fila)
            promocion = _leer_promocion(valores["promocion"], numero_fila)

            if clave not in grupos:
                grupos[clave] = {
                    "fecha": fecha,
                    "fen": fen,
                    "movimientos": {},
                }
                orden_de_entrada.append(clave)
            grupo = grupos[clave]
            if grupo["fen"] != fen:
                raise CsvInvalidoError(
                    f"Fila {numero_fila}: la partida {clave!r} cambia de FEN inicial."
                )
            movimientos = grupo["movimientos"]
            assert isinstance(movimientos, dict)
            if orden in movimientos:
                raise CsvInvalidoError(
                    f"Fila {numero_fila}: el orden {orden} ya existe en {clave!r}."
                )
            movimientos[orden] = MovimientoImportado(origen, destino, promocion)

        if not orden_de_entrada:
            raise CsvInvalidoError("El CSV no tiene filas de jugadas.")

        resultado: list[PartidaImportada] = []
        for clave in orden_de_entrada:
            grupo = grupos[clave]
            movimientos = grupo["movimientos"]
            assert isinstance(movimientos, dict)
            resultado.append(
                PartidaImportada(
                    clave=clave,
                    fecha=grupo["fecha"],  # type: ignore[arg-type]
                    fen=grupo["fen"],  # type: ignore[arg-type]
                    movimientos=tuple(
                        movimientos[orden] for orden in sorted(movimientos)
                    ),
                )
            )
        return resultado
    except CsvInvalidoError:
        raise
    except ErrorDominio as exc:
        raise CsvInvalidoError(str(exc)) from exc


def _leer_fecha(texto: str, numero_fila: int, hoy: date | None = None) -> date:
    if not texto:
        return hoy if hoy is not None else date.today()
    try:
        return date.fromisoformat(texto)
    except ValueError as exc:
        raise CsvInvalidoError(
            f"Fila {numero_fila}: 'fecha' debe estar en formato AAAA-MM-DD."
        ) from exc


def _validar_fen(texto: str, numero_fila: int) -> None:
    if not texto:
        raise CsvInvalidoError(f"Fila {numero_fila}: falta el FEN inicial.")
    try:
        leer_fen(texto)
    except ErrorDominio as exc:
        raise CsvInvalidoError(f"Fila {numero_fila}: FEN inválido: {exc}") from exc


def _leer_casilla(texto: str, nombre: str, numero_fila: int) -> str:
    try:
        return Posicion.desde_notacion(texto).notacion
    except ErrorDominio as exc:
        raise CsvInvalidoError(
            f"Fila {numero_fila}: casilla de {nombre} inválida: {texto!r}."
        ) from exc


def _leer_promocion(texto: str, numero_fila: int) -> str | None:
    if not texto:
        return None
    letra = texto.upper()
    if letra not in PROMOCIONES:
        raise CsvInvalidoError(
            f"Fila {numero_fila}: 'promocion' debe ser Q, R, B o N."
        )
    return letra

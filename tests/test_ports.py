"""Pruebas del contrato de almacenamiento (``app/business_logic/ports.py``).

No hay base de datos ni archivos: se usa un almacenamiento falso en memoria
(FakeStorage). Esa es justamente la ventaja del puerto: la lógica se prueba sin
depender de la capa de Alejandro.

Se comprueba:
- que ``BaseStorage`` no se pueda instanciar y que una subclase incompleta
  tampoco (falla al construirla, no al usarla);
- que la lista de métodos abstractos sea la acordada (si alguien la cambia sin
  revisión, esta prueba avisa);
- que un almacenamiento completo se comporte como el contrato describe
  (upsert de ids, ``NoEncontradoError`` y filtro de ejercicios pendientes).
"""

from dataclasses import dataclass, field
from datetime import date

import pytest

from app.business_logic.errors import NoEncontradoError
from app.business_logic.ports import BaseStorage

# Métodos que componen el contrato v0.1. Cambiar esta lista es cambiar un
# contrato: requiere PR revisado por Alejandro.
METODOS_DEL_CONTRATO = {
    "guardar_partida",
    "obtener_partida",
    "listar_partidas",
    "eliminar_partida",
    "guardar_ejercicio",
    "obtener_ejercicio",
    "listar_ejercicios",
    "listar_ejercicios_pendientes",
    "listar_aperturas",
    "obtener_apertura",
}


# ----------------------------------------------------------------------
# Dobles de prueba: objetos mínimos con los campos que el contrato menciona.
# ----------------------------------------------------------------------


@dataclass
class PartidaFalsa:
    id: int | None = None


@dataclass
class EjercicioFalso:
    id: int | None = None
    proxima_revision: date = field(default_factory=date.today)


@dataclass
class AperturaFalsa:
    eco: str


class AlmacenamientoEnMemoria(BaseStorage):
    """FakeStorage: implementa el contrato con diccionarios en memoria."""

    def __init__(self) -> None:
        self._partidas: dict[int, PartidaFalsa] = {}
        self._ejercicios: dict[int, EjercicioFalso] = {}
        self._aperturas: dict[str, AperturaFalsa] = {}
        self._siguiente_partida = 1
        self._siguiente_ejercicio = 1

    # Partidas ---------------------------------------------------------

    def guardar_partida(self, partida: PartidaFalsa) -> int:
        if partida.id is None:
            partida.id = self._siguiente_partida
            self._siguiente_partida += 1
        self._partidas[partida.id] = partida
        return partida.id

    def obtener_partida(self, partida_id: int) -> PartidaFalsa:
        if partida_id not in self._partidas:
            raise NoEncontradoError(f"No existe la partida {partida_id}")
        return self._partidas[partida_id]

    def listar_partidas(self) -> list[PartidaFalsa]:
        return list(self._partidas.values())

    def eliminar_partida(self, partida_id: int) -> bool:
        return self._partidas.pop(partida_id, None) is not None

    # Ejercicios -------------------------------------------------------

    def guardar_ejercicio(self, ejercicio: EjercicioFalso) -> int:
        if ejercicio.id is None:
            ejercicio.id = self._siguiente_ejercicio
            self._siguiente_ejercicio += 1
        self._ejercicios[ejercicio.id] = ejercicio
        return ejercicio.id

    def obtener_ejercicio(self, ejercicio_id: int) -> EjercicioFalso:
        if ejercicio_id not in self._ejercicios:
            raise NoEncontradoError(f"No existe el ejercicio {ejercicio_id}")
        return self._ejercicios[ejercicio_id]

    def listar_ejercicios(self) -> list[EjercicioFalso]:
        return list(self._ejercicios.values())

    def listar_ejercicios_pendientes(self, hasta: date) -> list[EjercicioFalso]:
        pendientes = [e for e in self._ejercicios.values() if e.proxima_revision <= hasta]
        return sorted(pendientes, key=lambda e: e.proxima_revision)

    # Aperturas --------------------------------------------------------

    def listar_aperturas(self) -> list[AperturaFalsa]:
        return list(self._aperturas.values())

    def obtener_apertura(self, eco: str) -> AperturaFalsa | None:
        return self._aperturas.get(eco)


# ----------------------------------------------------------------------
# Pruebas del contrato
# ----------------------------------------------------------------------


def test_el_puerto_no_se_puede_instanciar():
    """``BaseStorage`` es un contrato: instanciarlo no tiene sentido."""
    with pytest.raises(TypeError):
        BaseStorage()  # type: ignore[abstract]


def test_una_subclase_incompleta_falla_al_instanciarse():
    """Si se olvida un método, el error aparece al construir, no al usar."""

    class Incompleto(BaseStorage):
        pass

    with pytest.raises(TypeError):
        Incompleto()  # type: ignore[abstract]


def test_la_lista_de_metodos_abstractos_es_la_acordada():
    assert BaseStorage.__abstractmethods__ == METODOS_DEL_CONTRATO


def test_el_fake_es_un_base_storage():
    """LSP: el almacenamiento falso sustituye al puerto sin romper nada."""
    almacenamiento: BaseStorage = AlmacenamientoEnMemoria()
    assert isinstance(almacenamiento, BaseStorage)


def test_guardar_partida_asigna_id_y_luego_actualiza():
    almacenamiento = AlmacenamientoEnMemoria()
    partida = PartidaFalsa()

    id_nuevo = almacenamiento.guardar_partida(partida)
    assert id_nuevo == 1
    assert partida.id == 1

    # Guardar de nuevo con el mismo id no crea otra fila: es upsert.
    assert almacenamiento.guardar_partida(partida) == 1
    assert len(almacenamiento.listar_partidas()) == 1


def test_obtener_partida_inexistente_lanza_no_encontrado():
    almacenamiento = AlmacenamientoEnMemoria()

    with pytest.raises(NoEncontradoError):
        almacenamiento.obtener_partida(99)


def test_eliminar_partida_devuelve_falso_si_no_existe():
    almacenamiento = AlmacenamientoEnMemoria()
    assert almacenamiento.eliminar_partida(99) is False

    partida = PartidaFalsa()
    almacenamiento.guardar_partida(partida)
    assert almacenamiento.eliminar_partida(partida.id) is True


def test_listar_ejercicios_pendientes_filtra_por_fecha_y_ordena():
    almacenamiento = AlmacenamientoEnMemoria()
    almacenamiento.guardar_ejercicio(EjercicioFalso(proxima_revision=date(2026, 12, 5)))
    almacenamiento.guardar_ejercicio(EjercicioFalso(proxima_revision=date(2026, 12, 1)))
    almacenamiento.guardar_ejercicio(EjercicioFalso(proxima_revision=date(2026, 11, 20)))

    pendientes = almacenamiento.listar_ejercicios_pendientes(date(2026, 12, 1))

    assert [e.proxima_revision for e in pendientes] == [date(2026, 11, 20), date(2026, 12, 1)]


def test_obtener_apertura_desconocida_devuelve_none():
    """Una apertura desconocida es un dato normal, no un 404."""
    assert AlmacenamientoEnMemoria().obtener_apertura("Z99") is None

"""Pruebas de las rutas nuevas: exportar, deshacer, aperturas y progreso.

Se usa el controlador real con un ``FakeStorage`` que además tiene un catálogo
ECO pequeño, igual que el adaptador de producción sembrado. Así se prueba el
camino completo (validación -> controlador -> almacenamiento) y no una maqueta.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.business_logic.controller import PartidaController
from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.posicion import Posicion
from app.interface import crear_app
from app.persistence.pgn_io import exportar_pgn
from tests.apoyo import tablero_a_fen, tablero_desde_fen
from tests.fake_storage import FakeStorage

HOY = date(2026, 11, 30)
FEN_EJERCICIO = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"

C20 = Apertura("C20", "Apertura del peón rey")
C50 = Apertura("C50", "Apertura italiana", "C20")


class FakeConAperturas(FakeStorage):
    """``FakeStorage`` con el catálogo ECO que normalmente siembra SQLite."""

    def __init__(self, aperturas: tuple[Apertura, ...] = (C20, C50)) -> None:
        super().__init__()
        self._aperturas = {apertura.eco: apertura for apertura in aperturas}

    def listar_aperturas(self) -> list[Apertura]:
        return [self._aperturas[eco] for eco in sorted(self._aperturas)]

    def obtener_apertura(self, eco: str) -> Apertura | None:
        if not isinstance(eco, str) or not eco.strip():
            return None
        return self._aperturas.get(eco.strip().upper())


@pytest.fixture
def entorno():
    storage = FakeConAperturas()
    controlador = PartidaController(
        storage=storage,
        de_fen=lambda texto: tablero_desde_fen(texto)[0],
        a_fen=tablero_a_fen,
        trabajadores=1,
        reloj=lambda: HOY,
    )
    app = crear_app(
        controlador,
        leer_fen=tablero_desde_fen,
        exportar_pgn=exportar_pgn,
    )
    app.config.update(TESTING=True)
    yield app.test_client(), controlador, storage
    controlador.cerrar()


def _crear_ejercicio(storage: FakeStorage) -> Ejercicio:
    ejercicio = Ejercicio(
        fen=FEN_EJERCICIO,
        mejor_jugada=Movimiento(
            Posicion.desde_notacion("e2"),
            Posicion.desde_notacion("e4"),
        ),
        proxima_revision=HOY - timedelta(days=1),
    )
    storage.guardar_ejercicio(ejercicio)
    return ejercicio


# ----------------------------------------------------------------------
# Exportar
# ----------------------------------------------------------------------
def test_exportar_pgn_descarga_la_partida(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()
    controlador.mover(partida.id, "e2", "e4")

    respuesta = cliente.get(f"/exportar/{partida.id}")

    assert respuesta.status_code == 200
    assert "x-chess-pgn" in respuesta.headers["Content-Type"]
    assert (
        respuesta.headers["Content-Disposition"]
        == f'attachment; filename="partida-{partida.id}.pgn"'
    )
    texto = respuesta.get_data(as_text=True)
    assert '[Event "ChessLab"]' in texto
    assert "1. e4 *" in texto


def test_exportar_json(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()
    controlador.mover(partida.id, "e2", "e4")
    controlador.asignar_apertura(partida.id, "C50")

    respuesta = cliente.get(f"/exportar/{partida.id}?formato=json")
    datos = respuesta.get_json()

    assert respuesta.status_code == 200
    assert datos["id"] == partida.id
    assert datos["apertura"]["eco"] == "C50"
    assert datos["jugadas"][0]["san"] == "e4"
    assert "1. e4 *" in datos["pgn"]


def test_exportar_partida_inexistente_404(entorno):
    cliente, _, _ = entorno

    respuesta = cliente.get("/exportar/999")

    assert respuesta.status_code == 404


def test_exportar_formato_invalido_400(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.get(f"/exportar/{partida.id}?formato=xml")

    assert respuesta.status_code == 400
    assert "Formato de exportación inválido" in respuesta.get_data(as_text=True)


def test_exportar_sin_exportador_inyectado_avisa(entorno):
    _, controlador, _ = entorno
    app = crear_app(controlador, leer_fen=tablero_desde_fen)
    app.config.update(TESTING=True)
    partida = controlador.crear_partida()

    respuesta = app.test_client().get(f"/exportar/{partida.id}")

    assert respuesta.status_code == 400
    assert "no está disponible" in respuesta.get_data(as_text=True)


# ----------------------------------------------------------------------
# Deshacer
# ----------------------------------------------------------------------
def test_deshacer_retira_y_persiste_la_ultima_jugada(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()
    controlador.mover(partida.id, "e2", "e4")

    respuesta = cliente.post(
        f"/partidas/{partida.id}/deshacer",
        headers={"Accept": "application/json"},
    )

    assert respuesta.status_code == 200
    assert respuesta.get_json()["deshecho"] == "e2-e4"
    assert controlador.obtener_partida(partida.id).jugadas == []


def test_deshacer_sin_jugadas_no_es_error(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/deshacer",
        headers={"Accept": "application/json"},
    )

    assert respuesta.status_code == 200
    assert respuesta.get_json()["deshecho"] is None


def test_deshacer_html_redirige(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()
    controlador.mover(partida.id, "e2", "e4")

    respuesta = cliente.post(f"/partidas/{partida.id}/deshacer")

    assert respuesta.status_code == 303
    assert respuesta.headers["Location"].endswith(f"/partidas/{partida.id}")


def test_deshacer_partida_inexistente_404(entorno):
    cliente, _, _ = entorno

    respuesta = cliente.post("/partidas/999/deshacer")

    assert respuesta.status_code == 404


# ----------------------------------------------------------------------
# Aperturas
# ----------------------------------------------------------------------
def test_aperturas_muestra_el_catalogo(entorno):
    cliente, _, _ = entorno

    respuesta = cliente.get("/aperturas")
    texto = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert "C20" in texto
    assert "C50" in texto
    assert "Apertura italiana" in texto


def test_asignar_apertura_desde_el_formulario(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/apertura",
        data={"eco": "c50"},
    )

    assert respuesta.status_code == 303
    assert controlador.obtener_partida(partida.id).apertura == C50


def test_asignar_apertura_en_json(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/apertura",
        json={"eco": "c50"},
        headers={"Accept": "application/json"},
    )

    assert respuesta.status_code == 200
    assert respuesta.get_json()["apertura"]["eco"] == "C50"


def test_asignar_apertura_sin_eco_400(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(f"/partidas/{partida.id}/apertura", data={})

    assert respuesta.status_code == 400
    assert "código ECO" in respuesta.get_data(as_text=True)


def test_asignar_apertura_desconocida_404(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/apertura",
        data={"eco": "Z99"},
    )

    assert respuesta.status_code == 404


def test_el_listado_muestra_la_apertura(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()
    controlador.asignar_apertura(partida.id, "C50")

    texto = cliente.get("/").get_data(as_text=True)

    assert "C50" in texto
    assert "Elo estimado:" in texto


# ----------------------------------------------------------------------
# Progreso
# ----------------------------------------------------------------------
def test_progreso_en_html(entorno):
    cliente, _, _ = entorno

    respuesta = cliente.get("/progreso")
    texto = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert "Elo estimado" in texto
    assert "Errores por tipo" in texto
    assert "Errores por apertura" in texto


def test_progreso_en_json(entorno):
    cliente, _, _ = entorno

    respuesta = cliente.get(
        "/progreso", headers={"Accept": "application/json"}
    )
    datos = respuesta.get_json()

    assert respuesta.status_code == 200
    assert datos["partidas"] == 0
    assert datos["elo_estimado"] > 0
    assert set(datos["errores_por_tipo"]) == {
        "imprecision",
        "error",
        "error_grave",
    }


# ----------------------------------------------------------------------
# Alias de la guía
# ----------------------------------------------------------------------
def test_alias_jugada(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/jugada",
        data={"origen": "e2", "destino": "e4"},
    )

    assert respuesta.status_code == 303
    assert controlador.obtener_partida(partida.id).jugadas[0].san == "e4"


def test_alias_respuesta(entorno):
    cliente, _, storage = entorno
    ejercicio = _crear_ejercicio(storage)

    respuesta = cliente.post(
        f"/entrenar/{ejercicio.id}/respuesta",
        data={"origen": "e2", "destino": "e4"},
    )

    assert respuesta.status_code == 303
    assert storage.obtener_ejercicio(ejercicio.id).racha == 1

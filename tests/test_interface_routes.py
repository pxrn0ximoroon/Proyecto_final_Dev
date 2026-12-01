"""Pruebas de las rutas Flask con un controlador real y ``FakeStorage``.

No se mockea el controlador: se ejecuta el mismo camino que en producción
(validación -> controlador -> almacenamiento) y solo se cambia el adaptador de
almacenamiento por uno en memoria. Así una ruta rota se nota aquí y no al abrir
el navegador.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.business_logic.controller import PartidaController
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.partida import EstadoPartida
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import NoEncontradoError
from app.interface import crear_app
from tests.apoyo import tablero_a_fen, tablero_desde_fen
from tests.fake_storage import FakeStorage

HOY = date(2026, 11, 30)
FEN_EJERCICIO = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"


@pytest.fixture
def entorno():
    """Cliente de pruebas, controlador y almacenamiento compartidos."""
    storage = FakeStorage()
    controlador = PartidaController(
        storage=storage,
        de_fen=lambda texto: tablero_desde_fen(texto)[0],
        a_fen=tablero_a_fen,
        trabajadores=1,
        reloj=lambda: HOY,
    )
    app = crear_app(controlador, leer_fen=tablero_desde_fen)
    app.config.update(TESTING=True)
    cliente = app.test_client()
    yield cliente, controlador, storage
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
# Índice y creación
# ----------------------------------------------------------------------
def test_indice_vacio(entorno):
    cliente, _, _ = entorno
    respuesta = cliente.get("/")

    assert respuesta.status_code == 200
    assert "Todavía no hay partidas" in respuesta.get_data(as_text=True)


def test_crear_partida_redirige_y_lista(entorno):
    cliente, _, _ = entorno
    respuesta = cliente.post("/partidas", follow_redirects=True)
    texto = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert "Partida creada" in texto
    assert "Juegan las Blancas" in texto
    assert "Partida 1" in texto


# ----------------------------------------------------------------------
# Mover
# ----------------------------------------------------------------------
def test_mover_legal(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/mover",
        data={"origen": "e2", "destino": "e4"},
    )

    assert respuesta.status_code == 303
    guardada = controlador.obtener_partida(partida.id)
    assert len(guardada.jugadas) == 1
    assert guardada.jugadas[0].san == "e4"
    assert guardada.turno is Color.NEGRO


def test_mover_ilegal_devuelve_400_y_no_toca_la_partida(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/mover",
        data={"origen": "e2", "destino": "e5"},
    )

    assert respuesta.status_code == 400
    assert "ilegal" in respuesta.get_data(as_text=True).lower()
    assert controlador.obtener_partida(partida.id).jugadas == []


def test_mover_casilla_invalida_devuelve_400(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/mover",
        data={"origen": "z9", "destino": "e4"},
    )

    assert respuesta.status_code == 400
    assert "Casilla de origen inválida" in respuesta.get_data(as_text=True)


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"origen": 5, "destino": "e4"},
        {"origen": ["e2"], "destino": "e4"},
        {"origen": "e2", "destino": "e4", "promocion": 3},
        {"origen": "e2", "destino": "e4", "promocion": {"letra": "Q"}},
    ],
)
def test_mover_json_con_tipos_raros_devuelve_400(entorno, cuerpo):
    """Un JSON mal tipado es entrada inválida, nunca un 500 por ``.strip()``."""
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/mover",
        json=cuerpo,
        headers={"Accept": "application/json"},
    )

    assert respuesta.status_code == 400
    assert "codigo" in respuesta.get_json()
    assert controlador.obtener_partida(partida.id).jugadas == []


def test_mover_responde_json_si_se_pide(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/mover",
        json={"origen": "e2", "destino": "e4"},
        headers={"Accept": "application/json"},
    )

    assert respuesta.status_code == 200
    datos = respuesta.get_json()
    assert datos["jugada"]["san"] == "e4"
    assert datos["jugada"]["origen"] == "e2"
    assert datos["jugada"]["destino"] == "e4"


# ----------------------------------------------------------------------
# Abandonar y eliminar
# ----------------------------------------------------------------------
def test_abandonar(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/abandonar",
        data={"color": "blanco"},
    )

    assert respuesta.status_code == 303
    guardada = controlador.obtener_partida(partida.id)
    assert guardada.estado is EstadoPartida.ABANDONO
    assert guardada.ganador is Color.NEGRO


def test_eliminar_partida(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(f"/partidas/{partida.id}/eliminar")

    assert respuesta.status_code == 303
    with pytest.raises(NoEncontradoError):
        controlador.obtener_partida(partida.id)


def test_partida_inexistente_devuelve_404(entorno):
    cliente, _, _ = entorno

    respuesta = cliente.get("/partidas/999")

    assert respuesta.status_code == 404
    assert "No encontr" in respuesta.get_data(as_text=True)


def test_error_404_en_json(entorno):
    cliente, _, _ = entorno

    respuesta = cliente.get("/partidas/999", headers={"Accept": "application/json"})

    assert respuesta.status_code == 404
    assert respuesta.get_json()["codigo"] == 404


# ----------------------------------------------------------------------
# Análisis en segundo plano
# ----------------------------------------------------------------------
def test_analisis_en_segundo_plano(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()
    controlador.mover(partida.id, "e2", "e4")

    respuesta = cliente.post(
        f"/partidas/{partida.id}/analizar",
        headers={"Accept": "application/json"},
    )

    assert respuesta.status_code == 202
    inicio = respuesta.get_json()
    assert inicio["estado"] == "en curso"
    assert inicio["total"] == 1

    controlador.esperar_analisis(partida.id, timeout=30)
    respuesta = cliente.get(f"/partidas/{partida.id}/analisis")
    datos = respuesta.get_json()

    assert respuesta.status_code == 200
    assert datos["estado"] == "terminado"
    assert datos["hechas"] == 1
    assert datos["porcentaje"] == 100


def test_analisis_de_partida_inexistente_404(entorno):
    cliente, _, _ = entorno

    respuesta = cliente.get(
        "/partidas/999/analisis",
        headers={"Accept": "application/json"},
    )

    assert respuesta.status_code == 404


# ----------------------------------------------------------------------
# Entrenamiento
# ----------------------------------------------------------------------
def test_entrenar_lista_ejercicios_pendientes(entorno):
    cliente, _, storage = entorno
    _crear_ejercicio(storage)

    respuesta = cliente.get("/entrenar")
    texto = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert "Ejercicio 1" in texto
    assert "Comprobar" in texto


def test_entrenar_acierto_reprograma(entorno):
    cliente, _, storage = entorno
    ejercicio = _crear_ejercicio(storage)

    respuesta = cliente.post(
        f"/entrenar/{ejercicio.id}",
        data={"origen": "e2", "destino": "e4"},
    )

    assert respuesta.status_code == 303
    guardado = storage.obtener_ejercicio(ejercicio.id)
    assert guardado.racha == 1
    assert guardado.indice_intervalo == 1
    assert guardado.proxima_revision == HOY + timedelta(days=3)

    texto = cliente.get("/entrenar").get_data(as_text=True)
    assert "No hay ejercicios pendientes hoy" in texto


def test_entrenar_fallo_reprograma_a_un_dia(entorno):
    cliente, _, storage = entorno
    ejercicio = _crear_ejercicio(storage)
    ejercicio.indice_intervalo = 2
    ejercicio.racha = 4
    storage.guardar_ejercicio(ejercicio)

    respuesta = cliente.post(
        f"/entrenar/{ejercicio.id}",
        data={"origen": "e1", "destino": "d1"},
    )

    assert respuesta.status_code == 303
    guardado = storage.obtener_ejercicio(ejercicio.id)
    assert guardado.racha == 0
    assert guardado.indice_intervalo == 0
    assert guardado.proxima_revision == HOY + timedelta(days=1)


def test_entrenar_respuesta_ilegal_400(entorno):
    cliente, _, storage = entorno
    ejercicio = _crear_ejercicio(storage)

    respuesta = cliente.post(
        f"/entrenar/{ejercicio.id}",
        data={"origen": "e2", "destino": "e5"},
    )

    assert respuesta.status_code == 400
    assert "inválida" in respuesta.get_data(as_text=True).lower()
    assert storage.obtener_ejercicio(ejercicio.id).racha == 0


def test_entrenar_responde_json(entorno):
    cliente, _, storage = entorno
    ejercicio = _crear_ejercicio(storage)

    respuesta = cliente.post(
        f"/entrenar/{ejercicio.id}",
        json={"origen": "e2", "destino": "e4"},
        headers={"Accept": "application/json"},
    )

    assert respuesta.status_code == 200
    datos = respuesta.get_json()
    assert datos["acierto"] is True
    assert datos["intervalo_dias"] == 3
    assert datos["ejercicio"]["racha"] == 1


def test_entrenar_ejercicio_inexistente_404(entorno):
    cliente, _, _ = entorno

    respuesta = cliente.post(
        "/entrenar/999",
        json={"origen": "e2", "destino": "e4"},
        headers={"Accept": "application/json"},
    )

    assert respuesta.status_code == 404

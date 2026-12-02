"""Bot, sugerencia, mapa de calor y análisis por jugada.

Mismo enfoque que ``test_interface_routes``: controlador real, almacenamiento en
memoria y cliente de Flask. Lo que se prueba es lo que el usuario ve fallar en el
navegador: que el bot juegue legal, que el análisis marque el error y que el mapa
de calor devuelva valores coherentes.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.business_logic.controller import PartidaController
from app.interface import crear_app
from tests.apoyo import tablero_a_fen, tablero_desde_fen
from tests.fake_storage import FakeStorage

JSON = {"Accept": "application/json"}


@pytest.fixture
def entorno():
    controlador = PartidaController(
        storage=FakeStorage(),
        de_fen=lambda texto: tablero_desde_fen(texto)[0],
        a_fen=tablero_a_fen,
        trabajadores=1,
        reloj=lambda: date(2026, 11, 30),
    )
    app = crear_app(controlador, leer_fen=tablero_desde_fen)
    app.config["TESTING"] = True
    yield app.test_client(), controlador
    controlador.cerrar()


def _partida_con_error(controlador):
    """1.e4 e5 2.Dh5 Cc6 3.Dxf7+?? (regala la dama)."""
    partida = controlador.crear_partida()
    for origen, destino in [
        ("e2", "e4"), ("e7", "e5"), ("d1", "h5"), ("b8", "c6"), ("h5", "f7"),
    ]:
        controlador.mover(partida.id, origen, destino)
    return partida


@pytest.mark.parametrize("nivel", [1, 2])
def test_el_bot_juega_una_jugada_legal_por_el_bando_que_mueve(entorno, nivel):
    cliente, controlador = entorno
    partida = controlador.crear_partida()
    controlador.mover(partida.id, "e2", "e4")

    respuesta = cliente.post(
        f"/partidas/{partida.id}/bot", json={"nivel": nivel}, headers=JSON
    )

    assert respuesta.status_code == 200
    assert respuesta.get_json()["jugada"]["color"] == "negro"
    recargada = controlador.obtener_partida(partida.id)
    assert len(recargada.jugadas) == 2
    assert recargada.turno.value == "blanco"


def test_el_bot_no_juega_en_una_partida_terminada(entorno):
    cliente, controlador = entorno
    partida = controlador.crear_partida()
    controlador.abandonar(partida.id)

    respuesta = cliente.post(f"/partidas/{partida.id}/bot", json={}, headers=JSON)

    assert respuesta.status_code == 200
    assert respuesta.get_json()["jugada"] is None


def test_nivel_de_bot_invalido_es_400(entorno):
    cliente, controlador = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.post(
        f"/partidas/{partida.id}/bot", json={"nivel": 9}, headers=JSON
    )

    assert respuesta.status_code == 400


def test_crear_partida_contra_el_bot_redirige_con_el_color_del_bot(entorno):
    cliente, _ = entorno

    respuesta = cliente.post(
        "/partidas", data={"modo": "bot", "color": "blanco", "nivel": "3"}
    )

    assert respuesta.status_code == 303
    assert "bot=negro" in respuesta.headers["Location"]
    assert "nivel=3" in respuesta.headers["Location"]
    pagina = cliente.get(respuesta.headers["Location"]).get_data(as_text=True)
    assert 'data-bot="negro"' in pagina
    assert 'data-nivel-bot="3"' in pagina


def test_la_sugerencia_es_una_jugada_legal(entorno):
    cliente, controlador = entorno
    partida = controlador.crear_partida()

    datos = cliente.get(f"/partidas/{partida.id}/sugerencia").get_json()

    sugerida = datos["sugerencia"]
    legales = {
        (m.origen.notacion, m.destino.notacion)
        for m in controlador.obtener_partida(partida.id).movimientos_disponibles()
    }
    assert (sugerida["origen"], sugerida["destino"]) in legales


def test_mapa_calor_de_una_pieza_solo_cubre_sus_destinos(entorno):
    cliente, controlador = entorno
    partida = controlador.crear_partida()

    datos = cliente.get(f"/partidas/{partida.id}/mapa-calor?origen=g1").get_json()

    assert {c["destino"] for c in datos["casillas"]} == {"f3", "h3"}
    assert all(0.0 <= c["relativo"] <= 1.0 for c in datos["casillas"])
    assert {c["relativo"] for c in datos["casillas"]} == {0.0, 1.0}


def test_mapa_calor_global_incluye_todas_las_casillas_alcanzables(entorno):
    cliente, controlador = entorno
    partida = controlador.crear_partida()

    datos = cliente.get(f"/partidas/{partida.id}/mapa-calor").get_json()

    destinos = {c["destino"] for c in datos["casillas"]}
    assert {"e4", "f3", "a3"} <= destinos


def test_mapa_calor_rechaza_una_casilla_invalida(entorno):
    cliente, controlador = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.get(f"/partidas/{partida.id}/mapa-calor?origen=z9")

    assert respuesta.status_code == 400


def test_el_analisis_por_jugada_marca_el_error_grave(entorno):
    cliente, controlador = entorno
    partida = _partida_con_error(controlador)

    antes = cliente.get(f"/partidas/{partida.id}/analisis/jugadas").get_json()
    assert antes["analizada"] is False

    controlador.analizar(partida.id)
    controlador.esperar_analisis(partida.id, timeout=60)
    datos = cliente.get(f"/partidas/{partida.id}/analisis/jugadas").get_json()

    assert datos["analizada"] is True
    assert datos["resumen"]["error_grave"] == 1
    ultima = datos["jugadas"][-1]
    assert ultima["san"].startswith("Qxf7")
    assert ultima["error"]["tipo"] == "error_grave"
    assert ultima["indice"] == 4


def test_mejor_alternativa_propone_otra_jugada_legal(entorno):
    cliente, controlador = entorno
    partida = _partida_con_error(controlador)

    datos = cliente.get(f"/partidas/{partida.id}/jugadas/4/mejor").get_json()

    mejor = datos["mejor"]
    assert (mejor["origen"], mejor["destino"]) != ("h5", "f7")


def test_mejor_alternativa_de_una_jugada_inexistente_es_404(entorno):
    cliente, controlador = entorno
    partida = controlador.crear_partida()

    assert cliente.get(f"/partidas/{partida.id}/jugadas/3/mejor").status_code == 404

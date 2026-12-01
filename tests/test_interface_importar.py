"""Pruebas de la importación CSV en la interfaz.

Se usa el controlador real con ``FakeStorage`` y el lector CSV real inyectado,
igual que en ``main.py``. La vista previa no debe escribir nada; la
confirmación crea las partidas y, si una jugada es ilegal, borra las que ya
había creado para no dejar una importación a medias.
"""

from __future__ import annotations

from datetime import date
from io import BytesIO

import pytest

from app.business_logic.controller import PartidaController
from app.interface import crear_app
from app.persistence.csv_io import leer_partidas_csv
from tests.apoyo import tablero_a_fen, tablero_desde_fen
from tests.fake_storage import FakeStorage

HOY = date(2026, 11, 30)
FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
CABECERA = "partida,orden,fecha,fen,origen,destino,promocion"


def csv_de(*filas: str) -> str:
    return "\n".join((CABECERA, *filas)) + "\n"


@pytest.fixture
def entorno():
    storage = FakeStorage()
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
        leer_csv=leer_partidas_csv,
        hoy=HOY,
    )
    app.config.update(TESTING=True)
    cliente = app.test_client()
    yield cliente, controlador, storage
    controlador.cerrar()


def test_get_importar_muestra_el_formulario(entorno):
    cliente, _, _ = entorno
    respuesta = cliente.get("/importar")
    texto = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert "Importar partidas" in texto
    assert 'name="archivo"' in texto
    assert 'name="csv_texto"' in texto
    assert "Validar y previsualizar" in texto


def test_previsualizar_no_guarda_nada(entorno):
    cliente, controlador, _ = entorno
    respuesta = cliente.post(
        "/importar",
        data={"csv_texto": csv_de(f"amistoso,1,2026-11-30,{FEN},e2,e4,")},
    )
    texto = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert "Vista previa: 1 partida(s)" in texto
    assert "amistoso" in texto
    assert "Importar 1 partida(s)" in texto
    assert controlador.listar_partidas() == []


def test_previsualizar_acepta_un_archivo_subido(entorno):
    cliente, _, _ = entorno
    respuesta = cliente.post(
        "/importar",
        data={
            "archivo": (
                BytesIO(csv_de(f"subida,1,,{FEN},d2,d4,").encode("utf-8")),
                "partidas.csv",
            )
        },
        content_type="multipart/form-data",
    )

    assert respuesta.status_code == 200
    assert "subida" in respuesta.get_data(as_text=True)


def test_previsualizar_en_json(entorno):
    cliente, _, _ = entorno
    respuesta = cliente.post(
        "/importar",
        json={"csv_texto": csv_de(f"api,1,,{FEN},e2,e4,")},
    )

    assert respuesta.status_code == 200
    assert respuesta.get_json()["partidas"] == [
        {"clave": "api", "fecha": "2026-11-30", "fen": FEN, "jugadas": 1}
    ]


def test_confirmar_crea_las_partidas_con_sus_jugadas(entorno):
    cliente, controlador, _ = entorno
    texto = csv_de(
        f"blancas,1,2026-11-30,{FEN},e2,e4,",
        f"blancas,2,,{FEN},e7,e5,",
        f"otra,1,,{FEN},d2,d4,",
    )

    respuesta = cliente.post(
        "/importar/confirmar",
        data={"csv_texto": texto},
        follow_redirects=True,
    )

    assert respuesta.status_code == 200
    assert "Importadas 2 partida(s)" in respuesta.get_data(as_text=True)
    partidas = controlador.listar_partidas()
    assert len(partidas) == 2
    por_jugadas = {
        len(partida.jugadas): [j.san for j in partida.jugadas]
        for partida in partidas
    }
    assert por_jugadas == {2: ["e4", "e5"], 1: ["d4"]}
    assert all(partida.fecha.date() == HOY for partida in partidas)


def test_confirmar_conserva_la_fecha_original_del_csv(entorno):
    cliente, controlador, _ = entorno
    texto = csv_de(
        f"antigua,1,2024-05-17,{FEN},e2,e4,",
        f"actual,1,,{FEN},d2,d4,",
    )

    respuesta = cliente.post(
        "/importar/confirmar",
        data={"csv_texto": texto},
        follow_redirects=True,
    )

    assert respuesta.status_code == 200
    fechas = {partida.fecha.date() for partida in controlador.listar_partidas()}
    assert fechas == {date(2024, 5, 17), HOY}


def test_confirmar_con_una_jugada_ilegal_no_deja_nada(entorno):
    cliente, controlador, _ = entorno
    texto = csv_de(
        f"buena,1,,{FEN},e2,e4,",
        f"mala,1,,{FEN},e2,e5,",
    )

    respuesta = cliente.post(
        "/importar/confirmar",
        data={"csv_texto": texto},
    )

    assert respuesta.status_code == 400
    assert "Jugada ilegal" in respuesta.get_data(as_text=True)
    assert controlador.listar_partidas() == []


def test_csv_invalido_devuelve_400(entorno):
    cliente, controlador, _ = entorno
    respuesta = cliente.post(
        "/importar",
        data={"csv_texto": "cabecera,equivocada\n1,2"},
    )

    assert respuesta.status_code == 400
    assert "Cabeceras incorrectas" in respuesta.get_data(as_text=True)
    assert controlador.listar_partidas() == []


def test_confirmar_sin_csv_devuelve_400(entorno):
    cliente, controlador, _ = entorno
    respuesta = cliente.post("/importar/confirmar", data={})

    assert respuesta.status_code == 400
    assert controlador.listar_partidas() == []


def test_sin_lector_csv_la_ruta_avisa(entorno):
    cliente, _, _ = entorno
    cliente.application.extensions["chesslab_leer_csv"] = None

    respuesta = cliente.post("/importar", data={"csv_texto": "x"})

    assert respuesta.status_code == 400
    assert "no está disponible" in respuesta.get_data(as_text=True)

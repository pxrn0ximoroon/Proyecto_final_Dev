"""Pruebas del visor 3D: estado JSON, plantilla, numeración y recursos.

La vista 3D no reimplementa el ajedrez. Estas pruebas comprueban justo eso:

- ``estado_para_json`` entrega todo lo que la escena necesita (posición, turno,
  jugadas legales, historial, capturas y material) con la forma esperada.
- La promoción llega expandida en cuatro movimientos, no como una jugada.
- La ruta ``GET /partidas/<id>/estado`` es la única fuente que consulta el JS.
- La plantilla incrusta ese estado y carga Three.js local, sin CDN.
- La numeración del listado es de presentación: se recalcula al borrar.
- La paleta CSS es exactamente la acordada y el JS no contiene un motor.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from app.business_logic.controller import PartidaController
from app.business_logic.entidades.partida import Partida
from app.interface import crear_app
from app.interface.tablero import estado_para_json
from tests.apoyo import tablero_a_fen, tablero_desde_fen
from tests.fake_storage import FakeStorage

HOY = date(2026, 11, 30)
RAIZ = Path(__file__).resolve().parents[1]
CSS = RAIZ / "app" / "interface" / "static" / "css" / "tablero3d.css"
JS = RAIZ / "app" / "interface" / "static" / "js" / "tablero3d.js"

CLAVES_ESTADO = {
    "id",
    "turno",
    "turno_letra",
    "turno_nombre",
    "en_jaque",
    "estado",
    "resultado",
    "terminada",
    "ganador",
    "ganador_nombre",
    "filas",
    "movimientos",
    "ultima",
    "historial",
    "capturadas",
    "material",
}

PALETA = {
    "--navy-900": "#0B122C",
    "--navy-800": "#15213B",
    "--slate-900": "#0F172A",
    "--slate-800": "#1E293B",
    "--slate-700": "#324154",
    "--bg-light": "#F9FAFC",
    "--white": "#FFFFFF",
    "--green-600": "#05976A",
    "--green-500": "#11AB79",
    "--green-800": "#0C7A5F",
    "--green-50": "#ECFDF5",
    "--amber-600": "#DA7606",
    "--amber-800": "#BF6A0D",
    "--amber-50": "#FEFBEA",
    "--gray-100": "#F2F5FA",
}


@pytest.fixture
def entorno():
    """Cliente Flask con controlador real y almacenamiento en memoria."""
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


def _partida_desde_fen(fen: str) -> Partida:
    """Partida con id fijo para probar ``estado_para_json`` sin controlador."""
    tablero, turno = tablero_desde_fen(fen)
    return Partida(tablero, turno, fecha=datetime(2026, 11, 30), partida_id=1)


def _celda(estado: dict, notacion: str) -> dict:
    for fila in estado["filas"]:
        for celda in fila:
            if celda["notacion"] == notacion:
                return celda
    raise AssertionError(f"No se encontró la casilla {notacion}.")


def _filas_listado(texto: str) -> list[tuple[str, str]]:
    """``(numero_visible, id)`` de cada fila de la tabla del índice."""
    return re.findall(r'data-numero="(\d+)" data-partida="(\d+)"', texto)


# ----------------------------------------------------------------------
# estado_para_json
# ----------------------------------------------------------------------
def test_estado_inicial_tiene_forma_completa(entorno):
    _, controlador, _ = entorno
    partida = controlador.crear_partida()

    estado = estado_para_json(partida)

    assert set(estado) == CLAVES_ESTADO
    assert estado["id"] == partida.id
    assert estado["turno"] == "blanco"
    assert estado["turno_letra"] == "w"
    assert estado["turno_nombre"] == "Blancas"
    assert estado["en_jaque"] is False
    assert estado["estado"] == "en curso"
    assert estado["resultado"] == "*"
    assert estado["terminada"] is False
    assert estado["ganador"] is None
    assert estado["ganador_nombre"] is None
    assert estado["ultima"] is None
    assert estado["historial"] == []
    assert estado["capturadas"] == {"blanco": [], "negro": []}
    assert estado["material"] == {"blanco": 0, "negro": 0, "ventaja": 0}

    assert len(estado["filas"]) == 8
    assert all(len(fila) == 8 for fila in estado["filas"])

    torre_negra = _celda(estado, "a8")
    assert torre_negra["codigo"] == "r"
    assert torre_negra["pieza"] == "♜"
    assert torre_negra["color_pieza"] == "negro"
    assert torre_negra["oscura"] is False

    rey_blanco = _celda(estado, "e1")
    assert rey_blanco["codigo"] == "K"
    assert rey_blanco["pieza"] == "♔"
    assert rey_blanco["color_pieza"] == "blanco"

    assert len(estado["movimientos"]) == 20
    assert all(movimiento["promocion"] is None for movimiento in estado["movimientos"])
    assert ("e2", "e4") in {
        (movimiento["origen"], movimiento["destino"])
        for movimiento in estado["movimientos"]
    }


def test_estado_tras_jugada_actualiza_turno_historial_y_resaltado(entorno):
    _, controlador, _ = entorno
    partida = controlador.crear_partida()
    controlador.mover(partida.id, "e2", "e4")

    estado = estado_para_json(controlador.obtener_partida(partida.id))

    assert estado["turno"] == "negro"
    assert estado["turno_letra"] == "b"
    assert estado["turno_nombre"] == "Negras"
    assert estado["ultima"] == {"origen": "e2", "destino": "e4", "san": "e4"}
    assert estado["historial"] == [
        {"numero": 1, "color": "blanco", "san": "e4", "notacion": "e2-e4"}
    ]
    assert _celda(estado, "e2")["codigo"] == ""
    assert _celda(estado, "e4")["codigo"] == "P"
    assert _celda(estado, "e2")["resaltada"] is True
    assert _celda(estado, "e4")["resaltada"] is True
    assert _celda(estado, "d4")["resaltada"] is False
    assert len(estado["movimientos"]) == 20
    assert all(movimiento["origen"] != "e2" for movimiento in estado["movimientos"])


def test_promocion_llega_expandida_en_cuatro_movimientos():
    partida = _partida_desde_fen("4k3/1P6/8/8/8/8/8/4K3 w - - 0 1")

    estado = estado_para_json(partida)
    promociones = [
        movimiento
        for movimiento in estado["movimientos"]
        if movimiento["origen"] == "b7" and movimiento["destino"] == "b8"
    ]

    assert len(promociones) == 4
    assert {movimiento["promocion"] for movimiento in promociones} == {
        "Q",
        "R",
        "B",
        "N",
    }
    assert {movimiento["notacion"] for movimiento in promociones} == {
        "b7-b8=Q",
        "b7-b8=R",
        "b7-b8=B",
        "b7-b8=N",
    }

    rey = [
        movimiento
        for movimiento in estado["movimientos"]
        if movimiento["origen"] == "e1" and movimiento["destino"] == "d1"
    ]
    assert rey and rey[0]["promocion"] is None


def test_capturas_y_material_se_reconstruyen_del_historial():
    partida = _partida_desde_fen("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1")
    partida.mover("e4", "d5")

    estado = estado_para_json(partida)

    assert estado["capturadas"]["blanco"] == [
        {"letra": "P", "color": "negro", "valor": 1}
    ]
    assert estado["capturadas"]["negro"] == []
    assert estado["material"] == {"blanco": 1, "negro": 0, "ventaja": 1}
    assert estado["historial"][0]["san"] == "exd5"
    assert estado["ultima"]["origen"] == "e4"
    assert estado["ultima"]["destino"] == "d5"


# ----------------------------------------------------------------------
# Ruta /partidas/<id>/estado
# ----------------------------------------------------------------------
def test_estado_partida_devuelve_json_y_refleja_la_jugada(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.get(f"/partidas/{partida.id}/estado")

    assert respuesta.status_code == 200
    assert respuesta.is_json
    datos = respuesta.get_json()
    assert datos["turno"] == "blanco"
    assert len(datos["filas"]) == 8
    assert len(datos["movimientos"]) == 20

    controlador.mover(partida.id, "e2", "e4")
    datos = cliente.get(f"/partidas/{partida.id}/estado").get_json()

    assert datos["turno"] == "negro"
    assert datos["historial"][0]["san"] == "e4"
    assert datos["ultima"]["destino"] == "e4"


def test_estado_partida_inexistente_404_en_json(entorno):
    cliente, _, _ = entorno

    respuesta = cliente.get(
        "/partidas/999/estado", headers={"Accept": "application/json"}
    )

    assert respuesta.status_code == 404
    assert respuesta.get_json()["codigo"] == 404


# ----------------------------------------------------------------------
# Plantilla y recursos locales
# ----------------------------------------------------------------------
def test_ver_partida_incrusta_estado_y_carga_recursos_locales(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    respuesta = cliente.get(f"/partidas/{partida.id}")
    texto = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert "Juegan las Blancas" in texto
    assert "Partida 1" in texto
    assert f'data-url-mover="/partidas/{partida.id}/mover"' in texto
    assert f'data-url-estado="/partidas/{partida.id}/estado"' in texto
    assert f'data-url-analisis="/partidas/{partida.id}/analisis"' in texto

    assert "css/tablero3d.css" in texto
    assert "vendor/three.min.js" in texto
    assert "vendor/OrbitControls.js" in texto
    assert "js/tablero3d.js" in texto
    assert "https://" not in texto
    assert "http://" not in texto

    incrustado = re.search(
        r'<script type="application/json" id="estado-inicial">(.*?)</script>',
        texto,
        re.S,
    )
    assert incrustado is not None
    estado = json.loads(incrustado.group(1))
    assert estado["turno"] == "blanco"
    assert len(estado["filas"]) == 8
    assert all(len(fila) == 8 for fila in estado["filas"])
    assert len(estado["movimientos"]) == 20


def test_pagina_tiene_respaldo_sin_webgl(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    texto = cliente.get(f"/partidas/{partida.id}").get_data(as_text=True)

    assert 'id="tablero-fallback"' in texto
    assert "tablero-plano" in texto
    assert 'id="promotion-modal"' in texto
    assert 'id="promo-cancel"' in texto
    assert 'id="gameover-modal"' in texto
    assert 'class="hud-btn volver-listado"' in texto
    assert "Volver al listado" in texto


def test_layouts_declaran_favicon_para_evitar_404(entorno):
    cliente, controlador, _ = entorno
    partida = controlador.crear_partida()

    for ruta in ("/", f"/partidas/{partida.id}"):
        texto = cliente.get(ruta).get_data(as_text=True)
        assert '<link rel="icon" href="data:,">' in texto, ruta


# ----------------------------------------------------------------------
# Numeración secuencial y renumeración al borrar
# ----------------------------------------------------------------------
def test_numeracion_secuencial_y_renumera_al_eliminar(entorno):
    cliente, controlador, storage = entorno
    ids = [controlador.crear_partida().id for _ in range(3)]

    # El listado ordena de la más reciente a la más antigua. Se fijan las fechas
    # para que el orden no dependa de la resolución del reloj del sistema.
    base = datetime(2026, 11, 30, 12, 0, 0)
    for posicion, partida_id in enumerate(ids, start=1):
        partida = storage.obtener_partida(partida_id)
        partida.fecha = base + timedelta(minutes=posicion)
        storage.guardar_partida(partida)

    texto = cliente.get("/").get_data(as_text=True)
    assert _filas_listado(texto) == [
        ("1", str(ids[2])),
        ("2", str(ids[1])),
        ("3", str(ids[0])),
    ]
    assert f'action="/partidas/{ids[1]}/eliminar"' in texto
    assert "Las demás se renumerarán" in texto
    assert "Partida 1" in cliente.get(f"/partidas/{ids[2]}").get_data(as_text=True)

    respuesta = cliente.post(f"/partidas/{ids[1]}/eliminar", follow_redirects=True)
    assert respuesta.status_code == 200
    assert "Partida eliminada" in respuesta.get_data(as_text=True)

    texto = cliente.get("/").get_data(as_text=True)
    assert _filas_listado(texto) == [("1", str(ids[2])), ("2", str(ids[0]))]
    assert f'data-numero="2" data-partida="{ids[0]}"' in texto
    assert "Partida 2" in cliente.get(f"/partidas/{ids[0]}").get_data(as_text=True)


# ----------------------------------------------------------------------
# Paleta y JavaScript
# ----------------------------------------------------------------------
def test_css_usa_exactamente_la_paleta_acordada():
    css = CSS.read_text(encoding="utf-8")
    declaradas = dict(
        re.findall(r"(--[a-z0-9-]+)\s*:\s*(#[0-9A-Fa-f]{6})", css)
    )

    for nombre, valor in PALETA.items():
        assert declaradas.get(nombre) == valor, f"Falta o cambia {nombre}"

    permitidos = set(PALETA.values())
    for color in re.findall(r"#[0-9A-Fa-f]{6}\b", css):
        assert color.upper() in permitidos, f"Color fuera de paleta: {color}"


def test_js_no_contiene_un_motor_de_ajedrez():
    js = JS.read_text(encoding="utf-8")

    # Regresión: Object3D.traverse no acepta thisArg. Usar `this` dentro del
    # callback dejaba el tablero sin piezas en modo WebGL.
    assert "objeto.material = this.contorno[color]" not in js
    assert "objeto.material = self.contorno[color]" in js
    assert "contorno.traverse(function (objeto)" in js

    for prohibido in (
        "ChessEngine",
        "generateMoves",
        "generateLegalMoves",
        "alphaBeta",
        "minimax",
        "new Chess(",
        "chess.js",
    ):
        assert prohibido not in js, f"El visor no debe incluir {prohibido}"

    for requerido in (
        "data-url-mover",
        "data-url-estado",
        "data-url-analisis",
        "fetch(",
        "promocion",
        "tablero-fallback",
        "cancelarPromocion",
    ):
        assert requerido in js, f"Falta el enlace {requerido}"

    assert "eval(" not in js
    assert "new Function(" not in js


def test_avisos_se_autocierran_sin_quedarse_fijos():
    js = JS.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")

    # El cartel de turno se oculta solo y vuelve a mostrarse cada vez que
    # ``pintarHud`` recibe un estado nuevo (jugada, jaque o final).
    assert 'texto.classList.remove("estado-oculto")' in js
    assert 'texto.classList.add("estado-oculto")' in js
    assert ".estado-linea.estado-oculto" in css
    assert "opacity 0.35s ease" in css

    # Los flashes del servidor ("Partida creada. Juegan las blancas.") también
    # se cierran solos con transición en lugar de quedarse en pantalla.
    assert "programarCierreMensajes" in js
    assert 'lista.classList.add("mensajes-saliendo")' in js
    assert ".mensajes-flotantes.mensajes-saliendo" in css
    assert "opacity 0.4s ease" in css


def test_render_3d_bajo_demanda_y_calidad_ajustada():
    js = JS.read_text(encoding="utf-8")

    # Nitidez: densidad entre 1.5 y 2 (supermuestreo en pantallas de 1x, sin
    # pasar de 2 para no castigar los FPS) y sombras de 2048 sin dentado.
    assert "Math.min(Math.max(window.devicePixelRatio || 1, 1.5), 2)" in js
    assert "luz.shadow.mapSize.width = 2048" in js
    assert "luz.shadow.mapSize.height = 2048" in js
    assert "shadowMap.autoUpdate = false" in js
    assert "shadowMap.needsUpdate = true" in js

    # El bucle solo se programa cuando hay trabajo y solo dibuja si algo cambió.
    assert "programarBucle" in js
    assert "solicitarRender" in js
    assert "if (hayTrabajo)" in js
    assert "if (renderizar) {" in js
    assert "visibilitychange" in js
    assert "document.hidden" in js

    # Sin búsqueda lineal de animaciones por pieza en cada fotograma.
    assert "self.animaciones.some" not in js
    assert "animados.has(grupo)" in js


def test_js_tiene_sintaxis_valida_si_hay_node():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node no está instalado en este entorno")

    resultado = subprocess.run(
        [node, "--check", str(JS)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert resultado.returncode == 0, resultado.stderr

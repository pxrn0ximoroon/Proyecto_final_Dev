"""Rutas Flask de ChessLab.

La interfaz solo **valida y delega**: no mueve piezas, no analiza y no escribe
en la base por su cuenta. Todo pasa por ``PartidaController``, que se guarda en
``app.extensions`` al construir la aplicación (ver ``app/interface/app.py``).

Convención de respuestas:

- Formulario HTML: ``POST`` correcto redirige con ``303`` (patrón
  *POST/Redirect/GET*; recargar no repite la jugada) y los errores se renderizan
  con el ``errorhandler`` global.
- Petición JSON (``Accept: application/json`` o cuerpo JSON): se responde JSON.
  Así la misma ruta sirve para las plantillas y para el sondeo del análisis.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from app.business_logic.controller import PartidaController, ProgresoAnalisis
from app.business_logic.entidades.apertura import Apertura
from app.business_logic.entidades.ejercicio import Ejercicio
from app.business_logic.entidades.jugada import Jugada
from app.business_logic.entidades.partida import Partida
from app.business_logic.errors import (
    EntradaInvalidaError,
    ErrorDominio,
    NoEncontradoError,
)

from . import validation
from .tablero import estado_para_json, tablero_para_plantilla

if TYPE_CHECKING:
    from app.persistence.csv_io import PartidaImportada

__all__ = ["bp"]

bp = Blueprint("chesslab", __name__)


# ----------------------------------------------------------------------
# Acceso al controlador y utilidades
# ----------------------------------------------------------------------
def _controlador() -> PartidaController:
    """El controlador inyectado por ``crear_app``."""
    return current_app.extensions["chesslab_controlador"]


def _leer_fen():
    """Lector de FEN opcional, inyectado por ``crear_app``.

    Solo se usa para dibujar el tablero de un ejercicio. El controlador tiene
    su propio decodificador; este es independiente para no obligar a la
    interfaz a importar ``persistence``.
    """
    return current_app.extensions.get("chesslab_leer_fen")


def _leer_csv():
    """Lector de CSV inyectado por ``crear_app`` desde ``main.py``.

    La interfaz no importa ``persistence``: si la aplicación se construyó sin
    lector, la ruta de importación lo dice en vez de acoplarse a esa capa.
    """
    lector = current_app.extensions.get("chesslab_leer_csv")
    if lector is None:
        raise ErrorDominio("La importación CSV no está disponible en esta aplicación.")
    return lector


def _hoy_csv():
    """Fecha inyectada para las filas CSV sin fecha, o ``None`` (hoy real)."""
    return current_app.extensions.get("chesslab_hoy")


def _exportar_pgn():
    """Exportador PGN inyectado por ``crear_app`` desde ``main.py``."""
    exportador = current_app.extensions.get("chesslab_exportar_pgn")
    if exportador is None:
        raise ErrorDominio(
            "La exportación PGN no está disponible en esta aplicación."
        )
    return exportador


def _texto_csv(datos) -> str:
    """Devuelve el CSV del archivo subido o del área de texto."""
    archivo = request.files.get("archivo")
    if archivo is not None and archivo.filename:
        try:
            return archivo.read().decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ErrorDominio("El archivo CSV debe estar en UTF-8.") from exc
    return str(datos.get("csv_texto") or "")


def _partida(partida_id: int) -> Partida:
    """Carga la partida o lanza ``NoEncontradoError`` (404)."""
    return _controlador().obtener_partida(partida_id)


def _numero_visible(partida_id: int) -> int | None:
    """Posición de la partida en el listado (1 = la más reciente).

    La numeración es de presentación: no se guarda en la base. Al borrar una
    partida, las demás se renumeran solas porque el número se recalcula aquí.
    """
    for numero, partida in enumerate(_controlador().listar_partidas(), start=1):
        if partida.id == partida_id:
            return numero
    return None


def _ir_a_partida(partida_id: int):
    return redirect(
        url_for("chesslab.ver_partida", partida_id=partida_id), code=303
    )


def _datos() -> dict[str, object]:
    """Campos del formulario o del cuerpo JSON, sin distinguir el origen."""
    if request.is_json:
        datos = request.get_json(silent=True)
        return datos if isinstance(datos, dict) else {}
    return request.form  # type: ignore[return-value]


def _quiere_json() -> bool:
    """True si el cliente pidió JSON (API, sondeo o fetch)."""
    return request.is_json or request.accept_mimetypes.best == "application/json"


def _progreso_json(progreso: ProgresoAnalisis) -> dict[str, object]:
    return {
        "estado": progreso.estado.value,
        "hechas": progreso.hechas,
        "total": progreso.total,
        "porcentaje": progreso.porcentaje,
        "error": progreso.error,
    }


def _jugada_json(jugada: Jugada) -> dict[str, object]:
    return {
        "numero": jugada.numero,
        "color": jugada.color.value,
        "san": jugada.san,
        "origen": jugada.movimiento.origen.notacion,
        "destino": jugada.movimiento.destino.notacion,
        "promocion": (
            jugada.movimiento.promocion.LETRA
            if jugada.movimiento.promocion is not None
            else None
        ),
        "evaluacion": jugada.evaluacion,
        "error": (
            {
                "tipo": jugada.error.tipo.value,
                "perdida": jugada.error.perdida,
            }
            if jugada.error is not None
            else None
        ),
    }


def _ejercicio_json(ejercicio: Ejercicio) -> dict[str, object]:
    return {
        "id": ejercicio.id,
        "fen": ejercicio.fen,
        "mejor_jugada": ejercicio.mejor_jugada.notacion,
        "indice_intervalo": ejercicio.indice_intervalo,
        "intervalo_dias": ejercicio.intervalo_dias,
        "proxima_revision": ejercicio.proxima_revision.isoformat(),
        "racha": ejercicio.racha,
    }


def _apertura_json(apertura: Apertura | None) -> dict[str, object] | None:
    if apertura is None:
        return None
    return {
        "eco": apertura.eco,
        "nombre": apertura.nombre,
        "padre_id": apertura.padre_id,
    }


# ----------------------------------------------------------------------
# Partidas
# ----------------------------------------------------------------------
@bp.get("/")
def index():
    """Listado de partidas, de la más reciente a la más antigua."""
    controlador = _controlador()
    return render_template(
        "index.html",
        partidas=controlador.listar_partidas(),
        pendientes=len(controlador.pendientes()),
        progreso=controlador.resumen_progreso(),
    )


@bp.post("/partidas")
def crear_partida():
    """Crea una partida desde la posición inicial y va a verla.

    Con ``modo=bot`` (más ``color`` y ``nivel``) la partida se abre lista para
    jugar contra el bot: la vista recibe el color del bot y su nivel.
    """
    datos = _datos()
    partida = _controlador().crear_partida()
    if _quiere_json():
        return jsonify(id=partida.id, estado=partida.estado.value), 201
    if str(datos.get("modo") or "").strip().lower() == "bot":
        jugador = validation.color_jugador(datos.get("color"))
        nivel = validation.nivel_bot(datos.get("nivel"))
        bot = "negro" if jugador == "blanco" else "blanco"
        flash(f"Partida contra el bot (nivel {nivel}). Juegas con {jugador}s.", "ok")
        return redirect(
            url_for("chesslab.ver_partida", partida_id=partida.id, bot=bot, nivel=nivel),
            code=303,
        )
    flash("Partida creada. Juegan las blancas.", "ok")
    return _ir_a_partida(partida.id)


# ----------------------------------------------------------------------
# Importación CSV
# ----------------------------------------------------------------------
@bp.get("/importar")
def importar():
    """Formulario vacío; la vista previa aparece tras enviar el CSV."""
    return render_template("importar.html", csv_texto="", partidas=None)


@bp.post("/importar")
def previsualizar_importacion():
    """Valida el CSV y muestra qué se importaría, sin escribir nada todavía."""
    texto = _texto_csv(_datos())
    partidas = _leer_csv()(texto, hoy=_hoy_csv())
    if _quiere_json():
        return jsonify(
            partidas=[
                {
                    "clave": partida.clave,
                    "fecha": partida.fecha.isoformat(),
                    "fen": partida.fen,
                    "jugadas": len(partida.movimientos),
                }
                for partida in partidas
            ]
        )
    return render_template("importar.html", csv_texto=texto, partidas=partidas)


@bp.post("/importar/confirmar")
def confirmar_importacion():
    """Crea las partidas con el controlador; si una falla, deshace las creadas.

    La fecha de cada partida se toma del CSV (o del ``hoy`` inyectado si la fila
    la deja vacía) y se pasa a ``crear_partida``, que la normaliza a
    ``datetime``. Así la importación conserva la fecha original.
    """
    texto = str(_datos().get("csv_texto") or "")
    partidas = _leer_csv()(texto, hoy=_hoy_csv())
    leer = _leer_fen()
    if leer is None:
        raise ErrorDominio("No se puede importar: falta el lector de FEN.")

    creadas: list[int] = []
    try:
        for importada in partidas:
            tablero, turno = leer(importada.fen)
            partida = _controlador().crear_partida(
                tablero, turno, fecha=importada.fecha
            )
            creadas.append(partida.id)
            for movimiento in importada.movimientos:
                _controlador().mover(
                    partida.id,
                    movimiento.origen,
                    movimiento.destino,
                    movimiento.promocion,
                )
    except Exception:
        for partida_id in creadas:
            _controlador().eliminar_partida(partida_id)
        raise

    if _quiere_json():
        return jsonify(importadas=len(creadas), ids=creadas), 201
    flash(f"Importadas {len(creadas)} partida(s).", "ok")
    return redirect(url_for("chesslab.index"), code=303)


@bp.get("/partidas/<int:partida_id>")
def ver_partida(partida_id: int):
    """Tablero 3D, historial, jugadas legales y estado del análisis."""
    partida = _partida(partida_id)
    ultima = partida.ultima_jugada
    bot = str(request.args.get("bot") or "").strip().lower()
    bot = bot if bot in {"blanco", "negro"} else ""
    try:
        nivel = validation.nivel_bot(request.args.get("nivel"))
    except EntradaInvalidaError:
        nivel = 2
    return render_template(
        "partida.html",
        bot=bot,
        nivel_bot=nivel,
        partida=partida,
        numero=_numero_visible(partida_id),
        estado=estado_para_json(partida),
        tablero=tablero_para_plantilla(
            partida.tablero,
            partida.turno,
            ultima.movimiento if ultima is not None else None,
        ),
        progreso=_controlador().estado_analisis(partida_id),
        aperturas=_controlador().catalogo_aperturas().todas(),
    )


@bp.get("/partidas/<int:partida_id>/estado")
def estado_partida(partida_id: int):
    """Instantánea JSON que consume el tablero 3D después de cada jugada.

    La vista no calcula reglas: pinta lo que devuelve esta ruta. Incluye la
    posición, el turno, los movimientos legales, el historial y las capturas.
    """
    return jsonify(estado_para_json(_partida(partida_id)))


@bp.get("/exportar/<int:partida_id>")
def exportar(partida_id: int):
    """Descarga la partida en PGN o, con ``?formato=json``, como JSON.

    El PGN es el formato por defecto. El nombre del archivo adjunto usa el id,
    que es estable, y no el número visible, que se renumera al borrar partidas.
    """
    partida = _partida(partida_id)
    pgn = _exportar_pgn()(partida)

    formato = str(request.args.get("formato", "pgn")).strip().lower()
    if formato == "json" or (formato == "pgn" and _quiere_json()):
        return jsonify(
            id=partida.id,
            fecha=partida.fecha.isoformat(),
            estado=partida.estado.value,
            resultado=partida.resultado,
            apertura=_apertura_json(partida.apertura),
            jugadas=[_jugada_json(jugada) for jugada in partida.jugadas],
            pgn=pgn,
        )
    if formato != "pgn":
        raise EntradaInvalidaError(
            f"Formato de exportación inválido: {formato!r}. Use pgn o json."
        )

    return Response(
        pgn,
        mimetype="application/x-chess-pgn",
        headers={
            "Content-Disposition": f'attachment; filename="partida-{partida_id}.pgn"'
        },
    )


@bp.post("/partidas/<int:partida_id>/jugada")
@bp.post("/partidas/<int:partida_id>/mover")
def mover(partida_id: int):
    """Aplica una jugada; una ilegal devuelve 400 sin tocar la partida.

    ``/mover`` es el nombre que usan las plantillas; ``/jugada`` es el alias de
    la guía, con el mismo comportamiento.
    """
    datos = _datos()
    origen = validation.casilla(datos.get("origen"), "Casilla de origen")
    destino = validation.casilla(datos.get("destino"), "Casilla de destino")
    promocion = validation.promocion(datos.get("promocion"))

    jugada = _controlador().mover(partida_id, origen, destino, promocion)
    if _quiere_json():
        return jsonify(jugada=_jugada_json(jugada)), 200
    flash(f"Jugada {jugada.san}.", "ok")
    return _ir_a_partida(partida_id)


@bp.post("/partidas/<int:partida_id>/deshacer")
def deshacer(partida_id: int):
    """Retira la última jugada y la persiste; sin jugadas no es un error."""
    movimiento = _controlador().deshacer(partida_id)
    if _quiere_json():
        return jsonify(
            deshecho=movimiento.notacion if movimiento is not None else None
        ), 200
    if movimiento is None:
        flash("No hay jugadas que deshacer.", "ok")
    else:
        flash(f"Jugada {movimiento.notacion} deshecha.", "ok")
    return _ir_a_partida(partida_id)


@bp.post("/partidas/<int:partida_id>/apertura")
def asignar_apertura(partida_id: int):
    """Asigna a la partida una apertura del catálogo ECO."""
    eco = str(_datos().get("eco") or "").strip().upper()
    if not eco:
        raise EntradaInvalidaError("Falta el código ECO de la apertura.")
    partida = _controlador().asignar_apertura(partida_id, eco)
    if _quiere_json():
        return jsonify(
            id=partida.id, apertura=_apertura_json(partida.apertura)
        ), 200
    flash(f"Apertura {partida.apertura.eco}: {partida.apertura.nombre}.", "ok")
    return _ir_a_partida(partida_id)


@bp.post("/partidas/<int:partida_id>/abandonar")
def abandonar(partida_id: int):
    """Abandona la partida (por defecto, el bando al que le toca mover)."""
    color = validation.color_opcional(_datos().get("color"))
    partida = _controlador().abandonar(partida_id, color)
    if _quiere_json():
        return jsonify(
            estado=partida.estado.value,
            resultado=partida.resultado,
            ganador=partida.ganador.value if partida.ganador is not None else None,
        ), 200
    flash("Partida abandonada.", "ok")
    return _ir_a_partida(partida_id)


@bp.post("/partidas/<int:partida_id>/analizar")
def analizar(partida_id: int):
    """Lanza el análisis en segundo plano y responde sin esperar a que acabe."""
    progreso = _controlador().analizar(partida_id)
    if _quiere_json():
        return jsonify(_progreso_json(progreso)), 202
    flash("Análisis lanzado. Actualiza para ver el avance.", "ok")
    return _ir_a_partida(partida_id)


@bp.get("/partidas/<int:partida_id>/analisis")
def estado_analisis(partida_id: int):
    """Progreso del análisis en JSON (lo consulta la vista mientras corre)."""
    _partida(partida_id)  # 404 si la partida no existe
    progreso = _controlador().estado_analisis(partida_id)
    return jsonify(_progreso_json(progreso))


@bp.post("/partidas/<int:partida_id>/eliminar")
def eliminar(partida_id: int):
    """Borra la partida; si ya no estaba, 404."""
    if not _controlador().eliminar_partida(partida_id):
        raise NoEncontradoError(f"No existe la partida {partida_id}.")
    if _quiere_json():
        return jsonify(eliminada=True, id=partida_id), 200
    flash("Partida eliminada.", "ok")
    return redirect(url_for("chesslab.index"), code=303)


# ----------------------------------------------------------------------
# Bot, sugerencias, mapa de calor y análisis por jugada
# ----------------------------------------------------------------------
def _profundidad(valor: object, defecto: int = 2) -> int:
    texto = str(valor or "").strip()
    if not texto:
        return defecto
    if texto not in {"1", "2", "3"}:
        raise EntradaInvalidaError("La profundidad debe ser 1, 2 o 3.")
    return int(texto)


@bp.post("/partidas/<int:partida_id>/bot")
def jugar_bot(partida_id: int):
    """El bot juega por el bando al que le toca; devuelve su jugada en JSON."""
    nivel = validation.nivel_bot(_datos().get("nivel"))
    jugada = _controlador().jugar_bot(partida_id, nivel)
    return jsonify(jugada=_jugada_json(jugada) if jugada is not None else None)


@bp.get("/partidas/<int:partida_id>/sugerencia")
def sugerencia(partida_id: int):
    """Mejor jugada del motor para quien mueve."""
    resultado = _controlador().sugerir(
        partida_id, _profundidad(request.args.get("profundidad"))
    )
    if resultado is None:
        return jsonify(sugerencia=None)
    movimiento, valor = resultado
    return jsonify(
        sugerencia={
            "origen": movimiento.origen.notacion,
            "destino": movimiento.destino.notacion,
            "evaluacion": valor,
        }
    )


@bp.get("/partidas/<int:partida_id>/mapa-calor")
def mapa_calor(partida_id: int):
    """Valor de cada destino: de la pieza ``?origen=e2`` o de todo el tablero."""
    origen = request.args.get("origen")
    origen = validation.casilla(origen, "Casilla de origen") if origen else None
    puntos = _controlador().mapa_calor(
        partida_id, origen, _profundidad(request.args.get("profundidad"))
    )
    valores = [valor for _, _, valor in puntos]
    bajo, alto = (min(valores), max(valores)) if valores else (0, 0)
    return jsonify(
        origen=origen,
        casillas=[
            {
                "origen": desde,
                "destino": destino,
                "valor": valor,
                "relativo": 0.5 if alto == bajo else round((valor - bajo) / (alto - bajo), 3),
            }
            for desde, destino, valor in puntos
        ],
    )


@bp.get("/partidas/<int:partida_id>/jugadas/<int:indice>/mejor")
def mejor_alternativa(partida_id: int, indice: int):
    """Lo que el motor habría jugado en lugar de la jugada ``indice``."""
    resultado = _controlador().mejor_alternativa(partida_id, indice)
    if resultado is None:
        return jsonify(mejor=None)
    movimiento, valor = resultado
    return jsonify(
        mejor={
            "origen": movimiento.origen.notacion,
            "destino": movimiento.destino.notacion,
            "evaluacion": valor,
        }
    )


@bp.get("/partidas/<int:partida_id>/analisis/jugadas")
def analisis_jugadas(partida_id: int):
    """Resultado del análisis jugada a jugada y el resumen por tipo de error."""
    partida = _partida(partida_id)
    jugadas = []
    resumen = {"buena": 0, "imprecision": 0, "error": 0, "error_grave": 0}
    analizadas = 0
    for indice, jugada in enumerate(partida.jugadas):
        if jugada.evaluacion is not None:
            analizadas += 1
            resumen[jugada.error.tipo.value if jugada.error else "buena"] += 1
        datos = _jugada_json(jugada)
        datos["indice"] = indice
        jugadas.append(datos)
    return jsonify(analizada=analizadas > 0, jugadas=jugadas, resumen=resumen)


# ----------------------------------------------------------------------
# Aperturas y progreso
# ----------------------------------------------------------------------
@bp.get("/aperturas")
def aperturas():
    """Catálogo ECO como familias (raíces) y sus variantes directas."""
    catalogo = _controlador().catalogo_aperturas()
    return render_template(
        "aperturas.html",
        catalogo=catalogo,
        raices=catalogo.raices(),
    )


@bp.get("/progreso")
def progreso():
    """Resumen de errores por tipo y apertura, con el Elo estimado."""
    resumen = _controlador().resumen_progreso()
    if _quiere_json():
        return jsonify(resumen.como_dict())
    return render_template("progreso.html", resumen=resumen)


# ----------------------------------------------------------------------
# Entrenamiento
# ----------------------------------------------------------------------
@bp.get("/entrenar")
def entrenar():
    """Ejercicios que tocan repasar hoy, con su tablero si se puede leer."""
    pendientes = _controlador().pendientes()
    leer = _leer_fen()
    ejercicios = []

    for ejercicio in pendientes:
        tablero = None
        if leer is not None:
            try:
                posicion, turno = leer(ejercicio.fen)
            except ErrorDominio:
                # Un FEN guardado mal no debe tumbar toda la página: se muestra
                # el texto y se deja el resto del mazo utilizable.
                tablero = None
            else:
                tablero = tablero_para_plantilla(posicion, turno)
        ejercicios.append({"ejercicio": ejercicio, "tablero": tablero})

    return render_template(
        "entrenar.html",
        ejercicios=ejercicios,
        hay_lector_fen=leer is not None,
    )


@bp.post("/entrenar/<int:ejercicio_id>/respuesta")
@bp.post("/entrenar/<int:ejercicio_id>")
def responder_ejercicio(ejercicio_id: int):
    """Registra la respuesta de un ejercicio y reprograma su repaso.

    ``/entrenar/<id>`` es la ruta del formulario; ``/respuesta`` es el alias de
    la guía, con el mismo comportamiento.
    """
    datos = _datos()
    intento = validation.movimiento(
        datos.get("origen"),
        datos.get("destino"),
        datos.get("promocion"),
    )
    acierto, intervalo, ejercicio = _controlador().responder(ejercicio_id, intento)

    if _quiere_json():
        return jsonify(
            acierto=acierto,
            intervalo_dias=intervalo,
            ejercicio=_ejercicio_json(ejercicio),
        ), 200

    if acierto:
        flash(
            f"Correcto. Próximo repaso en {intervalo} día(s).",
            "ok",
        )
    else:
        flash(
            f"Fallaste. La mejor jugada era {ejercicio.mejor_jugada.notacion}. "
            f"Vuelve a repasarlo en {intervalo} día(s).",
            "error",
        )
    return redirect(url_for("chesslab.entrenar"), code=303)

# Capa de interfaz (Flask)

Documento de trabajo de Alejandro. Describe las rutas, la inyección del
controlador, la validación y lo que falta para conectar el almacenamiento real.

## Principio

`app/interface/` **no mueve piezas ni escribe en la base**: valida el texto que
llega del formulario y delega en `PartidaController`. El controlador se inyecta
en `crear_app(controlador, leer_fen=...)`; así la misma interfaz se prueba con
`FakeStorage`, corre con `MemoriaStorage` y, cuando exista `Apertura`, usará
`SQLiteStorage` sin cambiar una ruta.

```text
main.py ── arma ──> storage + PartidaController + crear_app
                              │
                    app/interface/routes.py
                              │
                    PartidaController (business_logic)
```

## Fábrica

`app/interface/app.py`:

- `crear_app(controlador, leer_fen=None)` registra el *blueprint* y guarda el
  controlador y el lector de FEN en `app.extensions`.
- `leer_fen` es opcional: solo se usa para dibujar el tablero de los ejercicios.
  Si falta, la página muestra el FEN como texto.
- La `SECRET_KEY` sale de `CHESSLAB_SECRET_KEY`; si no está, usa un valor fijo
  de desarrollo (Flask la necesita para `flash`).

## Rutas

| Método | Ruta | Acción |
|---|---|---|
| `GET` | `/` | Lista de partidas y número de ejercicios pendientes. |
| `POST` | `/partidas` | Crea una partida desde la posición inicial. |
| `GET` | `/partidas/<id>` | Tablero, jugadas legales, historial y análisis. |
| `POST` | `/partidas/<id>/mover` | Aplica una jugada. |
| `POST` | `/partidas/<id>/abandonar` | Abandona (color opcional). |
| `POST` | `/partidas/<id>/analizar` | Lanza el análisis en segundo plano. |
| `GET` | `/partidas/<id>/analisis` | Progreso del análisis en JSON. |
| `POST` | `/partidas/<id>/eliminar` | Borra la partida. |
| `GET` | `/entrenar` | Ejercicios que tocan repasar hoy. |
| `POST` | `/entrenar/<id>` | Responde un ejercicio y lo reprograma. |

`POST` correcto responde `303` y redirige (POST/Redirect/GET): recargar no
repite la jugada. Las peticiones con `Accept: application/json` o cuerpo JSON
reciben JSON en la misma ruta; es lo que usa el sondeo del análisis.

## Errores

El mapeo vive en un solo sitio (`app/interface/app.py`):

| Excepción | HTTP |
|---|---|
| `NoEncontradoError` | 404 |
| `EntradaInvalidaError` (incluye `JugadaIlegalError` y `PartidaTerminadaError`) | 400 |
| `ErrorDominio` | 400 |
| Ruta inexistente / método incorrecto | 404 / 405 |

Si el cliente pide JSON, el error también es JSON (`{"error": ..., "codigo": ...}`).

## Validación

`app/interface/validation.py` comprueba forma, no reglas de ajedrez:

- casillas `a1`–`h8` (normaliza mayúsculas y espacios),
- promoción vacía o `Q/R/B/N` (también acepta `D/T/A/C` en español),
- color opcional para abandonar.

El controlador y `Movimiento` vuelven a validar, así que un dato raro no pasa
aunque la interfaz lo dejara escapar.

## Tablero y plantillas

`app/interface/tablero.py` convierte `Tablero` + `Color` en filas de celdas para
Jinja: glifo Unicode, casilla clara/oscura, última jugada resaltada y aviso de
jaque. Las blancas se dibujan abajo.

Plantillas: `base.html`, `index.html`, `partida.html`, `entrenar.html`,
`error.html` y el macro `_tablero.html`. La hoja de estilos está en
`app/interface/static/style.css`.

La vista de partida sondea `GET /partidas/<id>/analisis` cada segundo mientras
el estado es `en curso` y recarga al terminar. No bloquea la petición que lanzó
el análisis.

## Almacenamiento de desarrollo

`app/persistence/memoria.py` implementa `BaseStorage` en diccionarios con el
mismo contrato que los adaptadores reales: *upsert*, `NoEncontradoError`,
copias profundas, partidas de la más reciente a la más antigua y pendientes
ordenados por `(proxima_revision, indice_intervalo, id)`.

`main.py` arma `MemoriaStorage` + `PartidaController` + `crear_app` y permite
ejecutar la aplicación hoy:

```powershell
python main.py
```

Los datos se pierden al reiniciar. Cuando `Apertura` exista, se cambia
`MemoriaStorage` por `SQLiteStorage` en `crear_controlador`.

## Pruebas

`tests/test_interface_routes.py` usa `Flask.test_client()`, un `PartidaController`
real y `FakeStorage`. Cubre:

- índice vacío y con partidas,
- crear partida,
- mover legal, ilegal y con casilla inválida (400),
- mover y errores en JSON,
- abandonar y eliminar,
- 404 de partida inexistente,
- análisis en segundo plano y su JSON,
- entrenamiento: listar, acertar, fallar, respuesta ilegal y JSON.

`tests/test_persistence_memoria.py` cubre el contrato de `MemoriaStorage`.

## Pendientes

1. `Apertura` y `Partida.apertura_id`: únicos bloqueos para `SQLiteStorage`,
   `JsonStorage` y el `main.py` de producción.
2. Esquema del CSV de importación.
3. Decidir si se añade protección CSRF (requiere una dependencia nueva o un
   token propio); hoy no hay autenticación ni formularios sensibles.
4. `FenCodec`: decidir si el lector/escritor de FEN sube a `ports.py`.

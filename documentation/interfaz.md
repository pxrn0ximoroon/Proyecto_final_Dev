# Capa de interfaz (Flask)

Documento de trabajo de Alejandro. Describe las rutas, la inyección del
controlador, la validación, el visor 3D y la importación CSV.

## Principio

`app/interface/` **no mueve piezas ni escribe en la base**: valida el texto que
llega del formulario y delega en `PartidaController`. El controlador se inyecta
en `crear_app(controlador, leer_fen=..., leer_csv=..., exportar_pgn=...)`; así
la misma interfaz se prueba con `FakeStorage` y corre con `SQLiteStorage`,
`JsonStorage` o `MemoriaStorage` sin cambiar una ruta.

```text
main.py ── arma ──> storage + PartidaController + crear_app
                              │
                    app/interface/routes.py
                              │
                    PartidaController (business_logic)
```

## Fábrica

`app/interface/app.py`:

- `crear_app(controlador, leer_fen=None, leer_csv=None, exportar_pgn=None)`
  registra el *blueprint* y guarda el controlador y los colaboradores en
  `app.extensions`.
- `leer_fen` es opcional: solo se usa para dibujar el tablero de los ejercicios.
  Si falta, la página muestra el FEN como texto.
- `exportar_pgn` también es opcional. Si falta, `GET /exportar/<id>` responde
  400 con un aviso; `main.py` inyecta `persistence.pgn_io.exportar_pgn` para que
  la interfaz no importe la capa de persistencia.
- La `SECRET_KEY` sale de `CHESSLAB_SECRET_KEY`; si no está, usa un valor fijo
  de desarrollo (Flask la necesita para `flash`).

## Rutas

| Método | Ruta | Acción |
|---|---|---|
| `GET` | `/` | Lista de partidas, apertura, ejercicios pendientes y resumen de progreso. |
| `POST` | `/partidas` | Crea una partida desde la posición inicial. |
| `GET` | `/partidas/<id>` | Visor 3D, historial, análisis, exportar y formulario de apertura. |
| `GET` | `/partidas/<id>/estado` | Instantánea JSON del estado para el visor. |
| `POST` | `/partidas/<id>/mover` | Aplica una jugada. |
| `POST` | `/partidas/<id>/jugada` | Alias de `/mover`, con el mismo comportamiento. |
| `POST` | `/partidas/<id>/deshacer` | Retira y persiste la última jugada. |
| `POST` | `/partidas/<id>/apertura` | Asigna una apertura del catálogo ECO (`eco`). |
| `POST` | `/partidas/<id>/abandonar` | Abandona (color opcional). |
| `POST` | `/partidas/<id>/analizar` | Lanza el análisis en segundo plano. |
| `GET` | `/partidas/<id>/analisis` | Progreso del análisis en JSON. |
| `POST` | `/partidas/<id>/eliminar` | Borra la partida. |
| `GET` | `/exportar/<id>` | Descarga PGN (o JSON con `?formato=json`). |
| `GET` | `/importar` | Formulario de importación CSV. |
| `POST` | `/importar` | Valida el CSV y muestra la vista previa. |
| `POST` | `/importar/confirmar` | Crea las partidas de la vista previa. |
| `GET` | `/aperturas` | Catálogo ECO con sangría por profundidad. |
| `GET` | `/progreso` | Tarjetas de Elo/actividad y errores por tipo/apertura. |
| `GET` | `/entrenar` | Ejercicios que tocan repasar hoy. |
| `POST` | `/entrenar/<id>` | Responde un ejercicio y lo reprograma. |
| `POST` | `/entrenar/<id>/respuesta` | Alias de `/entrenar/<id>`, con el mismo comportamiento. |

`POST` correcto responde `303` y redirige (POST/Redirect/GET): recargar no
repite la jugada. Las peticiones con `Accept: application/json` o cuerpo JSON
reciben JSON en la misma ruta; es lo que usa el sondeo del análisis y el visor.
`GET /exportar/<id>` es la excepción: devuelve el archivo PGN como descarga,
salvo `?formato=json`. Un formato distinto de `pgn`/`json` es 400.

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

## Visor 3D y respaldo 2D

`partida.html` extiende `base_tablero.html` y carga los recursos locales de
`app/interface/static/`:

- `vendor/three.min.js` (Three.js r128, local).
- `vendor/OrbitControls.js` (0.128, asigna `THREE.OrbitControls`).
- `js/tablero3d.js` (escena, interacción, HUD, respaldo).
- `css/tablero3d.css` (paleta y layout).

No se usa CDN, Tailwind ni Google Fonts. El estado inicial se incrusta en
`<script type="application/json" id="estado-inicial">` y `tablero3d.js` toma
después la fuente de verdad desde `GET /partidas/<id>/estado`.

### Reglas de la vista

- **Sin motor JS**: el navegador no calcula legalidad. `movimientos` llega del
  servidor (`PartidaController` / dominio) y el JS solo pinta destinos.
- **Arrastrar/click**: selecciona pieza propia, muestra círculos de destino y
  envía `POST /partidas/<id>/mover`.
- **Promoción**: si el destino tiene varias promociones (`Q/R/B/N`), abre modal;
  `Cancelar` o `Escape` cancela y refresca el estado.
- **Respaldo sin WebGL**: si WebGL no está disponible, se muestra
  `#tablero-fallback` con tablero plano y los mismos datos del estado.
- **Análisis**: sondea `GET /partidas/<id>/analisis` mientras el progreso está
  en curso y refresca al terminar. No bloquea la petición.
- **Deshacer**: `#btn-undo` se habilita cuando `historial` no está vacío. Envía
  `POST /partidas/<id>/deshacer`, refresca el estado y cierra el modal de fin si
  la partida vuelve a estar en curso. Sin jugadas el servidor responde 200 con
  `deshecho: null`; no se trata como error.
- **Exportar**: el enlace del HUD descarga `GET /exportar/<id>` en PGN.
- **Apertura**: el panel de acciones incluye un `select` con el catálogo ECO y
  lo envía a `POST /partidas/<id>/apertura`.

### Fluidez y avisos (2026-12-01)

- **Render bajo demanda**: `tablero3d.js` ya no dibuja en cada `requestAnimationFrame`
  cuando no hay cambios. El bucle se programa con `solicitarRender()` y se
  detiene al terminar animaciones, arrastre, órbita o bobbing de selección.
  Con la pestaña oculta se cancela el frame y se reanuda al volver.
- **Coste por fotograma**: `devicePixelRatio` se limita a 1,5, las sombras bajan
  a 1024² y `shadowMap.autoUpdate` se desactiva (solo se recalculan cuando
  cambia la escena, no al orbitar). El bucle usa un `Set` de grupos animados en
  lugar de recorrer todas las animaciones por cada pieza.
- **Cartel de turno**: `#status-text` reaparece al aplicar cada estado y se
  desvanece solo a los 4,6 s (`estado-oculto`). Así “Juegan las Blancas” no
  queda fijo en pantalla durante toda la partida.
- **Flashes del servidor**: `.mensajes-flotantes` (por ejemplo “Partida creada.
  Juegan las blancas.”) se cierran a los 5,2 s con transición y se eliminan del
  DOM. El aviso de error `#aviso` mantiene su autocierre de 4,2 s.
- `prefers-reduced-motion` ya desactiva animaciones y transiciones.

### Corrección de vista (2026-11-30)

- `Object3D.traverse` no acepta `thisArg`: el contorno de cada pieza usaba
  `this.contorno` dentro del callback y lanzaba `TypeError`, por lo que el
  tablero se dibujaba sin fichas. Ahora se captura `var self = this` y se usa
  `self.contorno`.
- La sombra de las piezas usa `PALETA.navy900` en vez de negro puro, para no
  introducir un color fuera de la paleta acordada.
- Se añadió un enlace visible **← Partidas** en el HUD superior y **Volver al
  listado** en el modal de fin de partida; antes solo existía el enlace
  `ChessLab` del *eyebrow*, poco visible.
- Regresión cubierta en `tests/test_interface_tablero3d.py` y verificada con
  Chrome + WebGL por CDP: sin excepciones, 32 piezas en el estado, botón de
  retorno visible y navegación efectiva al índice.
- Ambas plantillas base declaran `<link rel="icon" href="data:,">` para no
  pedir un `/favicon.ico` inexistente; el 404 desapareció en la verificación
  final.

## Estado JSON del tablero

`app/interface/tablero.py` expone `estado_para_json(partida)` con la forma que
consume el visor:

- Identidad/turno: `id`, `turno`, `turno_letra`, `turno_nombre`.
- Estado: `en_jaque`, `estado`, `resultado`, `terminada`, `ganador`,
  `ganador_nombre`.
- Posición: `filas` 8×8; `filas[0]` es rango 8. Cada celda tiene `notacion`,
  `codigo` FEN con caja, `pieza` Unicode, `color_pieza`, `oscura`, `resaltada`.
- Jugadas: `movimientos` legales con `origen`, `destino`, `promocion`,
  `notacion`, `san`; `ultima`; `historial`.
- Material: `capturadas` por color y `material` con ventaja, reconstruidos
  reproduciendo `partida.jugadas` sobre `partida.tablero_inicial` con
  `Tablero.aplicar`.

`tablero_para_plantilla` se mantiene para el respaldo/compatibilidad 2D.

## Numeración de partidas

La numeración es **solo de presentación** (`_numero_visible` en `routes.py`):
posición en `listar_partidas()` (1 = más reciente). No se persiste ni se
renumera en BD; al borrar, el listado recalcula los números. El detalle muestra
`Partida {{ numero }}`.

## Paleta

`tablero3d.css` usa exactamente la paleta acordada:

`--navy-900:#0B122C`, `--navy-800:#15213B`, `--slate-900:#0F172A`,
`--slate-800:#1E293B`, `--slate-700:#324154`, `--bg-light:#F9FAFC`,
`--white:#FFFFFF`, `--green-600:#05976A`, `--green-500:#11AB79`,
`--green-800:#0C7A5F`, `--green-50:#ECFDF5`, `--amber-600:#DA7606`,
`--amber-800:#BF6A0D`, `--amber-50:#FEFBEA`, `--gray-100:#F2F5FA`.

## Importación CSV

`/importar` acepta un archivo o texto pegado, valida con
`persistence.csv_io.leer_partidas_csv` y muestra una vista previa. Nada se
guarda hasta `POST /importar/confirmar`. La fecha que se usa para las filas sin
`fecha` se inyecta con `crear_app(..., hoy=...)`; en producción es
`date.today()` y en las pruebas una fecha fija, para que el resultado no dependa
del día en que se ejecute la suite. En la confirmación la interfaz usa
`PartidaController.crear_partida` + `mover`, así que las reglas siguen en el
dominio; si una jugada falla, borra las partidas ya creadas. La fecha original
del CSV no se conserva porque `crear_partida` fija la fecha actual (pendiente del
controlador).

## Almacenamiento

`main.py` arma `SQLiteStorage("data/chesslab.db")` + `PartidaController` +
`crear_app`; las partidas sobreviven al reinicio. El adaptador se elige con
`CHESSLAB_STORAGE`:

```powershell
python main.py                              # SQLite (por defecto)
$env:CHESSLAB_STORAGE="memoria"; python main.py   # volátil, para demo
$env:CHESSLAB_STORAGE="json"; python main.py      # archivo JSON portable
```

`CHESSLAB_DB` cambia la ruta. `app/persistence/memoria.py` sigue disponible
para pruebas y demos con el mismo contrato (*upsert*, `NoEncontradoError`,
copias profundas y orden de listados).

## Pruebas

- `tests/test_interface_routes.py`: rutas Flask con `PartidaController` real y
  `FakeStorage` (crear/mover/abandonar/eliminar/análisis/entrenamiento,
  errores HTML/JSON).
- `tests/test_interface_tablero3d.py`: estado JSON, códigos/celdas, turno,
  movimientos legales, última jugada, historial, capturas/material,
  promoción expandida, `/estado` 200/404, plantilla con estado embebido y
  assets locales sin CDN, respaldo/modales, enlace de retorno, favicon en
  ambas plantillas, numeración tras borrar, paleta CSS exacta, ausencia de
  motor en JS, autocierre de avisos, render bajo demanda y límites de calidad
  del 3D, además de `node --check`.
- `tests/test_persistence_memoria.py`: contrato de `MemoriaStorage`.
- `tests/test_interface_importar.py`: formulario, vista previa, archivo
  subido, JSON, confirmación, fecha inyectada y borrado completo si una jugada
  falla.
- `tests/test_interface_extensiones.py`: exportar (PGN/JSON/404/400), deshacer
  (persistente, sin jugadas, HTML/JSON), catálogo y asignación de apertura,
  progreso (HTML/JSON) y alias `/jugada` y `/respuesta`.
- `tests/test_persistence_aperturas.py`: siembra idempotente, enlace
  padre-hijo, actualización por ECO y padres inexistentes.
- `tests/test_persistence_pgn.py`: etiquetas, resultado, `SetUp`/`FEN`,
  numeración con negras, escapado y ancho de línea.
- `tests/test_main.py`: elección de almacenamiento, app con storage inyectado e
  inyección del exportador PGN.

## Pendientes

1. Confirmar el esquema del CSV de importación con Andrés.
2. Decidir si se añade protección CSRF (requiere dependencia nueva o token
   propio); hoy no hay autenticación ni formularios sensibles.
3. `FenCodec`: decidir si el lector/escritor de FEN sube a `ports.py`.
4. `crear_partida` no acepta fecha; la importación no conserva la del CSV.
5. Verificación visual WebGL cerrada: Chrome + SwiftShader por CDP sin
   excepciones ni 404, canvas activo, 32 piezas y retorno al listado; el
   usuario confirmó además las piezas y el enlace en el navegador local.

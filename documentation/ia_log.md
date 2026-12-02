# Registro IA

Sesión de trabajo de Alejandro sobre `persistence/` e `interface/`.

##  Persistencia base de partidas

Rama: `feat/persistencia-modelos` (base `origin/feat/entidades`, actualmente
`5327cc0`; el árbol es idéntico al de `7754071`, así que no hubo cambios de
código aguas arriba).

### Cambios

- `app/persistence/fen_io.py`: `leer_fen` / `escribir_fen`, con validación de
  filas, piezas, reyes, enroque, al paso, turno y contadores. Errores de entrada
  terminan en `FenInvalidoError`.
- `app/persistence/models.py`: tablas `aperturas`, `partidas`, `jugadas`,
  `errores` y `ejercicios`, con restricciones de integridad y borrado en cascada.
- `app/persistence/mappers.py`: conversión dominio ↔ ORM. Separa los campos de
  la fila (`datos_de_partida`) del historial (`jugadas_a_modelo`) para actualizar
  sin duplicar la identidad de `PartidaModelo` en la sesión.
- `app/persistence/partidas.py`: `PartidaRepositorio` con insertar/actualizar,
  obtener, listar y eliminar. Traduce fallos de SQLAlchemy a `ErrorDominio` y
  respeta `NoEncontradoError` del contrato.
- `documentation/persistencia.md`: decisiones de esquema y semántica del upsert.
- Pruebas nuevas: `tests/test_fen_io.py`, `tests/test_persistence_models.py`,
  `tests/test_persistence_mappers.py`, `tests/test_persistence_partidas.py`.



### Estado

Commit `afc1855` en `feat/persistencia-modelos`, pusheado a `origin`. La rama ya
está rebaseada sobre `origin/feat/entidades` (`5327cc0`, árbol idéntico al de
`7754071`), lista para revisión.



## Persistencia de ejercicios

Rama: `feat/persistencia-ejercicios`, creada desde `feat/persistencia-modelos`
con `origin/feat/motor` integrado por merge (`92b2596`, `1552b64`). No se tocó
ningún archivo de `business_logic`: los cambios propios son solo de
`persistence/`, `tests/` y `documentation/`.

### Cambios

- `app/persistence/mappers.py`: `datos_de_ejercicio`, `ejercicio_a_modelo`,
  `ejercicio_desde_modelo` y un parser privado de notación de coordenadas.
  La mejor jugada se guarda como `e2-e4` / `e7-e8=Q`, no como SAN, porque
  `Ejercicio` no guarda tablero. Los datos corruptos en la base se traducen a
  `ErrorDominio`, sin dejar escapar `TypeError` de `__post_init__`.
- `app/persistence/ejercicios.py`: `EjercicioRepositorio` con upsert, obtención,
  listado y `listar_pendientes(hasta)` ordenado igual que `Mazo.pendientes`.
- `tests/test_persistence_ejercicios.py`: 25 pruebas de mapeador y repositorio.
- `documentation/persistencia.md`: nuevo esquema de ejercicios y semántica del
  repositorio.


### Estado

Rama `feat/persistencia-ejercicios` lista para push en `origin` y `grupo8`.
El hash queda registrado en el historial de Git para no tener que reescribir
este archivo después de cada commit.



## REGISTRO IA

- Fecha: 2026-11-29
- Responsable: Alejandro (capas `persistence/` e `interface/`)
- Se terminó todo lo implementable sin tocar `business_logic/` ni los contratos
  congelados (`ports.py`, `errors.py`).
- Commit anterior: `afc1855`, pusheado a `origin/feat/persistencia-modelos`.
- Trabajo nuevo: persistencia de ejercicios en `feat/persistencia-ejercicios`,
  con 370 tests en verde (93 de persistencia con SQLAlchemy 2.0.58).
- Siguiente paso: pushear la rama y, cuando Andres entregue `Apertura` y
  `PartidaController`, completar adaptadores e interfaz.

##  Controlador integrado e interfaz Flask

Rama: `feat/persistencia-ejercicios`. Se integró `origin/feat/motor`
(`de794cf`) con merge `7662a5b`; no se modificó ningún archivo de
`business_logic/` por nuestra parte.

### Cambios

- `app/interface/__init__.py`, `app.py`, `routes.py`, `validation.py` y
  `tablero.py`: fábrica Flask, rutas de partidas y entrenamiento, validación de
  casillas/promoción/color y conversión del tablero a celdas para Jinja.
- `app/interface/templates/`: `base.html`, `index.html`, `partida.html`,
  `entrenar.html`, `error.html` y el macro `_tablero.html`.
- `app/interface/static/style.css`: tablero, formularios, tablas y panel de
  análisis.
- `app/persistence/memoria.py`: `MemoriaStorage`, adaptador completo en memoria
  con el mismo contrato que `BaseStorage` (upsert, copias profundas, orden de
  listados y `NoEncontradoError`).
- `main.py`: arma `MemoriaStorage` + `PartidaController` + `crear_app` e inyecta
  `leer_fen` / `escribir_fen` de `persistence/fen_io.py`.
- `tests/test_interface_routes.py` (18 pruebas) y
  `tests/test_persistence_memoria.py` (11 pruebas).
- `documentation/interfaz.md`: rutas, errores, validación y pendientes.
  `documentation/persistencia.md` y `README.md` actualizados.

### Decisiones

- Los `POST` de formulario responden `303` (POST/Redirect/GET); las peticiones
  con `Accept: application/json` o cuerpo JSON reciben JSON en la misma ruta.
- El controlador se inyecta en `crear_app`; la interfaz no importa SQLAlchemy
  ni `persistence`. `leer_fen` es opcional y solo se usa para dibujar
  ejercicios.
- `MemoriaStorage` no es un *stub* de `SQLiteStorage`: cumple el puerto para que
  el flujo completo sea ejecutable y probable. No sustituye la entrega con
  SQLite.
- No se añadió CSRF ni autenticación: no hay dependencias nuevas y el alcance
  actual no lo pedía. Queda anotado como pendiente.



## REGISTRO IA

- Fecha: 2026-11-30
- Responsable: Alejandro (capas `persistence/` e `interface/`)
- Merge de `origin/feat/motor` (`de794cf`) en `feat/persistencia-ejercicios`
  mediante `7662a5b`; sin cambios propios en `business_logic/`.
- Trabajo nuevo: interfaz Flask completa, `MemoriaStorage`, `main.py` de
  desarrollo y 29 pruebas nuevas.
- Verificación: **419 passed**; humo de `main.py` correcto.
- Desbloqueado: rutas de partidas, análisis asíncrono visible y entrenamiento.
- Bloqueado: `Apertura`, `Partida.apertura_id`, `FenCodec`, CSV y pin de
  SQLAlchemy.
- Push: `f80e2b6` y `f60d894` a `origin` y a `grupo8`, rama
  `feat/persistencia-ejercicios`. `main` del repositorio del grupo no se tocó.
- Revisión local: servidor en `http://127.0.0.1:5050/` con `MemoriaStorage`
  (los puertos 5000 y 5001 ya estaban ocupados por demos anteriores).
##  Port del visor 3D a la interfaz real

Rama: `feat/persistencia-ejercicios`. Trabajo solo en `app/interface/`,
`tests/` y `documentation/`; no se modificó `app/business_logic/`.

### Cambios

- `app/interface/tablero.py`: `estado_para_json` con posición 8×8 (`codigo`
  FEN con caja), turno, jaque, estado/resultado, movimientos legales,
  última jugada, historial, capturas y material reconstruido al reproducir
  `partida.jugadas` sobre `tablero_inicial`.
- `app/interface/routes.py`: `_numero_visible`, `ver_partida` pasa `numero`,
  `estado`, `tablero` y `progreso`; nueva ruta `GET /partidas/<id>/estado`.
- `app/interface/templates/`: `base_tablero.html` (shell full-bleed con
  Three.js local), `partida.html` (HUD 3D, estado JSON embebido, modales de
  promoción/fin, respaldo noscript/plano, botón deshacer deshabilitado),
  `index.html` con numeración secuencial y confirmación de renumeración.
- `app/interface/static/vendor/`: `three.min.js` r128 y `OrbitControls.js`
  0.128 vendorizados localmente (sin CDN).
- `app/interface/static/css/tablero3d.css`: paleta exacta acordada.
- `app/interface/static/js/tablero3d.js`: escena Three.js, arrastre/click,
  círculos de destino desde movimientos del servidor, promoción con cancelar,
  animación, HUD, respaldo 2D, sondeo de análisis; sin motor de ajedrez.
- `tests/test_interface_tablero3d.py`: 12 pruebas nuevas.

### Decisiones

- Numeración solo de presentación: se calcula al listar; no hay columna ni
  transacción de renumeración.
- El JS no reimplementa reglas: consume `movimientos` legales del endpoint de
  estado y envía jugadas al controlador.
- Promoción como `Q/R/B/N`; el modal tiene `Cancelar` y `Escape` limpia el
  estado pendiente.
- Insignia de jaque usa atributo `hidden` para evitar parpadeo antes de JS.
- `Deshacer` queda deshabilitado hasta que Andrés exponga el caso de uso en
  `PartidaController`.


## REGISTRO IA

- Fecha: 2026-11-30
- Responsable: Alejandro (capas `persistence/` e `interface/`)
- Trabajo: port del demo Three.js al visor real de partida, con estado JSON,
  ruta `/estado`, assets locales, respaldo 2D, numeración de presentación y
  12 pruebas nuevas.
- Sin cambios en `business_logic/`.
- Verificación: **431 passed**; `node --check` OK; humo HTTP real en 5051.
- Pendiente: revisión visual WebGL en navegador real; `Deshacer` depende de
  Andrés; no push hasta confirmación.

## Correcciones de vista del tablero 3D

Trabajo exclusivamente en `app/interface/` y `tests/`; sin tocar
`business_logic/` ni responsabilidades de Andrés.

### Bugs corregidos

- El tablero no mostraba fichas: `contorno.traverse` usaba `this.contorno`
  dentro del callback. `Object3D.traverse` no acepta `thisArg`, así que en
  modo estricto lanzaba `TypeError` al crear la primera pieza y `sincronizar3d`
  se detenía. Se captura `var self = this` y se usa `self.contorno`.
- La sombra usaba `0x000000`, fuera de la paleta acordada; ahora usa
  `PALETA.navy900` con transparencia.
- No había salida evidente del tablero: se añade botón/enlace visible
  **← Partidas** en el HUD superior y **Volver al listado** en el modal de fin.


## REGISTRO IA

- Fecha: 2026-11-30
- Responsable: Alejandro (capas `persistence/` e `interface/`)
- Trabajo: corrección de bugs de vista (piezas invisibles y salida al
  listado) y pruebas de regresión.
- Sin cambios en lógica de negocio ni en responsabilidades de Andrés.
- Verificación: **431 passed**, `node --check` OK, CDP/WebGL sin errores.
- Push posterior a esta corrección: quedó incluido en el push final a `origin` y `grupo8`.

## Cierre de revisión de vista

Se terminó la pasada de bugs de vista tras el commit `13b168c`.


## REGISTRO IA

- Fecha: 2026-11-30
- Responsable: Alejandro (capas `persistence/` e `interface/`)
- Trabajo: cierre de la revisión de vista; se corrige el 404 del favicon en
  ambas plantillas base y se añade una prueba de regresión.
- Sin cambios en `business_logic/` ni en responsabilidades de Andrés.
- Sin dependencias nuevas.
- Verificación: **432 passed**, `node --check` OK, CDP/WebGL sin errores ni
  404, retorno al listado comprobado y confirmación humana positiva.
- Decisión importante: el usuario pidió subir los cambios a ambos repositorios.
  Se pushearon `13b168c`, `6e71bd5` y `325bfc2` desde `71145c1` a `origin` y
  `grupo8` en `feat/persistencia-ejercicios`. ambos remotos quedaron en el
  mismo SHA.

## Push final de los correctivos

Tras la confirmación explícita del usuario se subieron los tres commits
locales posteriores a `71145c1`:

- `13b168c`: piezas 3D visibles y salida al listado.
- `6e71bd5`: fix del favicon en ambas plantillas base.
- `325bfc2`: registro de la decisión y cierre visual.

Verificado con `git ls-remote`: `origin` y `grupo8` apuntan al mismo SHA en
`feat/persistencia-ejercicios`.

## REGISTRO IA

- Fecha: 2026-11-30
- Responsable: Alejandro (capas `persistence/` e `interface/`)
- Trabajo: push autorizado de los cambios correctivos a los dos remotos.
- Sin cambios de código ni de lógica de negocio en esta última tarea; solo se
  actualizó el registro documental.
- Verificación: `git status` limpio y `git ls-remote` igual en ambos remotos.

## Persistencia real, importación CSV y cierre de pendientes propios

Trabajo en `app/persistence/`, `app/interface/`, `main.py`, `tests/`,
`requirements.txt` y documentación. **Sin cambios en `app/business_logic/`.**

### Entregado

- `app/persistence/sqlite.py`: `SQLiteStorage` une `PartidaRepositorio` y
  `EjercicioRepositorio` detrás de `BaseStorage`; crea el esquema al instanciar,
  acepta ruta, `":memory:"` o un `Engine`, usa `StaticPool` para memoria y
  `cerrar()` libera solo el motor propio.
- `app/persistence/json_store.py`: `JsonStorage` sobre un archivo JSON con
  escritura atómica (`.tmp` + `replace`), ids propios, *upsert*, copias frescas
  y reconstrucción de partidas reproduciendo jugadas desde el FEN inicial.
- `app/persistence/csv_io.py`: lector CSV provisional que valida cabeceras,
  agrupa por `partida`, ordena por `orden`, valida fecha/FEN/casillas/promoción
  y traduce todo a `CsvInvalidoError`.
- `main.py`: `SQLiteStorage("data/chesslab.db")` por defecto;
  `CHESSLAB_STORAGE=memoria|json` y `CHESSLAB_DB` permiten demo y pruebas.
- Interfaz: `GET/POST /importar` (vista previa) y `POST /importar/confirmar`
  (crea con `crear_partida` + `mover`; si una jugada falla, borra las partidas
  ya creadas). Enlace **Importar** en la navegación y plantilla nueva.
- `requirements.txt`: `SQLAlchemy==2.0.58`; README y documentación actualizados.
- Tests nuevos: `test_persistence_sqlite.py`, `test_persistence_json.py`,
  `test_persistence_csv.py`, `test_interface_importar.py`, `test_main.py`.





##  Integración de aperturas, deshacer, exportar y progreso

Trabajo sobre `feat/integracion-v1`, creada desde `origin/feat/aperturas-progreso`
(`9947bd9`). **Sin cambios en `app/business_logic/`**: se consume tal cual el
trabajo de Andrés. Todo lo nuevo está en `app/persistence/`, `app/interface/`,
`main.py`, `tests/` y documentación.

### Entregado

- `app/persistence/aperturas.py`: catálogo semilla de 26 aperturas ECO y
  `AperturaRepositorio`. Traduce ECO <-> `id` entero, enlaza padres por ECO sin
  depender del orden y la siembra es idempotente.
- `SQLiteStorage`, `JsonStorage` y `MemoriaStorage` siembran el catálogo y
  responden `listar_aperturas()`/`obtener_apertura(eco)`; una partida con
  `apertura` resuelve su ECO al `id` real al guardar. `JsonStorage` mantiene la
  compatibilidad con archivos anteriores sin la colección `aperturas`.
- `app/persistence/pgn_io.py`: `exportar_pgn` con etiquetas obligatorias,
  `ECO`/`Opening`, `SetUp`/`FEN` para posiciones no estándar y líneas de 80
  columnas.
- `pedido GET /exportar/<id>`: descarga PGN por defecto y JSON con
  `?formato=json`; un formato distinto es 400. El exportador se inyecta desde
  `main.py` para no invertir la dependencia.
- Rutas nuevas: `POST /partidas/<id>/deshacer`,
  `POST /partidas/<id>/apertura`, `GET /aperturas` y `GET /progreso`; alias
  `POST /partidas/<id>/jugada` y `POST /entrenar/<id>/respuesta`.
- Interfaz: botón **Deshacer** cableado (POST, refresco, habilitado según
  historial y cierre del modal de fin), enlace **Exportar PGN**, formulario de
  apertura, columnas y resumen de Elo en el listado, y navegación a
  **Aperturas** y **Progreso** con sus plantillas.
- Fix de fecha CSV: `leer_partidas_csv(texto, *, hoy=None)` y
  `crear_app(..., hoy=...)`; las filas sin `fecha` ya no dependen del día real y
  la suite es determinista.
- Tests nuevos: `test_persistence_aperturas.py`, `test_persistence_pgn.py` y
  `test_interface_extensiones.py`; ampliados mappers, partidas, SQLite, JSON,
  memoria y `test_main.py`.



##  Revisión final: 3D fluido, avisos y robustez de entrada

Revisión de las capas `persistence/` e `interface/` sobre `main` (`f871a62`).
Sin cambios en `app/business_logic/` ni en los contratos congelados.

### Cambios

- `app/interface/static/js/tablero3d.js`:
  - Render bajo demanda: `solicitarRender()` programa el bucle solo si hay
    trabajo; se detiene al quedar quieto y se pausa con la pestaña oculta.
  - `devicePixelRatio` limitado a 1,5, sombras a 1024² y
    `shadowMap.autoUpdate = false` (solo se recalculan al cambiar la escena).
  - Sustituido `animaciones.some` por un `Set` de grupos animados; el bobbing
    solo toca la pieza seleccionada y las que aún se están reposicionando.
  - El cartel `#status-text` se desvanece a los 4,6 s y reaparece en cada
    estado nuevo (jugada, jaque o final).
  - `.mensajes-flotantes` se cierra a los 5,2 s con transición y se elimina del
    DOM, en vez de quedarse fijo durante toda la partida.
- `app/interface/static/css/tablero3d.css`: transiciones de salida para
  `.estado-linea` y `.mensajes-flotantes`, respetando `prefers-reduced-motion`.
- `app/interface/validation.py`: los campos JSON no textuales (números, listas,
  objetos) se normalizan y devuelven 400; antes podían provocar un 500 por
  llamar a `.strip()` sobre un tipo que no era `str`.
- Docstrings obsoletos corregidos en `persistence/sqlite.py`, `memoria.py`,
  `ejercicios.py`, `models.py`, `partidas.py` y `mappers.py` (el catálogo de
  aperturas ya existe y está integrado).
- Pruebas nuevas: autocierre de avisos, rasgos de rendimiento del 3D y entrada
  JSON mal tipada. Documentación de interfaz y README actualizados.



## REGISTRO IA

- Fecha: 2026-12-01
- Responsable: Alejandro (capas `persistence/` e `interface/`)
- Revisión completa de lo propio; sin tocar `business_logic/`.
- 3D más fluido (render bajo demanda, sombras y píxeles ajustados) y avisos que
  se autocierran; bug de JSON mal tipado corregido.
- Verificación: **590 passed** en Python 3.12 y 3.14, `node --check` y humo real
  en Chrome/SQLite.
- Cambios publicados en `origin` y `grupo8`.

## Cierre con la fecha de importación

Andrés publicó `58de392` («aceptar fecha original al crear partidas») y lo
integró en `main` con `591308b`. La revisión confirma que `crear_partida` acepta
`date`, `datetime` o `None`, normaliza a medianoche los `date` y rechaza otros
tipos con `EntradaInvalidaError`.

### Cambios

- `app/interface/routes.py`: `POST /importar/confirmar` pasa
  `fecha=importada.fecha` a `crear_partida`. La importación CSV ya conserva la
  fecha original y, si la fila la deja vacía, usa el `hoy` inyectado.
- `tests/test_interface_importar.py`: prueba nueva que confirma una partida con
  fecha histórica y otra sin fecha, y comprueba que se guardan la original y la
  inyectada.
- `documentation/interfaz.md` y `documentation/persistencia.md`: eliminado el
  pendiente de la fecha y documentado el comportamiento actual.
- `README.md`: funcionalidad de importación y recuento de la suite.



### Pendientes que quedan (no bloquean la entrega)

- Confirmar con Andrés el esquema CSV (`partida,orden,fecha,fen,origen,destino,
  promocion`); el adaptador sigue marcado como provisional hasta esa respuesta.
- Decidir si se añade CSRF (requiere dependencia o token propio).
- Decidir si `FenCodec` sube a `ports.py`.
- Si se quieren conservar FEN que empiezan en una jugada avanzada, `Partida`
  necesita el contador inicial; hoy `Partida.mover` numera desde 1.

## REGISTRO IA

- Fecha: 2026-12-01
- Responsable: Alejandro (capas `persistence/` e `interface/`)
- Andrés ya añadió el soporte de fecha en `crear_partida`; la interfaz ya lo
  consume y la importación CSV conserva la fecha original.
- Verificación: **594 passed** en Python 3.12 y 3.14, `node --check` correcto.
- Cambios publicados en `origin` y `grupo8` (`main` y `feat/integracion-v1`).

## Aperturas y progreso en el controller 

> Nota: esta entrada es anterior a la integración de arriba. Los pendientes de
> persistencia de aperturas y de rutas (`exportar`, `deshacer`, `progreso`) se
> resolvieron en `f871a62`; aquí se conserva el registro histórico.

Rama: `feat/aperturas-progreso` (base `fb9fafe`). Trabajo **solo** en
`app/business_logic/` y `tests/`; no se tocaron `persistence/`, `interface/` ni
los contratos de `ports.py`/`errors.py`.

### Cambios

- `controller.py`: `catalogo_aperturas()` arma el árbol ECO desde la lista
  plana del puerto; `asignar_apertura(partida_id, eco)` normaliza el ECO,
  valida el tipo devuelto por el adaptador y persiste la partida bajo su lock.
- `controller.py`: `deshacer(partida_id)` retira la última jugada bajo el lock
  de la partida y devuelve `None` si no había jugadas (no es error).
- `controller.py`: `_fecha_hora()` respeta el reloj inyectado para la fecha y
  conserva la hora real (antes `_ahora()` ignoraba el reloj de las pruebas).
- `test_controller.py`: pruebas de catálogo vacío, ECO vacío y adaptador que
  devuelve un tipo que no es `Apertura` (se corta con `ErrorDominio`).
- `controller.crear_partida()` acepta `fecha: datetime | date | None`. Así la
  importación CSV puede **conservar la fecha original**; si se omite, se sigue
  usando el reloj inyectado. Un tipo inválido lanza `EntradaInvalidaError`.



### Handoff a Alejandro (no se tocó)

- `persistence/sqlite.py` y `json_store.py` siguen devolviendo `[]`/`None` en
  `listar_aperturas`/`obtener_apertura`.
- `persistence/partidas.py` ignora `Partida.apertura` (recibe `apertura_id`
  aparte): `asignar_apertura` no persistirá en SQLite/JSON hasta que el mapper
  use el campo de la entidad.
- `interface/routes.py` aún no expone `deshacer`, aperturas ni progreso, y no
  existe `GET /exportar/<id>`.
- `csv_io` debería aceptar una fecha inyectable para eliminar la prueba que
  expiró.
- **Para conservar la fecha en la importación**, la ruta debe pasar el dato:
  `crear_partida(tablero, turno, fecha=importada.fecha)` en
  `POST /importar/confirmar`.

### REGISTRO IA

- Fecha: 2026-12-01
- Responsable: Andres (`business_logic/`)
- Generado: 3 pruebas de borde del controller, la integración de aperturas,
  `deshacer`, reloj inyectado y `crear_partida(fecha=...)`; validación del
  esquema CSV.
- Qué revisar: que el commit no incluya archivos de `persistence/` ni
  `interface/`, y que el mensaje refleje los tres cambios.
- Posibles errores: `deshacer` tras `abandonar` revive la partida
  (`_reconstruir` vuelve a `EN_CURSO`); no se prueba porque la interfaz
  deshabilita Deshacer al terminar. Los ejercicios de jugadas deshechas no se
  borran.

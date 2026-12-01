# Registro IA

Sesión de trabajo de Alejandro sobre `persistence/` e `interface/`.

## 2026-11-29 — Persistencia base de partidas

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

### Verificación

- `python -m pytest -q`: **299 passed**.
- Subconjunto de persistencia con SQLAlchemy **2.0.58** en entorno temporal:
  **68 passed**.
- Entorno principal: Python 3.12.10, pytest 9.2.0, SQLAlchemy 2.1.9.
  `requirements.txt` sigue pidiendo 2.1.9 aunque el objetivo acordado es 2.0.x;
  no se tocó sin aprobación.

### Estado

Commit `afc1855` en `feat/persistencia-modelos`, pusheado a `origin`. La rama ya
está rebaseada sobre `origin/feat/entidades` (`5327cc0`, árbol idéntico al de
`7754071`), lista para revisión.

### Bloqueos

- `Apertura` no existe en `business_logic/entidades/`: impide completar
  `SQLiteStorage` / `JsonStorage`. `Ejercicio` ya llegó en `origin/feat/motor`
  y quedó cubierto en la entrada siguiente.
- `PartidaController` no existe: impide las rutas de `interface/` y `main.py`.
- Sin esquema de CSV no se puede implementar `csv_io.py` sin inventar columnas.
- `FenCodec`, `Partida.apertura_id` y el pin de SQLAlchemy requieren acuerdo.

## 2026-11-29 — Persistencia de ejercicios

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

### Verificación

- Antes de escribir código, tras el merge: **345 passed**.
- Suite completa final: **370 passed**.
- Subconjunto de persistencia con SQLAlchemy **2.0.58**: **93 passed**.

### Estado

Rama `feat/persistencia-ejercicios` lista para push en `origin` y `grupo8`.
El hash queda registrado en el historial de Git para no tener que reescribir
este archivo después de cada commit.

### Bloqueos que siguen

- `Apertura` para cerrar `SQLiteStorage` y `JsonStorage`.
- `PartidaController` para `interface/` y `main.py`.
- Esquema de CSV y decisión de `FenCodec`.
- `ejercicios.apertura_id`: `Ejercicio` no lo tiene; hay que decidir si las
  estadísticas por apertura se derivan de partidas o se agrega el campo.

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

## 2026-11-30 — Controlador integrado e interfaz Flask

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

### Verificación

- `python -m pytest -q`: **419 passed** (32.97 s).
- Pruebas nuevas: **29 passed**.
- Humo de `main.py` con `test_client`: `GET /` 200, `POST /partidas` 303,
  `GET /entrenar` 200.
- Entorno: Python 3.12.10, Flask 3.1.3, SQLAlchemy 2.1.9, pytest 9.2.0.

### Desbloqueado

- Interfaz Flask completa sobre `PartidaController`.
- Análisis en segundo plano visible desde la web (sondeo JSON).
- Entrenamiento con repaso espaciado (listar, acertar, fallar).
- Aplicación ejecutable con `python main.py` usando `MemoriaStorage`.

### Bloqueos restantes

- `Apertura` no existe: impide `SQLiteStorage`, `JsonStorage`, el mapper de
  aperturas y el `main.py` de producción.
- `Partida.apertura_id` no existe: el repositorio acepta `apertura_id` aparte.
- `FenCodec` sigue sin dueño definido.
- CSV sin esquema.
- `requirements.txt` sigue fijando SQLAlchemy 2.1.9 aunque el objetivo es 2.0.x.

### Lo que debe entregar Andres para desbloquear el resto

1. `app/business_logic/entidades/apertura.py` con `eco`, `nombre`, `padre_id` (o
   `padre_eco`) e `id`, exportada en `entidades/__init__.py`. Con eso se
   completan `SQLiteStorage`, `JsonStorage`, el mapper de aperturas y las
   pruebas end-to-end.
2. `Partida.apertura_id` (o la relación que prefiera) para que el repositorio
   guarde la apertura sin parámetro aparte.
3. Decisión sobre `FenCodec`: si sube a `ports.py`, la interfaz deja de inyectar
   `leer_fen`/`a_fen` desde `main.py`.
4. Esquema del CSV de importación (cabeceras y campos obligatorios).
5. Confirmación para cambiar `requirements.txt` y `README.md` a SQLAlchemy 2.0.x.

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

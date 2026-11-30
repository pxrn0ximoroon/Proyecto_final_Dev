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

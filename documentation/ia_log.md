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

- `Apertura` y `Ejercicio` no existen en `business_logic/entidades/`: impiden
  completar `SQLiteStorage` / `JsonStorage` y los mapeadores asociados.
- `PartidaController` no existe: impide las rutas de `interface/` y `main.py`.
- Sin esquema de CSV no se puede implementar `csv_io.py` sin inventar columnas.
- `FenCodec`, `Partida.apertura_id` y el pin de SQLAlchemy requieren acuerdo.

## REGISTRO IA

- Fecha: 2026-11-29
- Responsable: Alejandro (capas `persistence/` e `interface/`)
- Se terminó todo lo implementable sin tocar `business_logic/` ni los contratos
  congelados (`ports.py`, `errors.py`).
- Commit: `afc1855`, pusheado a `origin/feat/persistencia-modelos`.
- Siguiente paso: revisión de PR y, cuando Andres entregue las entidades
  faltantes, completar los adaptadores y la interfaz.

# Capa de persistencia

Documento de trabajo de Alejandro. Describe lo implementado, las decisiones de
esquema y lo que sigue bloqueado por la entidad `Apertura` y por el controlador.

## Módulos

| Archivo | Responsabilidad |
|---|---|
| `app/persistence/models.py` | Tablas SQLAlchemy 2.0: aperturas, partidas, jugadas, errores y ejercicios. |
| `app/persistence/fen_io.py` | `leer_fen` / `escribir_fen` entre texto FEN y `Tablero` + `Color`. |
| `app/persistence/mappers.py` | Conversión `Partida`/`Jugada`/`ErrorJugada`/`Ejercicio` ↔ modelos ORM. |
| `app/persistence/partidas.py` | Repositorio SQLite de partidas (insertar, actualizar, obtener, listar, eliminar). |
| `app/persistence/ejercicios.py` | Repositorio SQLite de ejercicios (upsert, lectura y repasos pendientes). |
| `app/persistence/sqlite.py` | `SQLiteStorage`: une los dos repositorios detrás de `BaseStorage`. |
| `app/persistence/json_store.py` | `JsonStorage`: adaptador portable sobre un archivo JSON atómico. |
| `app/persistence/csv_io.py` | Lector del CSV de importación (valida y agrupa jugadas). |
| `app/persistence/memoria.py` | `MemoriaStorage`: adaptador completo en memoria para desarrollo y demo. |

`SQLiteStorage` y `JsonStorage` implementan ya todo `BaseStorage` salvo el
catálogo de aperturas: `listar_aperturas()` devuelve `[]` y
`obtener_apertura(eco)` devuelve `None` hasta que exista la entidad `Apertura`
en `business_logic`. `main.py` usa `SQLiteStorage("data/chesslab.db")` por
defecto y deja `MemoriaStorage` y `JsonStorage` como opciones de desarrollo.

## Esquema

### `partidas`

`id`, `fecha`, `resultado`, `estado`, `ganador`, `fen_inicial`, `apertura_id`.

- `fen_inicial` guarda la posición y el turno de partida. Sin él no se puede
  reanudar una partida que no empezó en la posición estándar.
- `estado` y `ganador` no se deducen siempre del tablero: un abandono o unas
  tablas por acuerdo no dejan rastro en la posición.
- `resultado` se conserva en formato PGN (`*`, `1-0`, `0-1`, `1/2-1/2`).

### `jugadas`

`id`, `partida_id`, `orden`, `numero`, `color`, `san`, `fen`, `evaluacion`,
`origen`, `destino`, `promocion`.

- `orden` es la secuencia real (0, 1, 2...). `numero` se repite entre blancas y
  negras (ambas juegan la jugada 1), así que no sirve para ordenar.
- `origen`, `destino` y `promocion` permiten reconstruir el `Movimiento` sin
  parsear SAN.
- Restricciones: `(partida_id, orden)` y `(partida_id, numero, color)` únicas.

### `errores`

`id`, `jugada_id` (único), `tipo`, `perdida`.

- `tipo` solo admite `imprecision`, `error` o `error_grave`; `buena` no se
  guarda como error.
- `perdida >= 0`, en centipeones.

### `ejercicios`

`id`, `fen`, `mejor_jugada`, `indice_intervalo`, `proxima_revision`, `racha`.

- `mejor_jugada` se guarda en notación de coordenadas (`e2-e4`, `e7-e8=Q`) y no
  en SAN: `Ejercicio` no guarda tablero, así que no hay contexto para generar
  SAN ni para volver a parsearlo.
- `indice_intervalo` es la posición en la escalera `(1, 3, 7, 21)` días, no el
  número de días.
- Restricciones: `0 <= indice_intervalo <= 3` y `racha >= 0`.

La entidad `Ejercicio` ya existe en `business_logic` y tiene mapeador propio.

### `aperturas`

Modelada con el esquema del enunciado, pero sin conversión a dominio hasta que
Andres cree `Apertura`. No se inventa su contrato.

## FEN

- `leer_fen(texto) -> (Tablero, Color)`: acepta FEN de 4, 5 o 6 campos; valida
  filas, piezas, turno, derechos de enroque, casilla al paso, reyes, contadores
  y que el bando que no mueve no esté en jaque.
- `escribir_fen(tablero, turno, *, medio_movimientos=0, numero_jugada=1) -> str`:
  valida reyes, derechos y coherencia entre turno y última jugada.
- Cualquier entrada malformada termina en `FenInvalidoError` (400 en la
  interfaz), nunca en `ValueError`, `KeyError` o una excepción de SQLAlchemy.
- `Jugada.fen` lo completa la persistencia al guardar: `mappers` reproduce la
  partida y escribe el FEN de la posición resultante de cada jugada.

## *Upsert* de partidas

`PartidaRepositorio.guardar`:

1. Si `partida.id is None`, inserta el agregado, asigna el id nuevo a
   `partida.id` y lo devuelve.
2. Si `partida.id` existe, actualiza esa fila y **reemplaza** todas sus jugadas
   y errores. No se hace *merge* jugada por jugada porque una jugada no tiene
   identidad propia en el dominio.
3. Si el id no existe, lanza `NoEncontradoError`; no inserta con un id ajeno.
4. `apertura_id=None` en una actualización significa "no tocar la apertura
   actual". Cuando `Partida` tenga `apertura_id`, se usará el valor de la
   entidad.

## *Upsert* de ejercicios

`EjercicioRepositorio` sigue la misma regla: id nulo inserta y asigna el id; id
existente actualiza; id inexistente lanza `NoEncontradoError`.

`listar_pendientes(hasta)` filtra por `proxima_revision <= hasta` y ordena por
`proxima_revision`, `indice_intervalo` e `id`. Ese orden coincide con
`Mazo.pendientes`: primero lo más atrasado y, si empatan, lo que menos se ha
repasado. El `id` solo desempata para que la consulta sea determinista.

## Almacenamiento JSON

`JsonStorage` guarda un único objeto con `version`, `siguiente_partida`,
`siguiente_ejercicio`, `partidas` y `ejercicios`. La escritura es atómica: se
escribe un `.tmp` y se reemplaza el archivo, de modo que un fallo a mitad no
deja el JSON truncado. Al cargar una partida se reproduce desde su FEN inicial
con `Partida.mover` y después se restauran SAN, evaluación, error y estado
final, igual que el mapper SQLite. Un archivo malformado o una fila corrupta se
traducen a `ErrorDominio`.

## Importación CSV

`csv_io.leer_partidas_csv(texto)` valida y agrupa sin jugar. Esquema
**provisional**, pendiente de que Andrés lo confirme:

```csv
partida,orden,fecha,fen,origen,destino,promocion
amistoso-1,1,2026-11-30,rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1,e2,e4,
amistoso-1,2,,rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1,e7,e5,
```

La interfaz (`GET/POST /importar` y `POST /importar/confirmar`) muestra una
vista previa y solo escribe al confirmar. Recrea cada partida con
`PartidaController.crear_partida` + `mover`; si una jugada falla, borra las
partidas ya creadas para no dejar una importación a medias. La fecha del CSV no
se conserva porque `crear_partida` fija la fecha actual.

## Pruebas

```powershell
python -m pytest -q
```

Cobertura nueva: `tests/test_fen_io.py`, `tests/test_persistence_models.py`,
`tests/test_persistence_mappers.py`, `tests/test_persistence_partidas.py`,
`tests/test_persistence_ejercicios.py`, `tests/test_persistence_sqlite.py`,
`tests/test_persistence_json.py`, `tests/test_persistence_csv.py`,
`tests/test_interface_importar.py` y `tests/test_main.py`. La suite completa se
verifica con SQLAlchemy 2.0.58, que es la versión fijada en `requirements.txt`.

## Pendientes para Andres

1. `Apertura` para completar `SQLiteStorage` y `JsonStorage` (`Ejercicio` ya
   está cubierto). Es el bloqueo principal.
2. `Partida.apertura_id` (o la relación que prefiera) para guardar la apertura.
3. Decisión sobre `FenCodec`: ¿puerto en `ports.py` o utilidad de dominio?
4. Confirmar el esquema del CSV de importación (columnas y obligatoriedad).
5. Contador de jugada completa en `Partida` si se quieren conservar FEN que
   empiezan en el movimiento 20; hoy `Partida.mover` numera desde 1.
6. `Ejercicio` no tiene `apertura_id`: si las estadísticas “por apertura” de
   `ports.py` se calculan desde los ejercicios, hay que decidir si se agrega el
   campo o si se deriva de las partidas.
7. `crear_partida` no acepta fecha; por eso la importación no conserva la fecha
   del CSV.

`PartidaController` ya está resuelto en `origin/feat/motor`; la interfaz y
`main.py` de desarrollo se construyeron sobre él.

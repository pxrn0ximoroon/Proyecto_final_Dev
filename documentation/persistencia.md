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
| `app/persistence/memoria.py` | `MemoriaStorage`: adaptador completo en memoria para desarrollo y demo. |

`SQLiteStorage` y `JsonStorage` completos todavía no existen: dependen de
`Apertura`. `PartidaController` ya llegó en `origin/feat/motor`, así que la
interfaz está construida y `main.py` corre con `MemoriaStorage` mientras tanto.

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

## Pruebas

```powershell
python -m pytest -q
```

Cobertura nueva: `tests/test_fen_io.py`, `tests/test_persistence_models.py`,
`tests/test_persistence_mappers.py`, `tests/test_persistence_partidas.py` y
`tests/test_persistence_ejercicios.py`. También se ejecutaron las pruebas de
persistencia con SQLAlchemy 2.0.58 en un entorno temporal, además del 2.1.9 del
entorno principal.

## Pendientes para Andres

1. `Apertura` para completar `SQLiteStorage` y `JsonStorage` (`Ejercicio` ya
   está cubierto). Es el bloqueo principal.
2. `Partida.apertura_id` (o la relación que prefiera) para guardar la apertura.
3. Decisión sobre `FenCodec`: ¿puerto en `ports.py` o utilidad de dominio?
4. Esquema del CSV de importación (columnas y obligatoriedad).
5. Cambiar `SQLAlchemy==2.1.9` a `2.0.x` en `requirements.txt` y README.
6. Contador de jugada completa en `Partida` si se quieren conservar FEN que
   empiezan en el movimiento 20; hoy `Partida.mover` numera desde 1.
7. `Ejercicio` no tiene `apertura_id`: si las estadísticas “por apertura” de
   `ports.py` se calculan desde los ejercicios, hay que decidir si se agrega el
   campo o si se deriva de las partidas.

`PartidaController` ya está resuelto en `origin/feat/motor`; la interfaz y
`main.py` de desarrollo se construyeron sobre él.

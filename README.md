# ChessLab

Plataforma web de entrenamiento de ajedrez (Proyecto Final — Programación
Avanzada, Universidad Distrital). Registra las partidas del usuario, las
analiza con un motor propio, convierte los errores graves en ejercicios y
programa su repaso con repetición espaciada (1, 3, 7 y 21 días).

## Stack

Python 3.14 · Flask 3.1 · SQLAlchemy 2.0.58 + SQLite · `threading` (análisis en
segundo plano) · pytest. Sin motores externos (nada de Stockfish).

## Arquitectura (puertos y adaptadores)

```
interface  ->  business_logic  <-  persistence
```

- `app/business_logic/`: entidades, motor, clasificador, mazo de repaso,
  `PartidaController`, contratos (`ports.py`) y errores de dominio
  (`errors.py`). **No importa Flask ni SQLAlchemy.**
- `app/persistence/`: modelos SQLAlchemy e implementaciones de `BaseStorage`
  (`SQLiteStorage`, `JsonStorage`), además de lectura/escritura de FEN y CSV.
- `app/interface/`: rutas Flask, plantillas y validación de entrada. Solo
  valida y delega en el controller.

## Cómo ejecutar

```powershell
pip install -r requirements.txt
python -m pytest
python main.py        # interfaz en http://127.0.0.1:5000
```

`main.py` usa `SQLiteStorage` sobre `data/chesslab.db`: las partidas sobreviven
al reinicio. Para una demo sin persistencia:

```powershell
$env:CHESSLAB_STORAGE="memoria"; python main.py
```

También se puede elegir `CHESSLAB_STORAGE=json` y cambiar la ruta con
`CHESSLAB_DB`. El puerto se cambia con `CHESSLAB_PORT` (por defecto 5000).

## Funcionalidad

- **Partidas**: listado con estado, resultado, apertura y número de jugadas.
- **Visor 3D**: tablero interactivo (Three.js local), historial, capturas,
  análisis en segundo plano, deshacer y respaldo 2D sin WebGL. Render bajo
  demanda, avisos que se autocierran y HUD que no tapa el tablero.
- **Bot**: juega contra el motor propio (nivel 1 fácil, 2 medio, 3 difícil) desde
  el lobby o activándolo en cualquier partida; el bot piensa en el servidor y la
  vista se actualiza sola. Con el bot activo, *Deshacer* retira también su
  respuesta.
- **Análisis jugada a jugada**: tras «Analizar partida», el historial marca cada
  jugada (`?!` imprecisión, `?` error, `??` error grave); al tocar una marcada se
  resaltan la jugada y la que el motor prefería.
- **Sugerir jugada y mapa de calor**: el motor propone la mejor jugada, y el mapa
  colorea (rojo a verde) el valor de cada destino de la pieza seleccionada o, sin
  selección, de todo el tablero.
- **Aperturas**: catálogo ECO persistido (26 aperturas base, ampliable) y
  asignación de una apertura a cada partida.
- **Progreso**: Elo estimado, tasa de error y errores agrupados por tipo y por
  apertura, calculados sobre el análisis ya guardado.
- **Exportar**: `GET /exportar/<id>` descarga PGN; `?formato=json` devuelve la
  partida serializada.
- **Importar CSV**: `/importar` valida, muestra una vista previa, conserva la
  fecha original de cada partida y solo escribe al confirmar.
- **Entrenar**: repetición espaciada (1, 3, 7 y 21 días) sobre los errores
  graves convertidos en ejercicios.

## Estado

v1.0 — entrega: 2 y 3 de diciembre de 2026. Suite: 606 pruebas en Python 3.12 y
3.14.

## Equipo

Andres Espinosa (lógica, contratos, concurrencia) y Alejandro Quiñones
(persistencia e interfaz).

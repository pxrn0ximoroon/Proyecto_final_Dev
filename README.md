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
`CHESSLAB_DB`. La importación CSV está en `/importar`: valida, muestra una vista
previa y solo escribe al confirmar.

## Estado

En construcción (v1.0). Entrega: 2 y 3 de diciembre de 2026.

## Equipo

Andres Espinosa (lógica, contratos, concurrencia) y Alejandro Quiñones
(persistencia e interfaz).

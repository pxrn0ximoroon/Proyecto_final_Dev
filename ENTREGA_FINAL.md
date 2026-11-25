# Entrega Avanzada FINAL — Ajedrez MVC

Copia de trabajo definitiva del proyecto. **A partir de ahora se trabaja solo en
esta carpeta.** La original (`..\ajedrez-mvc`) queda intacta como archivo.

Creada el 25/11/2026.

## 1.Qué contiene esta copia

- Los **43 archivos** del proyecto, comparados byte a byte con el original
  (contenido idéntico).
- Se excluyeron `.git/`, `__pycache__/`, `.pytest_cache/` y `*.pyc`: no son
  código de la entrega.
- Sí se copiaron los cambios que en el original estaban **sin versionar**:
  `views/ventana_arranque.py`, `tests/test_ventana_arranque.py`, `.vscode/` y
  las modificaciones pendientes de `README.md`, controlador, ventana y scripts.
- El `README.md` y la documentación anterior **no se han editado**. Este
  documento es añadido: no sustituye ni reescribe nada.
- Git: repositorio **nuevo e independiente**, sin el remoto de GitHub del
  original, para evitar subir la entrega por accidente. El histórico del
  original sigue en su carpeta.

### Comprobación de que el original no se tocó

En `..\ajedrez-mvc`, `git status --short` sigue mostrando exactamente los 7
archivos modificados y los 3 sin versionar que había antes de la copia.

## 2.Cómo arrancar

En esta máquina `python` apunta a Python 3.12, que **no tiene pytest**.
Las comprobaciones usan Python 3.14, que sí tiene pytest y tkinter (verificado):

```powershell
cd "C:\Users\David\OneDrive\Documentos\Default Project\Entrega Avanzada FINAL"

py -3.14 main_ventana.py                  # jugar
py -3.14 -m pytest                        # batería completa
py -3.14 smoke_ventana.py                 # ventana real + clics simulados
py -3.14 perft_ajedrez.py --profundidad 3 # reglas de movimiento
```

Al abrir el programa sale primero la ventana de arranque: **SOLO** o
**Multiplayer**; si se elige SOLO, pregunta el color. Después se juega con dos
clics: casilla de origen y casilla de destino. No hay menús de jugada.

Los menús superiores son **Partida** (nueva, deshacer, tablas, abandonar),
**Archivo** (guardar, cargar, ver guardadas, borrar) y **Ver** (mostrar/ocultar
FEN, copiar FEN). Las partidas se guardan en `data/partidas.json`.

No hay dependencias externas: solo la biblioteca estándar de Python.

## 3.Verificación de la entrega

| Comprobación | Resultado |
|---|---|
| `py -3.14 -m pytest` | **677 pruebas, 0 fallos** (13,59 s) |
| `py -3.14 smoke_ventana.py` | **Todo correcto** |
| `py -3.14 perft_ajedrez.py --profundidad 3` | **Todo correcto**: las seis posiciones coinciden con los valores de referencia |
| Original intacto | `git status` sin cambios nuevos |

`smoke_ventana.py` abre la ventana de verdad y comprueba que lo pintado coincide
con el modelo, así que la comprobación de arranque queda cubierta por él.

## 4.Estructura

```
Entrega Avanzada FINAL\
  ENTREGA_FINAL.md          este documento
  README.md                 arquitectura, reglas y deuda técnica (sin editar)
  main_ventana.py           único punto de arranque
  models\                   reglas del ajedrez; no importan nada de arriba
  storage\                  JSON y FEN, tras el contrato BaseStorage
  controllers\              PartidaController: decide qué hacer
  views\                    ventana de arranque, tablero, eventos y widgets
  tests\                    677 pruebas
  data\                     partidas guardadas (vacío salvo .gitkeep)
  .github\workflows\ci.yml   pytest en 3.10/3.14, humo y perft
  .vscode\                  F5 y tareas listas para jugar y probar
```

La regla de arquitectura sigue siendo la misma: `models/` no sabe que existen
archivos ni ventanas; cambiar de persistencia o de pantalla no obliga a tocar
las reglas.

## 5.Reglas de trabajo desde ahora

1. Toda modificación se hace **en esta carpeta**.
2. `..\ajedrez-mvc` no se edita; solo se consulta si hace falta comparar.
3. Cada cambio lleva su prueba y su commit aquí.
4. La documentación antigua se conserva tal cual; las novedades se añaden en
   este archivo o en otros nuevos, no se reescriben encima de los anteriores.

Para el detalle completo de reglas implementadas, limitaciones y decisiones de
diseño, ver `README.md`.

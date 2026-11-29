"""ChessLab: paquete raíz de la aplicación.

Contiene las tres capas del proyecto:

- ``business_logic``: reglas del ajedrez, motor, clasificador, mazo de repaso y
  el controlador. No depende de Flask ni de SQLAlchemy.
- ``persistence``: adaptadores de almacenamiento (SQLite, JSON) y lectura de
  FEN/CSV.
- ``interface``: rutas Flask y plantillas.

Las dependencias apuntan hacia dentro (``interface`` y ``persistence`` dependen
de ``business_logic``), nunca al revés.
"""

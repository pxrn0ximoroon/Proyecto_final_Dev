"""Apertura del catálogo ECO.

Una ``Apertura`` es un nodo del árbol de aperturas: tiene un código ECO (su
identificador), un nombre para mostrar y, opcionalmente, el ECO de su padre.
El modelo de datos la describe como ``Apertura(eco, nombre, padre_id)`` y la
relaciona 1-N con ``Partida``.

Decisión de diseño: en este proyecto el **identificador de una apertura es su
código ECO**, no un entero autoincremental. Por eso ``padre_id`` guarda el ECO
del padre (``"C50"``), que es lo que el puerto ``BaseStorage.obtener_apertura``
usa como clave. Así el catálogo se puede cargar y consultar sin una tabla de
ids intermedia.

Decisión de diseño: ``eco`` y ``padre_id`` se normalizan a mayúsculas y sin
espacios en ``__post_init__``. Los códigos ECO siempre se escriben en mayúscula
(``C50``, no ``c50``) y normalizar evita que ``"c50"`` y ``"C50"`` sean dos
nodos distintos del árbol.

Este módulo solo depende de ``errors.py``: es una entidad pura, sin reglas de
ajedrez ni acceso a datos.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.business_logic.errors import ErrorDominio

__all__ = ["Apertura"]


@dataclass(frozen=True, slots=True)
class Apertura:
    """Nodo del árbol de aperturas.

    Atributos
    ---------
    eco:
        Código ECO que identifica la apertura (por ejemplo ``"C50"``).
    nombre:
        Nombre legible (``"Apertura italiana"``).
    padre_id:
        ECO de la apertura padre, o ``None`` si es una raíz del árbol.
    """

    eco: str
    nombre: str
    padre_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.eco, str) or not self.eco.strip():
            raise ErrorDominio("La apertura necesita un código ECO no vacío.")
        if not isinstance(self.nombre, str) or not self.nombre.strip():
            raise ErrorDominio("La apertura necesita un nombre no vacío.")

        # ``frozen=True`` prohíbe asignar atributos normalmente; se usa
        # ``object.__setattr__`` para normalizar en el constructor.
        object.__setattr__(self, "eco", self.eco.strip().upper())
        object.__setattr__(self, "nombre", self.nombre.strip())

        if self.padre_id is not None:
            if not isinstance(self.padre_id, str) or not self.padre_id.strip():
                raise ErrorDominio(
                    "El padre de una apertura debe ser un ECO no vacío."
                )
            padre = self.padre_id.strip().upper()
            if padre == self.eco:
                raise ErrorDominio(
                    f"Una apertura no puede ser su propio padre ({self.eco})."
                )
            object.__setattr__(self, "padre_id", padre)

    @property
    def es_raiz(self) -> bool:
        """True si la apertura no tiene padre (primer nivel del árbol)."""
        return self.padre_id is None

    def __str__(self) -> str:
        return f"{self.eco} {self.nombre}"

"""Catálogo de aperturas: el árbol ECO en memoria.

El puerto ``BaseStorage`` entrega una lista plana de ``Apertura`` (cada una con
el ECO de su padre). Esta clase la convierte en un árbol consultable, que es lo
que necesita la interfaz para mostrar "familia -> variante" y lo que usan las
estadísticas para agrupar partidas por apertura.

Por qué se construye en memoria y no con una consulta por nodo: el catálogo es
pequeño (cientos de aperturas) y se consulta muchas veces; armarlo una vez al
arrancar evita N consultas y deja el árbol como una estructura inmutable para
el resto de la petición.

Qué se valida al construir:

- que no haya dos aperturas con el mismo ECO (sería una clave duplicada);
- que todo ``padre_id`` apunte a una apertura existente (nada de huérfanas);
- que no haya ciclos (A padre de B y B padre de A), que colgarían el recorrido.

``obtener`` devuelve ``None`` si el ECO no existe (igual que el puerto), pero
``hijos``, ``ruta`` y ``profundidad`` lanzan ``NoEncontradoError``: pedir los
hijos de una apertura inexistente es un error de programación, no un dato
normal.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.business_logic.entidades.apertura import Apertura
from app.business_logic.errors import ErrorDominio, NoEncontradoError

__all__ = ["CatalogoAperturas"]


class CatalogoAperturas:
    """Árbol de aperturas ECO construido a partir de una lista plana."""

    def __init__(self, aperturas: Iterable[Apertura] = ()) -> None:
        self._por_eco: dict[str, Apertura] = {}
        for apertura in aperturas:
            if not isinstance(apertura, Apertura):
                raise ErrorDominio("El catálogo solo admite objetos Apertura.")
            if apertura.eco in self._por_eco:
                raise ErrorDominio(f"ECO duplicado en el catálogo: {apertura.eco}.")
            self._por_eco[apertura.eco] = apertura

        # Hijos por padre; se crea una lista (posiblemente vacía) para cada ECO.
        self._hijos: dict[str, list[Apertura]] = {
            eco: [] for eco in self._por_eco
        }
        for apertura in self._por_eco.values():
            if apertura.padre_id is not None:
                if apertura.padre_id not in self._por_eco:
                    raise ErrorDominio(
                        f"La apertura {apertura.eco} apunta a un padre inexistente "
                        f"({apertura.padre_id})."
                    )
                self._hijos[apertura.padre_id].append(apertura)

        # Orden estable por ECO para que la interfaz no dependa del orden de
        # inserción y las pruebas sean deterministas.
        for hijos in self._hijos.values():
            hijos.sort(key=lambda apertura: apertura.eco)

        self._validar_sin_ciclos()

    # ------------------------------------------------------------------
    # Consulta
    # ------------------------------------------------------------------
    def __len__(self) -> int:
        return len(self._por_eco)

    def __contains__(self, eco: object) -> bool:
        return isinstance(eco, str) and eco.strip().upper() in self._por_eco

    def obtener(self, eco: str) -> Apertura | None:
        """Devuelve la apertura con ese ECO, o ``None`` si no existe."""
        if not isinstance(eco, str):
            return None
        return self._por_eco.get(eco.strip().upper())

    def todas(self) -> list[Apertura]:
        """Todas las aperturas, ordenadas por ECO."""
        return sorted(self._por_eco.values(), key=lambda apertura: apertura.eco)

    def raices(self) -> list[Apertura]:
        """Aperturas sin padre, ordenadas por ECO."""
        return [
            apertura
            for apertura in self.todas()
            if apertura.es_raiz
        ]

    def hijos(self, eco: str) -> list[Apertura]:
        """Variantes directas de ``eco``, ordenadas por ECO."""
        clave = self._clave(eco)
        return list(self._hijos[clave])

    def ruta(self, eco: str) -> list[Apertura]:
        """Camino desde la raíz hasta ``eco`` (incluidos ambos extremos).

        Lanza
        -----
        NoEncontradoError
            Si el ECO no existe.
        """
        camino: list[Apertura] = []
        actual: str | None = self._clave(eco)
        while actual is not None:
            apertura = self._por_eco[actual]
            camino.append(apertura)
            actual = apertura.padre_id
        camino.reverse()
        return camino

    def profundidad(self, eco: str) -> int:
        """Número de ancestros de ``eco`` (0 para una raíz)."""
        return len(self.ruta(eco)) - 1

    # ------------------------------------------------------------------
    # Validación y utilidades internas
    # ------------------------------------------------------------------
    def _clave(self, eco: str) -> str:
        """Normaliza el ECO y comprueba que exista."""
        if not isinstance(eco, str):
            raise NoEncontradoError(f"Apertura desconocida: {eco!r}.")
        clave = eco.strip().upper()
        if clave not in self._por_eco:
            raise NoEncontradoError(f"No existe la apertura {eco}.")
        return clave

    def _validar_sin_ciclos(self) -> None:
        """Recorre la cadena de padres de cada nodo y falla si se repite."""
        for eco in self._por_eco:
            vistos: set[str] = set()
            actual: str | None = eco
            while actual is not None:
                if actual in vistos:
                    raise ErrorDominio(
                        f"Ciclo en el árbol de aperturas (alrededor de {eco})."
                    )
                vistos.add(actual)
                actual = self._por_eco[actual].padre_id

    def __repr__(self) -> str:
        return f"CatalogoAperturas({len(self._por_eco)} aperturas)"

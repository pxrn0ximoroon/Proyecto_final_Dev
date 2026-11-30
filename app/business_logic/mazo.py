"""Mazo de repaso: qué ejercicios toca entrenar hoy y cómo se reprograman.

El mazo no guarda nada en disco: recibe los ejercicios (el controlador los
carga del almacenamiento) y ofrece las dos operaciones que necesita la
interfaz:

- ``pendientes(hoy)``: los que ya toca repasar, los más atrasados primero.
- ``responder(ejercicio, acierto, hoy)``: actualiza la programación y devuelve
  el nuevo intervalo.

La fecha se pasa siempre como parámetro para poder probar sin depender del
reloj del sistema (misma razón por la que ``Ejercicio`` no llama a
``date.today()`` salvo en el valor por defecto).
"""

from __future__ import annotations

from datetime import date
from typing import Iterable

from app.business_logic.entidades.ejercicio import Ejercicio

__all__ = ["Mazo"]


class Mazo:
    """Colección de ejercicios con las reglas de qué toca repasar."""

    def __init__(self, ejercicios: Iterable[Ejercicio] = ()) -> None:
        self._ejercicios: list[Ejercicio] = list(ejercicios)

    def __len__(self) -> int:
        return len(self._ejercicios)

    @property
    def ejercicios(self) -> list[Ejercicio]:
        """Copia de la lista, para que nadie modifique el mazo desde fuera."""
        return list(self._ejercicios)

    def agregar(self, ejercicio: Ejercicio) -> None:
        """Añade un ejercicio al mazo (p. ej. al detectar un error nuevo)."""
        self._ejercicios.append(ejercicio)

    def pendientes(self, hoy: date | None = None) -> list[Ejercicio]:
        """Ejercicios cuya fecha de repaso ya llegó, los más antiguos primero.

        Ordenar por ``proxima_revision`` hace que lo más atrasado salga antes;
        el índice de intervalo desempata (primero lo que menos se ha repasado).
        """
        referencia = hoy if hoy is not None else date.today()
        return sorted(
            (ejercicio for ejercicio in self._ejercicios if ejercicio.toca_hoy(referencia)),
            key=lambda ejercicio: (ejercicio.proxima_revision, ejercicio.indice_intervalo),
        )

    def responder(
        self,
        ejercicio: Ejercicio,
        acierto: bool,
        hoy: date | None = None,
    ) -> int:
        """Registra la respuesta y devuelve el nuevo intervalo en días.

        El ejercicio tiene que venir del mazo (el controlador lo busca por id);
        no se comprueba aquí para no duplicar esa validación.
        """
        referencia = hoy if hoy is not None else date.today()
        if acierto:
            return ejercicio.registrar_acierto(referencia)
        return ejercicio.registrar_fallo(referencia)

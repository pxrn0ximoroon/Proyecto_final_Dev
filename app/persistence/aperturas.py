"""Catálogo de aperturas: repositorio SQLite y semilla ECO.

La entidad ``Apertura`` del dominio usa el **código ECO** como identificador,
mientras que la tabla ``aperturas`` del enunciado tiene un ``id`` entero y una
FK ``padre_id`` hacia esa misma tabla. Este módulo hace la traducción:

- al guardar, busca el modelo del padre por su ECO y lo asigna a la relación;
- al leer, devuelve ``padre_id`` como el ECO del padre (o ``None``).

La semilla es un catálogo pequeño y curado, no el árbol ECO completo: sirve
para que la aplicación tenga aperturas reales desde el primer arranque sin
inventar datos del usuario. Es idempotente: volver a sembrar no duplica ni
pisa nombres ya existentes.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.business_logic.entidades.apertura import Apertura
from app.business_logic.errors import ErrorDominio
from app.persistence.mappers import apertura_desde_modelo, datos_de_apertura
from app.persistence.models import AperturaModelo

__all__ = ["CATALOGO_INICIAL", "AperturaRepositorio"]


# Padres antes que hijos. Aun así, ``sembrar`` tolera cualquier orden porque
# inserta primero todos los nodos y después enlaza los padres.
CATALOGO_INICIAL: tuple[Apertura, ...] = (
    Apertura("A00", "Apertura irregular"),
    Apertura("A10", "Apertura inglesa"),
    Apertura("A45", "Defensa india de dama"),
    Apertura("B10", "Defensa Caro-Kann"),
    Apertura("B12", "Caro-Kann, variante del avance", "B10"),
    Apertura("B20", "Defensa siciliana"),
    Apertura("B21", "Siciliana, gambito Smith-Morra", "B20"),
    Apertura("B50", "Siciliana, variante clásica", "B20"),
    Apertura("C00", "Defensa francesa"),
    Apertura("C10", "Francesa, variante Paulsen", "C00"),
    Apertura("C50", "Apertura italiana"),
    Apertura("C51", "Gambito Evans", "C50"),
    Apertura("C60", "Apertura española"),
    Apertura("C65", "Española, defensa berlinesa", "C60"),
    Apertura("C67", "Española, variante abierta", "C60"),
    Apertura("D00", "Apertura de peón de dama"),
    Apertura("D06", "Gambito de dama"),
    Apertura("D10", "Defensa eslava"),
    Apertura("D15", "Eslava, variante principal", "D10"),
    Apertura("D20", "Gambito de dama aceptado", "D06"),
    Apertura("D30", "Gambito de dama declinado", "D06"),
    Apertura("D35", "Gambito de dama declinado, cambio", "D30"),
    Apertura("E00", "Apertura catalana"),
    Apertura("E20", "Defensa nimzoindia"),
    Apertura("E60", "Defensa india de rey"),
    Apertura("E70", "India de rey, variante Averbakh", "E60"),
)


class AperturaRepositorio:
    """Acceso a ``aperturas`` sobre una base SQLAlchemy ya inicializada."""

    def __init__(self, motor: Engine) -> None:
        self._fabrica: sessionmaker[Session] = sessionmaker(
            bind=motor, expire_on_commit=False
        )

    # ------------------------------------------------------------------
    # Escritura
    # ------------------------------------------------------------------
    def guardar(self, apertura: Apertura) -> str:
        """Inserta o actualiza una apertura; devuelve su ECO."""
        if not isinstance(apertura, Apertura):
            raise ErrorDominio("Se esperaba una Apertura para guardarla.")

        try:
            with self._fabrica.begin() as sesion:
                self._guardar_en_sesion(sesion, apertura)
            return apertura.eco
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudo guardar la apertura: {exc}") from exc

    def sembrar(self, aperturas: Iterable[Apertura] = CATALOGO_INICIAL) -> int:
        """Inserta las aperturas que falten y devuelve cuántas se añadieron.

        No borra ni cambia las que ya existen: el catálogo del usuario manda.
        Se hace en dos pasadas para no depender del orden de la lista (primero
        todos los nodos sin padre y después los enlaces padre-hijo).
        """
        nuevas = list(aperturas)
        if any(not isinstance(apertura, Apertura) for apertura in nuevas):
            raise ErrorDominio("El catálogo solo admite objetos Apertura.")

        añadidas = 0
        try:
            with self._fabrica.begin() as sesion:
                modelos: dict[str, AperturaModelo] = {}
                for apertura in nuevas:
                    modelo = self._buscar(sesion, apertura.eco)
                    if modelo is None:
                        modelo = AperturaModelo(**datos_de_apertura(apertura))
                        sesion.add(modelo)
                        añadidas += 1
                    modelos[apertura.eco] = modelo
                sesion.flush()

                for apertura in nuevas:
                    if apertura.padre_id is None:
                        continue
                    padre = modelos.get(apertura.padre_id) or self._buscar(
                        sesion, apertura.padre_id
                    )
                    if padre is None:
                        raise ErrorDominio(
                            f"La apertura {apertura.eco} apunta a un padre "
                            f"inexistente ({apertura.padre_id})."
                        )
                    modelos[apertura.eco].padre = padre
            return añadidas
        except ErrorDominio:
            raise
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudo sembrar el catálogo: {exc}") from exc

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    def listar(self) -> list[Apertura]:
        """Todo el catálogo, ordenado por ECO."""
        try:
            with self._fabrica() as sesion:
                modelos = sesion.scalars(
                    select(AperturaModelo)
                    .order_by(AperturaModelo.eco)
                    .options(selectinload(AperturaModelo.padre))
                ).all()
                return [apertura_desde_modelo(modelo) for modelo in modelos]
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudieron listar las aperturas: {exc}") from exc

    def obtener(self, eco: str) -> Apertura | None:
        """Devuelve la apertura con ese ECO, o ``None`` si no existe."""
        if not isinstance(eco, str) or not eco.strip():
            return None
        try:
            with self._fabrica() as sesion:
                modelo = self._buscar(sesion, eco.strip().upper())
                if modelo is None:
                    return None
                # Se fuerza la carga del padre antes de cerrar la sesión.
                _ = modelo.padre
                return apertura_desde_modelo(modelo)
        except SQLAlchemyError as exc:
            raise ErrorDominio(f"No se pudo leer la apertura: {exc}") from exc

    # ------------------------------------------------------------------
    # Internos
    # ------------------------------------------------------------------
    def _guardar_en_sesion(self, sesion: Session, apertura: Apertura) -> None:
        modelo = self._buscar(sesion, apertura.eco)
        if modelo is None:
            modelo = AperturaModelo()
            sesion.add(modelo)

        datos = datos_de_apertura(apertura)
        modelo.eco = str(datos["eco"])
        modelo.nombre = str(datos["nombre"])

        padre = None
        if apertura.padre_id is not None:
            padre = self._buscar(sesion, apertura.padre_id)
            if padre is None:
                raise ErrorDominio(
                    f"La apertura {apertura.eco} apunta a un padre inexistente "
                    f"({apertura.padre_id})."
                )
        modelo.padre = padre

    @staticmethod
    def _buscar(sesion: Session, eco: str) -> AperturaModelo | None:
        return sesion.scalars(
            select(AperturaModelo).where(AperturaModelo.eco == eco)
        ).one_or_none()

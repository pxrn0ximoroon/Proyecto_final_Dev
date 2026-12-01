"""Modelos ORM de ChessLab (SQLAlchemy 2.0).

Estos modelos son un detalle **interno** de ``persistence``: no se devuelven
nunca al controller ni a la interfaz. La conversión a entidades de dominio se
hará en ``mappers.py``.

Decisiones de esquema que no están en el enunciado pero que la persistencia
necesita para poder reconstruir una partida:

- ``partidas.fen_inicial``: sin él no se puede reanudar una partida que no
  empezó en la posición estándar. Incluye el turno inicial.
- ``partidas.estado`` y ``partidas.ganador``: el resultado PGN no distingue un
  abandono de un jaque mate; el estado sí.
- ``jugadas.orden``: el número de jugada se repite entre blancas y negras
  (blancas 1 y negras 1), así que no sirve para ordenar el historial.
- ``jugadas.origen``, ``destino`` y ``promocion``: ``Jugada`` guarda un
  ``Movimiento`` de dominio, y el modelo de datos del enunciado solo menciona
  SAN/FEN. Guardar las coordenadas evita tener que parsear SAN al cargar.
- ``errores`` es una tabla 1-1 con ``jugadas`` (``jugada_id`` es UNIQUE), tal
  como pide el modelo de datos.

``AperturaModelo`` y ``EjercicioModelo`` se convierten a sus entidades de
dominio en ``mappers.py``. La apertura de una partida se guarda como clave
foránea entera y el repositorio la traduce desde/hacia el código ECO.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

__all__ = [
    "AperturaModelo",
    "Base",
    "EjercicioModelo",
    "ErrorModelo",
    "JugadaModelo",
    "PartidaModelo",
]


class Base(DeclarativeBase):
    """Base declarativa de todos los modelos de ``persistence``."""


class AperturaModelo(Base):
    """Catálogo ECO de aperturas, con jerarquía padre-hijo."""

    __tablename__ = "aperturas"

    id: Mapped[int] = mapped_column(primary_key=True)
    eco: Mapped[str] = mapped_column(String(3), unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    padre_id: Mapped[int | None] = mapped_column(
        ForeignKey("aperturas.id", ondelete="SET NULL"), nullable=True
    )

    padre: Mapped[AperturaModelo | None] = relationship(
        back_populates="variantes", remote_side="AperturaModelo.id"
    )
    variantes: Mapped[list[AperturaModelo]] = relationship(back_populates="padre")
    partidas: Mapped[list[PartidaModelo]] = relationship(back_populates="apertura")


class PartidaModelo(Base):
    """Partida guardada: metadatos, estado y sus jugadas."""

    __tablename__ = "partidas"

    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)
    resultado: Mapped[str] = mapped_column(String(7), default="*")
    estado: Mapped[str] = mapped_column(String(20), default="en curso")
    ganador: Mapped[str | None] = mapped_column(String(6), nullable=True)
    fen_inicial: Mapped[str | None] = mapped_column(Text, nullable=True)
    apertura_id: Mapped[int | None] = mapped_column(
        ForeignKey("aperturas.id", ondelete="SET NULL"), nullable=True
    )

    apertura: Mapped[AperturaModelo | None] = relationship(back_populates="partidas")
    jugadas: Mapped[list[JugadaModelo]] = relationship(
        back_populates="partida",
        cascade="all, delete-orphan",
        order_by="JugadaModelo.orden",
    )

    __table_args__ = (
        CheckConstraint(
            "resultado IN ('*', '1-0', '0-1', '1/2-1/2')",
            name="ck_partidas_resultado_valido",
        ),
        CheckConstraint(
            "estado IN ('en curso', 'jaque mate', 'ahogado', 'tablas', 'abandono')",
            name="ck_partidas_estado_valido",
        ),
        CheckConstraint(
            "ganador IS NULL OR ganador IN ('blanco', 'negro')",
            name="ck_partidas_ganador_valido",
        ),
    )


class JugadaModelo(Base):
    """Jugada de una partida, con su evaluación y su error (si existe)."""

    __tablename__ = "jugadas"

    id: Mapped[int] = mapped_column(primary_key=True)
    partida_id: Mapped[int] = mapped_column(
        ForeignKey("partidas.id", ondelete="CASCADE"), index=True
    )
    orden: Mapped[int] = mapped_column(Integer)
    numero: Mapped[int] = mapped_column(Integer)
    color: Mapped[str] = mapped_column(String(6))
    san: Mapped[str] = mapped_column(String(20))
    fen: Mapped[str | None] = mapped_column(Text, nullable=True)
    evaluacion: Mapped[int | None] = mapped_column(Integer, nullable=True)
    origen: Mapped[str] = mapped_column(String(2))
    destino: Mapped[str] = mapped_column(String(2))
    promocion: Mapped[str | None] = mapped_column(String(1), nullable=True)

    partida: Mapped[PartidaModelo] = relationship(back_populates="jugadas")
    error: Mapped[ErrorModelo | None] = relationship(
        back_populates="jugada",
        uselist=False,
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("partida_id", "orden", name="uq_jugadas_partida_orden"),
        UniqueConstraint(
            "partida_id", "numero", "color", name="uq_jugadas_partida_numero_color"
        ),
        CheckConstraint(
            "color IN ('blanco', 'negro')", name="ck_jugadas_color_valido"
        ),
        CheckConstraint(
            "promocion IS NULL OR promocion IN ('Q', 'R', 'B', 'N')",
            name="ck_jugadas_promocion_valida",
        ),
    )


class ErrorModelo(Base):
    """Error de una jugada: tipo y pérdida de evaluación en centipeones."""

    __tablename__ = "errores"

    id: Mapped[int] = mapped_column(primary_key=True)
    jugada_id: Mapped[int] = mapped_column(
        ForeignKey("jugadas.id", ondelete="CASCADE"), unique=True
    )
    tipo: Mapped[str] = mapped_column(String(20))
    perdida: Mapped[int] = mapped_column(Integer)

    jugada: Mapped[JugadaModelo] = relationship(back_populates="error")

    __table_args__ = (
        CheckConstraint("perdida >= 0", name="ck_errores_perdida_no_negativa"),
        CheckConstraint(
            "tipo IN ('imprecision', 'error', 'error_grave')",
            name="ck_errores_tipo_valido",
        ),
    )


class EjercicioModelo(Base):
    """Ejercicio de repaso espaciado (1, 3, 7 y 21 días)."""

    __tablename__ = "ejercicios"

    id: Mapped[int] = mapped_column(primary_key=True)
    fen: Mapped[str] = mapped_column(Text)
    mejor_jugada: Mapped[str] = mapped_column(String(10))
    indice_intervalo: Mapped[int] = mapped_column(Integer, default=0)
    proxima_revision: Mapped[date] = mapped_column(Date)
    racha: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (
        CheckConstraint(
            "indice_intervalo BETWEEN 0 AND 3",
            name="ck_ejercicios_indice_intervalo",
        ),
        CheckConstraint("racha >= 0", name="ck_ejercicios_racha_no_negativa"),
    )

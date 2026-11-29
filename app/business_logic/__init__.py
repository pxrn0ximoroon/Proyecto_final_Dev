"""Capa de negocio de ChessLab.

Reexporta los contratos más usados para que el resto del programa escriba
``from app.business_logic import BaseStorage, NoEncontradoError`` en vez de
recordar en qué módulo estaba cada cosa. Los módulos siguen siendo importables
por separado (``from app.business_logic.errors import JugadaIlegalError``),
que es lo que se hace al probar un error concreto.

Orden de lectura de la capa::

    errors  ->  ports  ->  entidades  ->  motor  ->  clasificador
            ->  mazo  ->  partida_controller

Cada módulo solo importa de los que le preceden.
"""

from app.business_logic.errors import (
    CsvInvalidoError,
    EntradaInvalidaError,
    ErrorDominio,
    FenInvalidoError,
    JugadaIlegalError,
    NoEncontradoError,
    PartidaTerminadaError,
    RespuestaInvalidaError,
)
from app.business_logic.ports import BaseStorage

__all__ = [
    "BaseStorage",
    "CsvInvalidoError",
    "EntradaInvalidaError",
    "ErrorDominio",
    "FenInvalidoError",
    "JugadaIlegalError",
    "NoEncontradoError",
    "PartidaTerminadaError",
    "RespuestaInvalidaError",
]

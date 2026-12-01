"""Pruebas del lector de CSV de importación (``app/persistence/csv_io.py``).

El adaptador solo valida y devuelve datos: aquí se comprueban las cabeceras,
el agrupado por partida, el orden de las jugadas, la fecha, la promoción y que
cualquier dato inválido se traduzca a ``CsvInvalidoError`` antes de tocar el
dominio. El esquema es provisional hasta que Andrés valide el contrato.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.business_logic.errors import CsvInvalidoError, ErrorDominio
from app.persistence.csv_io import leer_partidas_csv

CABECERA = "partida,orden,fecha,fen,origen,destino,promocion"
FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def csv_de(*filas: str) -> str:
    return "\n".join((CABECERA, *filas)) + "\n"


def test_lee_una_jugada_y_normaliza_la_casilla():
    resultado = leer_partidas_csv(csv_de(f"amistoso,1,2026-11-30,{FEN},e2,e4,"))

    assert len(resultado) == 1
    partida = resultado[0]
    assert partida.clave == "amistoso"
    assert partida.fecha == date(2026, 11, 30)
    assert partida.fen == FEN
    assert [(m.origen, m.destino, m.promocion) for m in partida.movimientos] == [
        ("e2", "e4", None)
    ]
    assert partida.movimientos[0].notacion == "e2-e4"


def test_agrupa_y_ordena_por_numero_de_jugada():
    csv = csv_de(
        f"p,2,,{FEN},e7,e5,",
        f"q,1,,{FEN},d2,d4,",
        f"p,1,,{FEN},e2,e4,",
    )

    resultado = leer_partidas_csv(csv)

    assert [p.clave for p in resultado] == ["p", "q"]
    assert [m.notacion for m in resultado[0].movimientos] == ["e2-e4", "e7-e5"]
    assert all(p.fecha == date.today() for p in resultado)


def test_promocion_se_normaliza_a_mayuscula():
    fen_promocion = "4k3/6P1/8/8/8/8/8/4K3 w - - 0 1"
    resultado = leer_partidas_csv(csv_de(f"p,1,,{fen_promocion},g7,g8,q"))

    assert resultado[0].movimientos[0].promocion == "Q"
    assert resultado[0].movimientos[0].notacion == "g7-g8=Q"


def test_acepta_bom_y_espacios_en_las_cabeceras():
    cabecera = " partida , orden , fecha , fen , origen , destino , promocion "
    texto = "\ufeff" + cabecera + f"\n p , 1 , , {FEN} , e2 , e4 , \n"

    partida = leer_partidas_csv(texto)[0]

    assert partida.clave == "p"
    assert partida.movimientos[0].notacion == "e2-e4"


def test_la_fecha_vacia_usa_el_hoy_inyectado():
    texto = csv_de(f"p,1,,{FEN},e2,e4,")

    assert leer_partidas_csv(texto, hoy=date(2026, 11, 30))[0].fecha == date(
        2026, 11, 30
    )


def test_la_fecha_explicita_gana_sobre_el_hoy_inyectado():
    texto = csv_de(f"p,1,2020-01-02,{FEN},e2,e4,")

    assert leer_partidas_csv(texto, hoy=date(2026, 11, 30))[0].fecha == date(
        2020, 1, 2
    )


def test_hoy_no_acepta_algo_que_no_sea_fecha():
    with pytest.raises(CsvInvalidoError, match="'hoy'"):
        leer_partidas_csv(
            csv_de(f"p,1,,{FEN},e2,e4,"),
            hoy="2026-11-30",  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    ("texto", "motivo"),
    [
        ("", "vacío"),
        ("otra,cabecera\n1,2", "Cabeceras incorrectas"),
        ("partida,partida,orden,fecha,fen,origen,destino,promocion\n1,2,3,4,5,6,7,8", "Cabeceras incorrectas"),
        (CABECERA + "\n", "no tiene filas"),
        (csv_de(f",1,,{FEN},e2,e4,"), "falta la clave"),
        (csv_de(f"p,x,,{FEN},e2,e4,"), "entero"),
        (csv_de(f"p,0,,{FEN},e2,e4,"), ">= 1"),
        (csv_de(f"p,1,2026/11/30,{FEN},e2,e4,"), "AAAA-MM-DD"),
        (csv_de("p,1,2026-11-30,,e2,e4,"), "FEN inicial"),
        (csv_de("p,1,2026-11-30,fen malo,e2,e4,"), "FEN inválido"),
        (csv_de(f"p,1,,{FEN},z9,e4,"), "origen inválida"),
        (csv_de(f"p,1,,{FEN},e2,z9,"), "destino inválida"),
        (csv_de(f"p,1,,{FEN},e2,e4,K"), "promocion"),
        (csv_de(f"p,1,,{FEN},e2,e4,\np,1,,{FEN},e7,e5,"), "ya existe"),
        (csv_de(f"p,1,,{FEN},e2,e4,\np,1,,8/8/8/8/8/8/8/K6k w - - 0 1,e7,e5,"), "cambia de FEN"),
        (CABECERA + f"\np,1,,{FEN},e2,e4,,extra\n", "columnas de más"),
    ],
)
def test_datos_invalidos_se_traducen_a_csv_invalido(texto, motivo):
    with pytest.raises(CsvInvalidoError, match=motivo):
        leer_partidas_csv(texto)


def test_el_error_de_csv_es_de_entrada_y_de_dominio():
    assert issubclass(CsvInvalidoError, ErrorDominio)

    with pytest.raises(CsvInvalidoError):
        leer_partidas_csv(None)  # type: ignore[arg-type]

"""Pruebas de los modelos ORM de ``app/persistence/models.py``.

No se prueba aquí la conversión a dominio (eso será ``mappers.py``): solo el
esquema, las relaciones, los borrados en cascada y las restricciones. Se usa
SQLite en memoria, igual que hará la suite de ``SQLiteStorage``.
"""

from datetime import date, datetime

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.persistence.models import (
    AperturaModelo,
    Base,
    EjercicioModelo,
    ErrorModelo,
    JugadaModelo,
    PartidaModelo,
)


@pytest.fixture()
def session():
    """Sesión sobre una base SQLite en memoria, aislada por prueba."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    fabrica = sessionmaker(bind=engine, expire_on_commit=False)
    with fabrica() as sesion:
        yield sesion
    engine.dispose()


def crear_partida_con_jugada(session: Session) -> tuple[PartidaModelo, JugadaModelo]:
    apertura = AperturaModelo(eco="C50", nombre="Apertura italiana")
    partida = PartidaModelo(
        fecha=datetime(2026, 12, 2, 10, 30),
        resultado="*",
        estado="en curso",
        apertura=apertura,
    )
    jugada = JugadaModelo(
        orden=0,
        numero=1,
        color="blanco",
        san="e4",
        fen="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
        evaluacion=20,
        origen="e2",
        destino="e4",
        error=ErrorModelo(tipo="error_grave", perdida=250),
    )
    partida.jugadas.append(jugada)
    session.add(partida)
    session.commit()
    return partida, jugada


def test_crea_las_cinco_tablas(session):
    nombres = set(inspect(session.get_bind()).get_table_names())

    assert {"aperturas", "partidas", "jugadas", "errores", "ejercicios"} <= nombres


def test_partida_con_apertura_jugada_y_error(session):
    partida, jugada = crear_partida_con_jugada(session)

    leida = session.scalars(select(PartidaModelo)).one()

    assert leida.id == partida.id
    assert leida.resultado == "*"
    assert leida.estado == "en curso"
    assert leida.apertura.eco == "C50"
    assert len(leida.jugadas) == 1
    assert leida.jugadas[0].san == "e4"
    assert leida.jugadas[0].origen == "e2"
    assert leida.jugadas[0].destino == "e4"
    assert leida.jugadas[0].error.tipo == "error_grave"
    assert leida.jugadas[0].error.perdida == 250
    assert jugada.partida is leida


def test_jugadas_se_ordenan_por_orden_y_no_por_numero(session):
    partida = PartidaModelo(resultado="*", estado="en curso")
    partida.jugadas.extend(
        [
            JugadaModelo(
                orden=1, numero=1, color="negro", san="e5", origen="e7", destino="e5"
            ),
            JugadaModelo(
                orden=0, numero=1, color="blanco", san="e4", origen="e2", destino="e4"
            ),
        ]
    )
    session.add(partida)
    session.commit()
    session.expire_all()

    leida = session.scalars(select(PartidaModelo)).one()

    assert [jugada.orden for jugada in leida.jugadas] == [0, 1]
    assert [jugada.san for jugada in leida.jugadas] == ["e4", "e5"]


def test_borrar_partida_arrastra_jugadas_y_errores(session):
    partida, _ = crear_partida_con_jugada(session)

    session.delete(partida)
    session.commit()

    assert session.scalars(select(PartidaModelo)).all() == []
    assert session.scalars(select(JugadaModelo)).all() == []
    assert session.scalars(select(ErrorModelo)).all() == []


def test_blancas_y_negras_comparten_el_numero_de_jugada(session):
    partida = PartidaModelo(resultado="*", estado="en curso")
    partida.jugadas.extend(
        [
            JugadaModelo(
                orden=0, numero=1, color="blanco", san="e4", origen="e2", destino="e4"
            ),
            JugadaModelo(
                orden=1, numero=1, color="negro", san="e5", origen="e7", destino="e5"
            ),
        ]
    )
    session.add(partida)
    session.commit()

    assert len(partida.jugadas) == 2


def test_no_se_repiten_numero_y_color_en_la_misma_partida(session):
    partida = PartidaModelo(resultado="*", estado="en curso")
    partida.jugadas.extend(
        [
            JugadaModelo(
                orden=0, numero=1, color="blanco", san="e4", origen="e2", destino="e4"
            ),
            JugadaModelo(
                orden=1, numero=1, color="blanco", san="d4", origen="d2", destino="d4"
            ),
        ]
    )
    session.add(partida)

    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_un_error_no_se_repite_para_la_misma_jugada(session):
    partida = PartidaModelo(resultado="*", estado="en curso")
    jugada = JugadaModelo(
        orden=0,
        numero=1,
        color="blanco",
        san="e4",
        origen="e2",
        destino="e4",
        error=ErrorModelo(tipo="error", perdida=100),
    )
    partida.jugadas.append(jugada)
    session.add(partida)
    session.commit()

    session.add(ErrorModelo(jugada_id=jugada.id, tipo="imprecision", perdida=50))

    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_apertura_con_padre_e_hijos(session):
    padre = AperturaModelo(eco="C50", nombre="Apertura italiana")
    hijo = AperturaModelo(eco="C51", nombre="Gambito Evans", padre=padre)
    session.add_all([padre, hijo])
    session.commit()

    leido = session.scalars(select(AperturaModelo).where(AperturaModelo.eco == "C51")).one()

    assert leido.padre.eco == "C50"
    assert [variante.eco for variante in leido.padre.variantes] == ["C51"]


def test_ejercicio_guarda_el_estado_del_mazo(session):
    ejercicio = EjercicioModelo(
        fen="8/8/8/3pP3/8/8/8/4K2k w - d6 0 1",
        mejor_jugada="exd6",
        indice_intervalo=2,
        proxima_revision=date(2026, 12, 7),
        racha=3,
    )
    session.add(ejercicio)
    session.commit()

    leido = session.scalars(select(EjercicioModelo)).one()

    assert leido.indice_intervalo == 2
    assert leido.proxima_revision == date(2026, 12, 7)
    assert leido.racha == 3


def test_ejercicio_nuevo_empieza_en_el_primer_intervalo(session):
    ejercicio = EjercicioModelo(
        fen="8/8/8/8/8/8/8/4K2k w - - 0 1",
        mejor_jugada="Kd2",
        proxima_revision=date(2026, 12, 1),
    )
    session.add(ejercicio)
    session.commit()

    assert ejercicio.indice_intervalo == 0
    assert ejercicio.racha == 0


@pytest.mark.parametrize(
    "resultado",
    ["1-0", "0-1", "1/2-1/2", "*"],
)
def test_resultados_pgn_validos(session, resultado):
    partida = PartidaModelo(resultado=resultado, estado="en curso")
    session.add(partida)
    session.commit()

    assert partida.resultado == resultado


@pytest.mark.parametrize(
    "cambio",
    [
        {"resultado": "ganan blancas"},
        {"estado": "terminada"},
        {"ganador": "empate"},
        {"indice_intervalo": 4},
        {"perdida": -1},
    ],
)
def test_restricciones_de_la_base(session, cambio):
    if "perdida" in cambio:
        partida = PartidaModelo(resultado="*", estado="en curso")
        partida.jugadas.append(
            JugadaModelo(
                orden=0,
                numero=1,
                color="blanco",
                san="e4",
                origen="e2",
                destino="e4",
                error=ErrorModelo(tipo="error", **cambio),
            )
        )
        session.add(partida)
    elif "indice_intervalo" in cambio:
        session.add(
            EjercicioModelo(
                fen="8/8/8/8/8/8/8/4K2k w - - 0 1",
                mejor_jugada="Kd2",
                proxima_revision=date(2026, 12, 1),
                **cambio,
            )
        )
    else:
        datos = {"resultado": "*", "estado": "en curso"}
        datos.update(cambio)
        session.add(PartidaModelo(**datos))

    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


@pytest.mark.parametrize("cambio", [{"color": "verde"}, {"promocion": "K"}])
def test_restricciones_de_una_jugada(session, cambio):
    datos = {
        "orden": 0,
        "numero": 1,
        "color": "blanco",
        "san": "e4",
        "origen": "e2",
        "destino": "e4",
    }
    datos.update(cambio)
    partida = PartidaModelo(resultado="*", estado="en curso")
    partida.jugadas.append(JugadaModelo(**datos))
    session.add(partida)

    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

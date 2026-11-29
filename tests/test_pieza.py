"""Pruebas de las piezas, con un tablero falso.

Cada pieza se prueba **sin** ``Tablero``: basta un objeto que responda a
``obtener``, ``en_juego``, ``puede_capturar_al_paso`` y ``destinos_de_enroque``.
Eso es el puerto ``TableroParaPiezas`` y permite verificar la geometría de cada
pieza en aislamiento; las reglas completas (jaque, clavadas) se prueban en
``test_tablero.py`` cuando exista.
"""

import pytest

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.pieza import (
    Alfil,
    Caballo,
    Dama,
    Peon,
    Pieza,
    Rey,
    Torre,
    clase_de_pieza,
)
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.errors import EntradaInvalidaError, ErrorDominio


def p(texto: str) -> Posicion:
    return Posicion.desde_notacion(texto)


def casillas(destinos: list[Posicion]) -> set[str]:
    """Convierte destinos a un conjunto de notaciones para comparar fácil."""
    return {destino.notacion for destino in destinos}


class TableroFalso:
    """Implementación mínima de ``TableroParaPiezas`` para las pruebas."""

    def __init__(self, *piezas: Pieza, al_paso: str | None = None, enroques: tuple[str, ...] = ()):
        self._piezas = {pieza.posicion: pieza for pieza in piezas}
        self._al_paso = p(al_paso) if al_paso is not None else None
        self._enroques = [p(casilla) for casilla in enroques]

    def obtener(self, posicion: Posicion) -> Pieza | None:
        return self._piezas.get(posicion)

    def en_juego(self, posicion: Posicion) -> bool:
        return posicion in self._piezas

    def puede_capturar_al_paso(self, peon: Pieza, destino: Posicion) -> bool:
        return destino == self._al_paso

    def destinos_de_enroque(self, rey: Pieza) -> list[Posicion]:
        return list(self._enroques)


# ----------------------------------------------------------------------
# Propiedades comunes
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "clase,letra,valor",
    [
        (Peon, "P", 1),
        (Caballo, "N", 3),
        (Alfil, "B", 3),
        (Torre, "R", 5),
        (Dama, "Q", 9),
        (Rey, "K", 0),
    ],
)
def test_letra_fen_y_valor_material(clase, letra, valor):
    blanca = clase(Color.BLANCO, p("e4"))
    negra = clase(Color.NEGRO, p("e4"))

    assert blanca.letra_fen == letra
    assert negra.letra_fen == letra.lower()
    assert blanca.valor == valor


def test_con_posicion_conserva_clase_y_color_y_no_muta_la_original():
    torre = Torre(Color.NEGRO, p("a8"))

    copia = torre.con_posicion(p("d4"))

    assert type(copia) is Torre
    assert copia.color is Color.NEGRO
    assert copia.posicion == p("d4")
    assert torre.posicion == p("a8")


def test_igualdad_y_hash_por_clase_color_y_casilla():
    assert Peon(Color.BLANCO, p("e2")) == Peon(Color.BLANCO, p("e2"))
    assert Peon(Color.BLANCO, p("e2")) != Peon(Color.NEGRO, p("e2"))
    assert Peon(Color.BLANCO, p("e2")) != Caballo(Color.BLANCO, p("e2"))
    assert len({Peon(Color.BLANCO, p("e2")), Peon(Color.BLANCO, p("e2"))}) == 1


def test_una_pieza_exige_color_y_posicion_validos():
    with pytest.raises(ErrorDominio):
        Peon("blanco", p("e2"))  # type: ignore[arg-type]
    with pytest.raises(ErrorDominio):
        Peon(Color.BLANCO, "e2")  # type: ignore[arg-type]


def test_nombre_descriptivo():
    assert Peon(Color.NEGRO, p("e7")).nombre == "Peon negro"


def test_clase_de_pieza_por_letra():
    assert clase_de_pieza("q") is Dama
    assert clase_de_pieza("N") is Caballo


@pytest.mark.parametrize("letra", ["x", "", None])
def test_clase_de_pieza_desconocida(letra):
    with pytest.raises(EntradaInvalidaError):
        clase_de_pieza(letra)


# ----------------------------------------------------------------------
# Peón
# ----------------------------------------------------------------------


def test_peon_blanco_en_su_fila_inicial_avanza_una_o_dos():
    peon = Peon(Color.BLANCO, p("e2"))
    assert casillas(peon.destinos_candidatos(TableroFalso(peon))) == {"e3", "e4"}


def test_peon_negro_en_su_fila_inicial_avanza_hacia_abajo():
    peon = Peon(Color.NEGRO, p("e7"))
    assert casillas(peon.destinos_candidatos(TableroFalso(peon))) == {"e6", "e5"}


def test_peon_fuera_de_su_fila_inicial_solo_avanza_una():
    peon = Peon(Color.BLANCO, p("e3"))
    assert casillas(peon.destinos_candidatos(TableroFalso(peon))) == {"e4"}


def test_peon_bloqueado_de_frente_no_puede_avanzar():
    peon = Peon(Color.BLANCO, p("e2"))
    bloqueo = Peon(Color.NEGRO, p("e3"))
    assert casillas(peon.destinos_candidatos(TableroFalso(peon, bloqueo))) == set()


def test_peon_con_la_casilla_del_doble_ocupada_solo_avanza_una():
    peon = Peon(Color.BLANCO, p("e2"))
    obstaculo = Peon(Color.NEGRO, p("e4"))
    assert casillas(peon.destinos_candidatos(TableroFalso(peon, obstaculo))) == {"e3"}


def test_peon_captura_en_diagonal_solo_piezas_enemigas():
    peon = Peon(Color.BLANCO, p("e4"))
    enemigo = Peon(Color.NEGRO, p("d5"))
    propio = Peon(Color.BLANCO, p("f5"))

    destinos = casillas(peon.destinos_candidatos(TableroFalso(peon, enemigo, propio)))

    assert "d5" in destinos
    assert "f5" not in destinos


def test_peon_puede_capturar_al_paso_si_el_tablero_lo_permite():
    peon = Peon(Color.BLANCO, p("e5"))
    tablero = TableroFalso(peon, al_paso="d6")

    assert "d6" in casillas(peon.destinos_candidatos(tablero))


def test_peon_no_captura_al_paso_si_no_hay_derecho():
    peon = Peon(Color.BLANCO, p("e5"))
    assert "d6" not in casillas(peon.destinos_candidatos(TableroFalso(peon)))


# ----------------------------------------------------------------------
# Caballo
# ----------------------------------------------------------------------


def test_caballo_en_b1_tiene_tres_destinos():
    caballo = Caballo(Color.BLANCO, p("b1"))
    assert casillas(caballo.destinos_candidatos(TableroFalso(caballo))) == {"a3", "c3", "d2"}


def test_caballo_salta_por_encima_de_las_piezas_vecinas():
    caballo = Caballo(Color.BLANCO, p("d4"))
    vecinos = [Peon(Color.BLANCO, p(c)) for c in ("c4", "d3", "e4", "c3", "e3", "c5", "d5", "e5")]

    assert len(caballo.destinos_candidatos(TableroFalso(caballo, *vecinos))) == 8


def test_caballo_no_cae_sobre_pieza_propia_pero_si_captura_enemiga():
    caballo = Caballo(Color.BLANCO, p("b1"))
    propio = Peon(Color.BLANCO, p("c3"))
    enemigo = Peon(Color.NEGRO, p("d2"))

    destinos = casillas(caballo.destinos_candidatos(TableroFalso(caballo, propio, enemigo)))

    assert "c3" not in destinos
    assert "d2" in destinos
    assert "a3" in destinos


# ----------------------------------------------------------------------
# Piezas deslizadoras
# ----------------------------------------------------------------------


def test_torre_se_detiene_ante_pieza_propia_y_captura_la_enemiga():
    torre = Torre(Color.BLANCO, p("d4"))
    propia = Peon(Color.BLANCO, p("d6"))
    enemiga = Peon(Color.NEGRO, p("g4"))

    destinos = casillas(torre.destinos_candidatos(TableroFalso(torre, propia, enemiga)))

    assert {"d5", "d3", "d2", "d1", "c4", "b4", "a4", "e4", "f4", "g4"} <= destinos
    assert "d6" not in destinos  # no puede ocupar su propia pieza
    assert "d7" not in destinos  # ni saltar por encima
    assert "h4" not in destinos  # ni seguir después de capturar


def test_alfil_recorre_las_diagonales():
    alfil = Alfil(Color.BLANCO, p("c1"))
    propia = Peon(Color.BLANCO, p("e3"))

    destinos = casillas(alfil.destinos_candidatos(TableroFalso(alfil, propia)))

    assert destinos == {"d2", "b2", "a3"}


def test_dama_combina_rectas_y_diagonales():
    dama = Dama(Color.BLANCO, p("d4"))
    destinos = casillas(dama.destinos_candidatos(TableroFalso(dama)))

    assert {"d8", "d1", "a4", "h4", "a1", "h8", "a7", "g1"} <= destinos


# ----------------------------------------------------------------------
# Rey
# ----------------------------------------------------------------------


def test_rey_en_el_centro_tiene_ocho_destinos():
    rey = Rey(Color.BLANCO, p("d4"))
    assert len(rey.destinos_candidatos(TableroFalso(rey))) == 8


def test_rey_en_la_esquina_tiene_tres_destinos():
    rey = Rey(Color.BLANCO, p("a1"))
    assert casillas(rey.destinos_candidatos(TableroFalso(rey))) == {"a2", "b1", "b2"}


def test_rey_suma_los_destinos_de_enroque_que_da_el_tablero():
    rey = Rey(Color.BLANCO, p("e1"))
    tablero = TableroFalso(rey, enroques=("g1", "c1"))

    destinos = casillas(rey.destinos_candidatos(tablero))

    assert {"g1", "c1"} <= destinos
    assert {"d1", "d2", "e2", "f1", "f2"} <= destinos

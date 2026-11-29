"""Pruebas de ``Tablero``: reglas que dependen de la posición completa.

Cada prueba usa una posición mínima en FEN (con los dos reyes) para que se lea
qué se está comprobando. Las cuentas grandes de jugadas están en
``test_perft.py``; aquí se aísla cada regla.
"""

import pytest

from apoyo import tablero_desde_fen
from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.pieza import Alfil, Caballo, Dama, Peon, Rey, Torre
from app.business_logic.entidades.posicion import Posicion
from app.business_logic.entidades.tablero import DERECHOS_INICIALES, Tablero
from app.business_logic.errors import ErrorDominio, JugadaIlegalError


def p(texto: str) -> Posicion:
    return Posicion.desde_notacion(texto)


def tablero(fen: str) -> Tablero:
    return tablero_desde_fen(fen)[0]


def destinos(tablero_: Tablero, color: Color) -> set[str]:
    return {movimiento.notacion for movimiento in tablero_.movimientos_legales(color)}


# ----------------------------------------------------------------------
# Construcción y acceso
# ----------------------------------------------------------------------


def test_posicion_inicial_tiene_32_piezas_y_los_cuatro_derechos():
    inicial = Tablero.posicion_inicial()

    assert len(inicial) == 32
    assert len(inicial.piezas(Color.BLANCO)) == 16
    assert len(inicial.piezas(Color.NEGRO)) == 16
    assert inicial.derechos_enroque == set(DERECHOS_INICIALES)
    assert inicial.rey_de(Color.BLANCO).posicion == p("e1")
    assert inicial.rey_de(Color.NEGRO).posicion == p("e8")


def test_no_se_puede_colocar_una_pieza_sobre_otra():
    inicial = Tablero.posicion_inicial()

    with pytest.raises(ErrorDominio):
        inicial.colocar(Peon(Color.BLANCO, p("e2")))


def test_retirar_y_obtener():
    inicial = Tablero.posicion_inicial()

    pieza = inicial.retirar(p("e2"))

    assert isinstance(pieza, Peon)
    assert inicial.obtener(p("e2")) is None
    assert inicial.retirar(p("e2")) is None


def test_piezas_filtra_por_color():
    inicial = Tablero.posicion_inicial()

    assert all(pieza.color is Color.BLANCO for pieza in inicial.piezas(Color.BLANCO))
    assert len(inicial.piezas()) == 32


def test_rey_de_devuelve_none_si_no_hay_rey():
    vacio = Tablero([Peon(Color.BLANCO, p("e4"))])
    assert vacio.rey_de(Color.BLANCO) is None


def test_clonar_es_independiente():
    inicial = Tablero.posicion_inicial()
    copia = inicial.clonar()

    copia.aplicar(Movimiento(p("e2"), p("e4")))

    assert inicial.obtener(p("e2")) is not None
    assert inicial.obtener(p("e4")) is None
    assert copia.obtener(p("e4")) is not None


# ----------------------------------------------------------------------
# Amenazas y jaque
# ----------------------------------------------------------------------


def test_el_peon_ataca_en_diagonal_y_no_hacia_delante():
    """Corrección del fallo heredado: el avance recto no es una amenaza."""
    blancas = tablero("4k3/8/8/8/4P3/8/8/4K3 w - - 0 1")

    assert blancas.es_ataqueada(p("d5"), Color.BLANCO)
    assert blancas.es_ataqueada(p("f5"), Color.BLANCO)
    assert not blancas.es_ataqueada(p("e5"), Color.BLANCO)

    negras = tablero("4k3/8/8/8/4p3/8/8/4K3 b - - 0 1")
    assert negras.es_ataqueada(p("d3"), Color.NEGRO)
    assert not negras.es_ataqueada(p("e3"), Color.NEGRO)


def test_el_caballo_ataca_sus_ocho_saltos():
    t = tablero("4k3/8/8/8/8/8/8/1N2K3 w - - 0 1")

    for casilla in ("a3", "c3", "d2"):
        assert t.es_ataqueada(p(casilla), Color.BLANCO)
    assert not t.es_ataqueada(p("b3"), Color.BLANCO)


def test_los_reyes_se_amenazan_en_casillas_contiguas():
    # Rey negro en e3 y rey blanco en e1: e2 y d2 son adyacentes al negro,
    # e1 está a dos casillas y no está amenazada por el rey.
    t = tablero("8/8/8/8/8/4k3/8/4K3 b - - 0 1")

    assert t.es_ataqueada(p("e2"), Color.NEGRO)
    assert t.es_ataqueada(p("d2"), Color.NEGRO)
    assert not t.es_ataqueada(p("e1"), Color.NEGRO)


def test_la_torre_no_ataca_detras_de_un_obstaculo():
    t = tablero("4k3/8/8/8/8/4P3/4R3/4K3 w - - 0 1")

    assert t.es_ataqueada(p("e3"), Color.BLANCO)  # la casilla del obstáculo se defiende
    assert not t.es_ataqueada(p("e4"), Color.BLANCO)
    assert not t.es_ataqueada(p("e8"), Color.BLANCO)


def test_esta_en_jaque():
    t = tablero("4k3/8/8/8/8/8/4R3/4K3 b - - 0 1")

    assert t.esta_en_jaque(Color.NEGRO)
    assert not t.esta_en_jaque(Color.BLANCO)


def test_esta_en_jaque_sin_rey_es_error_de_dominio():
    with pytest.raises(ErrorDominio):
        Tablero([Peon(Color.BLANCO, p("e4"))]).esta_en_jaque(Color.BLANCO)


# ----------------------------------------------------------------------
# Enroque
# ----------------------------------------------------------------------


def test_el_rey_puede_enrocar_por_los_dos_lados():
    t = tablero("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    movimientos = destinos(t, Color.BLANCO)

    assert "e1-g1" in movimientos
    assert "e1-c1" in movimientos
    assert len([m for m in movimientos if m.startswith("e1-")]) == 7


def test_sin_derecho_no_hay_enroque():
    t = tablero("r3k2r/8/8/8/8/8/8/R3K2R w - - 0 1")
    movimientos = destinos(t, Color.BLANCO)

    assert "e1-g1" not in movimientos
    assert "e1-c1" not in movimientos
    assert len([m for m in movimientos if m.startswith("e1-")]) == 5


def test_no_se_enroca_si_el_camino_del_rey_esta_amenazado():
    # La torre negra de f8 ataca toda la columna f: el rey no puede pasar por f1
    # ni quedarse en f2, pero el enroque largo sigue disponible.
    t = tablero("r3kr2/8/8/8/8/8/8/R3K2R w KQ - 0 1")
    movimientos = destinos(t, Color.BLANCO)

    assert "e1-c1" in movimientos
    assert "e1-g1" not in movimientos
    assert "e1-f1" not in movimientos
    assert "e1-f2" not in movimientos
    assert len([m for m in movimientos if m.startswith("e1-")]) == 4


def test_enrocar_mueve_tambien_la_torre():
    corto = tablero("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    corto.aplicar(Movimiento(p("e1"), p("g1")))
    assert isinstance(corto.obtener(p("g1")), Rey)
    assert isinstance(corto.obtener(p("f1")), Torre)
    assert corto.obtener(p("h1")) is None

    largo = tablero("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    largo.aplicar(Movimiento(p("e1"), p("c1")))
    assert isinstance(largo.obtener(p("c1")), Rey)
    assert isinstance(largo.obtener(p("d1")), Torre)
    assert largo.obtener(p("a1")) is None


def test_mover_el_rey_quita_sus_derechos():
    t = tablero("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    t.aplicar(Movimiento(p("e1"), p("e2")))

    assert t.derechos_enroque == {"k", "q"}


def test_mover_una_torre_quita_su_derecho():
    t = tablero("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    t.aplicar(Movimiento(p("a1"), p("a2")))

    assert "Q" not in t.derechos_enroque
    assert "K" in t.derechos_enroque


def test_destinos_de_enroque_solo_para_reyes():
    t = tablero("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    assert t.destinos_de_enroque(t.obtener(p("a1"))) == []


# ----------------------------------------------------------------------
# Captura al paso
# ----------------------------------------------------------------------


def test_captura_al_paso_disponible():
    t = tablero("8/8/8/3pP3/8/8/8/4K2k w - d6 0 1")

    assert Movimiento(p("e5"), p("d6")) in t.movimientos_legales(Color.BLANCO)


def test_captura_al_paso_retira_el_peon_victima():
    t = tablero("8/8/8/3pP3/8/8/8/4K2k w - d6 0 1")

    capturada = t.aplicar(Movimiento(p("e5"), p("d6")))

    assert isinstance(capturada, Peon)
    assert capturada.color is Color.NEGRO
    assert t.obtener(p("d5")) is None
    assert isinstance(t.obtener(p("d6")), Peon)


def test_no_hay_captura_al_paso_si_la_ultima_jugada_no_fue_doble():
    t = tablero("8/8/8/3pP3/8/8/8/4K2k w - - 0 1")
    t.ultima_jugada = Movimiento(p("d7"), p("d6"))

    assert not t.puede_capturar_al_paso(t.obtener(p("e5")), p("d6"))


def test_puede_capturar_al_paso_solo_con_peon():
    t = tablero("8/8/8/3pP3/8/8/8/4K2k w - d6 0 1")
    assert not t.puede_capturar_al_paso(t.obtener(p("e1")), p("d6"))


# ----------------------------------------------------------------------
# Promoción
# ----------------------------------------------------------------------


def test_un_peon_que_llega_a_la_ultima_fila_produce_cuatro_jugadas():
    t = tablero("8/4P3/8/8/8/8/8/4K2k w - - 0 1")
    movimientos = destinos(t, Color.BLANCO)

    assert {
        "e7-e8=Q",
        "e7-e8=R",
        "e7-e8=B",
        "e7-e8=N",
    } <= movimientos


def test_la_promocion_por_captura_tambien_se_expande():
    t = tablero("3n2k1/4P3/8/8/8/8/8/4K3 w - - 0 1")
    movimientos = destinos(t, Color.BLANCO)

    assert len([m for m in movimientos if m.startswith("e7-d8=")]) == 4
    assert len([m for m in movimientos if m.startswith("e7-e8=")]) == 4


def test_no_se_puede_promocionar_sin_elegir_pieza():
    t = tablero("8/4P3/8/8/8/8/8/4K2k w - - 0 1")

    assert not t.es_legal(Movimiento(p("e7"), p("e8")))
    assert t.es_legal(Movimiento(p("e7"), p("e8"), Dama))


def test_aplicar_promocion_crea_la_pieza_elegida():
    t = tablero("8/4P3/8/8/8/8/8/4K2k w - - 0 1")

    t.aplicar(Movimiento(p("e7"), p("e8"), Caballo))

    assert isinstance(t.obtener(p("e8")), Caballo)
    assert t.obtener(p("e7")) is None


def test_no_se_puede_promocionar_antes_de_la_ultima_fila():
    t = tablero("8/8/4P3/8/8/8/8/4K2k w - - 0 1")

    assert not t.es_legal(Movimiento(p("e6"), p("e7"), Dama))


# ----------------------------------------------------------------------
# Legalidad: jaques, clavadas y piezas propias
# ----------------------------------------------------------------------


def test_una_pieza_clavada_no_puede_salirse_de_la_linea():
    t = tablero("4r1k1/8/8/8/8/8/4R3/4K3 w - - 0 1")

    assert not t.es_legal(Movimiento(p("e2"), p("d2")))
    assert t.es_legal(Movimiento(p("e2"), p("e8")))  # captura la torre que clava
    assert t.es_legal(Movimiento(p("e2"), p("e3")))  # sigue en la línea


def test_no_se_puede_capturar_una_pieza_propia():
    inicial = Tablero.posicion_inicial()
    assert not inicial.es_legal(Movimiento(p("a1"), p("a2")))


def test_aplicar_una_jugada_ilegal_lanza_error():
    inicial = Tablero.posicion_inicial()

    with pytest.raises(JugadaIlegalError):
        inicial.aplicar(Movimiento(p("e2"), p("e5")))


def test_una_jugada_legal_no_deja_el_rey_en_jaque():
    t = tablero("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    assert t.es_legal(Movimiento(p("e1"), p("e2")))


# ----------------------------------------------------------------------
# Clave de posición
# ----------------------------------------------------------------------


def test_la_clave_cambia_al_mover_y_coincide_entre_copias():
    inicial = Tablero.posicion_inicial()
    copia = inicial.clonar()

    assert inicial.clave() == copia.clave()

    copia.aplicar(Movimiento(p("e2"), p("e4")))
    assert inicial.clave() != copia.clave()


def test_la_clave_incluye_la_casilla_al_paso():
    sin_paso = tablero("4k3/8/8/8/4P3/8/8/4K3 b - - 0 1")
    con_paso = tablero("4k3/8/8/8/4P3/8/8/4K3 b - e3 0 1")

    assert sin_paso.clave() != con_paso.clave()


def test_str_dibuja_las_ocho_filas():
    dibujo = str(Tablero.posicion_inicial())

    assert dibujo.count("\n") == 8
    assert "a b c d e f g h" in dibujo

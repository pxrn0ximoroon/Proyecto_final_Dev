"""El tablero: todas las reglas que dependen de la posición completa.

Reparto de responsabilidades:

- **Pieza** sabe a qué casillas podría ir por su geometría.
- **Tablero** sabe qué jugadas son legales de verdad: descarta las que dejan al
  rey propio en jaque, gestiona el enroque (derechos, torre, casillas
  amenazadas), la captura al paso y la promoción.

Para decidir si una jugada es legal se aplica sobre un **clon** y se comprueba
que el rey propio no quede amenazado. Es la forma más simple y la que menos
casos especiales necesita: cubre sola las clavadas, los jaques descubiertos y el
rey que no puede acercarse a otro. La alternativa (calcular clavadas y rayos a
mano) es más rápida pero mucho más fácil de equivocar.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.business_logic.entidades.color import Color
from app.business_logic.entidades.movimiento import Movimiento
from app.business_logic.entidades.pieza import (
    PIEZAS_PROMOCION,
    Alfil,
    Caballo,
    Dama,
    Peon,
    Pieza,
    Rey,
    Torre,
)
from app.business_logic.entidades.posicion import (
    DESPLAZAMIENTOS_CABALLO,
    DESPLAZAMIENTOS_REY,
    DIAGONALES,
    ORTOGONALES,
    Posicion,
)
from app.business_logic.errors import ErrorDominio, JugadaIlegalError

__all__ = ["DERECHOS_INICIALES", "Tablero"]

# Derechos de enroque de la posición inicial: corto y largo de cada color.
DERECHOS_INICIALES = frozenset({"K", "Q", "k", "q"})
DERECHOS_VALIDOS = frozenset({"K", "Q", "k", "q"})

# Orden de las piezas mayores en la primera fila: torre, caballo, alfil, dama,
# rey, alfil, caballo, torre.
PRIMERA_FILA: tuple[tuple[type[Pieza], int], ...] = (
    (Torre, 0),
    (Caballo, 1),
    (Alfil, 2),
    (Dama, 3),
    (Rey, 4),
    (Alfil, 5),
    (Caballo, 6),
    (Torre, 7),
)

FILA_INICIAL_PEONES = {Color.BLANCO: 1, Color.NEGRO: 6}

# Opciones de enroque:
#   (columna destino, columna de la torre, columnas que deben estar vacías,
#    columnas por las que pasa el rey y que no pueden estar amenazadas)
# - corto: e1->g1, torre h1, vacías f1/g1, camino e1-f1-g1
# - largo: e1->c1, torre a1, vacías b1/c1/d1, camino e1-d1-c1
OPCIONES_ENROQUE = (
    (6, 7, (5, 6), (4, 5, 6)),
    (2, 0, (1, 2, 3), (4, 3, 2)),
)

# Si una torre sale (o es capturada) en su casilla inicial, se pierde el
# derecho de enroque de ese lado.
DERECHO_POR_CASILLA_TORRE = {
    Posicion(7, 0): "K",
    Posicion(0, 0): "Q",
    Posicion(7, 7): "k",
    Posicion(0, 7): "q",
}


class Tablero:
    """Las 64 casillas y las reglas que dependen de todas las piezas a la vez."""

    def __init__(
        self,
        piezas: Iterable[Pieza] = (),
        derechos_enroque: Iterable[str] | None = None,
        ultima_jugada: Movimiento | None = None,
    ) -> None:
        self._piezas: dict[Posicion, Pieza] = {}
        for pieza in piezas:
            self.colocar(pieza)

        derechos = set(derechos_enroque or ())
        invalidos = derechos - DERECHOS_VALIDOS
        if invalidos:
            raise ErrorDominio(f"Derechos de enroque inválidos: {sorted(invalidos)}.")
        self.derechos_enroque: set[str] = derechos

        # La última jugada es lo único que permite saber si hay captura al paso
        # disponible en el turno siguiente.
        self.ultima_jugada = ultima_jugada

    # ------------------------------------------------------------------
    # Construcción
    # ------------------------------------------------------------------

    @classmethod
    def posicion_inicial(cls) -> Tablero:
        """Tablero con la disposición inicial estándar y los cuatro derechos."""
        piezas: list[Pieza] = []
        for color in (Color.BLANCO, Color.NEGRO):
            fila = 0 if color is Color.BLANCO else 7
            for clase, columna in PRIMERA_FILA:
                piezas.append(clase(color, Posicion(columna, fila)))
            for columna in range(8):
                piezas.append(Peon(color, Posicion(columna, FILA_INICIAL_PEONES[color])))
        return cls(piezas, DERECHOS_INICIALES)

    def clonar(self) -> Tablero:
        """Copia independiente para simular jugadas.

        No se copian las piezas: son inmutables y ``con_posicion`` devuelve una
        nueva. Se copian el diccionario (la estructura) y los derechos, para que
        mover en el clon no afecte al tablero real.
        """
        return Tablero(list(self._piezas.values()), set(self.derechos_enroque), self.ultima_jugada)

    # ------------------------------------------------------------------
    # Acceso al contenido
    # ------------------------------------------------------------------

    def colocar(self, pieza: Pieza) -> None:
        """Coloca una pieza; falla si la casilla ya está ocupada."""
        if not isinstance(pieza, Pieza):
            raise ErrorDominio("Solo se pueden colocar piezas.")
        if pieza.posicion in self._piezas:
            raise ErrorDominio(f"La casilla {pieza.posicion.notacion} ya está ocupada.")
        self._piezas[pieza.posicion] = pieza

    def retirar(self, posicion: Posicion) -> Pieza | None:
        """Quita la pieza de una casilla y la devuelve (``None`` si estaba vacía)."""
        return self._piezas.pop(posicion, None)

    def obtener(self, posicion: Posicion) -> Pieza | None:
        """Pieza que ocupa la casilla, o ``None``."""
        return self._piezas.get(posicion)

    def en_juego(self, posicion: Posicion) -> bool:
        """True si la casilla está ocupada."""
        return posicion in self._piezas

    def limpiar(self) -> None:
        """Vacía el tablero y reinicia derechos y última jugada (para pruebas)."""
        self._piezas.clear()
        self.derechos_enroque.clear()
        self.ultima_jugada = None

    def piezas(self, color: Color | None = None) -> list[Pieza]:
        """Piezas del tablero, filtradas por color, en orden de casilla."""
        return sorted(
            (pieza for pieza in self._piezas.values() if color is None or pieza.color is color),
            key=lambda pieza: pieza.posicion,
        )

    def rey_de(self, color: Color) -> Rey | None:
        """Rey de un color, o ``None`` si no está en el tablero."""
        for pieza in self._piezas.values():
            if isinstance(pieza, Rey) and pieza.color is color:
                return pieza
        return None

    def __len__(self) -> int:
        return len(self._piezas)

    def __repr__(self) -> str:
        return f"Tablero({len(self._piezas)} piezas)"

    # ------------------------------------------------------------------
    # Amenazas y jaque
    # ------------------------------------------------------------------

    def es_ataqueada(self, posicion: Posicion, por: Color) -> bool:
        """True si alguna pieza de ``por`` ataca esa casilla.

        Se mira **desde la casilla hacia fuera**, no se genera el tablero de
        ataques entero: es lo que se llama en cada nodo del motor y en cada
        simulación de legalidad.

        Detalle de reglas: una pieza ataca una casilla aunque no pueda moverse
        allí porque dejaría a su rey en jaque (FIDE 3.1.3). Por eso no se
        comprueba la seguridad del rey atacante.

        Corrección respecto al proyecto base: los peones atacan **solo en
        diagonal**. Allí se contaba también el avance recto, lo que declaraba en
        jaque a un rey que estuviera delante de un peón enemigo (situación
        legal: el peón no captura hacia delante).
        """
        # Peones: atacan en diagonal. Un peón blanco en (c-1, f-1) o (c+1, f-1)
        # ataca la casilla (c, f); por eso se busca al revés de su avance.
        avance = 1 if por is Color.BLANCO else -1
        for columnas in (-1, 1):
            origen = posicion.desplazar(columnas, -avance)
            if origen is not None:
                pieza = self._piezas.get(origen)
                if isinstance(pieza, Peon) and pieza.color is por:
                    return True

        # Caballos.
        for columnas, filas in DESPLAZAMIENTOS_CABALLO:
            origen = posicion.desplazar(columnas, filas)
            if origen is not None:
                pieza = self._piezas.get(origen)
                if isinstance(pieza, Caballo) and pieza.color is por:
                    return True

        # Reyes: dos reyes no pueden estar en casillas contiguas.
        for columnas, filas in DESPLAZAMIENTOS_REY:
            origen = posicion.desplazar(columnas, filas)
            if origen is not None:
                pieza = self._piezas.get(origen)
                if isinstance(pieza, Rey) and pieza.color is por:
                    return True

        # Deslizantes: se camina hacia fuera y se mira la primera pieza.
        for direcciones, clases in ((ORTOGONALES, (Torre, Dama)), (DIAGONALES, (Alfil, Dama))):
            for columnas, filas in direcciones:
                destino = posicion.desplazar(columnas, filas)
                while destino is not None:
                    pieza = self._piezas.get(destino)
                    if pieza is not None:
                        if pieza.color is por and isinstance(pieza, clases):
                            return True
                        break
                    destino = destino.desplazar(columnas, filas)

        return False

    def esta_en_jaque(self, color: Color) -> bool:
        """True si el rey de ``color`` está amenazado.

        Lanza
        -----
        ErrorDominio
            Si ese color no tiene rey: una posición así es imposible y hay que
            detectarla antes de seguir generando jugadas.
        """
        rey = self.rey_de(color)
        if rey is None:
            raise ErrorDominio(f"No hay rey {color.value} en el tablero.")
        return self.es_ataqueada(rey.posicion, color.contrario)

    # ------------------------------------------------------------------
    # Generación de jugadas legales
    # ------------------------------------------------------------------

    def movimientos_legales(self, color: Color) -> list[Movimiento]:
        """Todas las jugadas legales del color, con la promoción ya expandida.

        Un peón que llega a la última fila produce **cuatro** movimientos (dama,
        torre, alfil y caballo), porque son cuatro jugadas distintas. Así el
        número que cuenta el *perft* coincide con la referencia.
        """
        movimientos: list[Movimiento] = []
        for pieza in self.piezas(color):
            for destino in pieza.destinos_candidatos(self):
                objetivo = self._piezas.get(destino)
                # No se captura una pieza propia ni un rey (la partida habría
                # terminado antes; se rechaza para no crear posiciones imposibles).
                if objetivo is not None and (
                    objetivo.color is color or isinstance(objetivo, Rey)
                ):
                    continue
                if isinstance(pieza, Peon) and destino.fila in (0, 7):
                    for clase in PIEZAS_PROMOCION:
                        movimiento = Movimiento(pieza.posicion, destino, clase)
                        if self._es_legal_simulando(movimiento, color):
                            movimientos.append(movimiento)
                else:
                    movimiento = Movimiento(pieza.posicion, destino)
                    if self._es_legal_simulando(movimiento, color):
                        movimientos.append(movimiento)
        return movimientos

    def es_legal(self, movimiento: Movimiento) -> bool:
        """True si la jugada existe y no deja al rey propio en jaque.

        Se comprueba en este orden: hay pieza, no se captura algo propio ni un
        rey, el destino está entre los candidatos de la pieza, la promoción es
        coherente y, por último, se simula la jugada.
        """
        pieza = self._piezas.get(movimiento.origen)
        if pieza is None:
            return False

        objetivo = self._piezas.get(movimiento.destino)
        if objetivo is not None and (objetivo.color is pieza.color or isinstance(objetivo, Rey)):
            return False

        if movimiento.destino not in pieza.destinos_candidatos(self):
            return False

        # Si el peón llega a la última fila hay que elegir pieza; si no llega,
        # no se puede elegir.
        promociona = isinstance(pieza, Peon) and movimiento.destino.fila in (0, 7)
        if promociona != (movimiento.promocion is not None):
            return False

        return self._es_legal_simulando(movimiento, pieza.color)

    def _es_legal_simulando(self, movimiento: Movimiento, color: Color) -> bool:
        """Aplica la jugada sobre un clon y mira si el rey propio sigue a salvo."""
        simulacion = self.clonar()
        simulacion._aplicar(movimiento)
        rey = simulacion.rey_de(color)
        return rey is not None and not simulacion.es_ataqueada(rey.posicion, color.contrario)

    # ------------------------------------------------------------------
    # Ejecución
    # ------------------------------------------------------------------

    def aplicar(self, movimiento: Movimiento) -> Pieza | None:
        """Ejecuta una jugada legal y devuelve la pieza capturada (o ``None``)."""
        if not self.es_legal(movimiento):
            raise JugadaIlegalError(f"Movimiento no permitido: {movimiento.notacion}.")
        return self._aplicar(movimiento)

    def _aplicar(self, movimiento: Movimiento) -> Pieza | None:
        """Ejecuta el movimiento sin validar la legalidad.

        Solo para simulaciones internas (``_es_legal_simulando``) y para el
        *perft* de las pruebas, donde las jugadas ya salieron de
        ``movimientos_legales``. El resto del programa debe usar ``aplicar``.
        """
        pieza = self._piezas.get(movimiento.origen)
        if pieza is None:
            raise JugadaIlegalError(f"No hay pieza en {movimiento.origen.notacion}.")

        capturada = self._piezas.pop(movimiento.destino, None)

        # Captura al paso: el destino está vacío y el peón se mueve en diagonal.
        # La víctima está en la misma fila desde la que sale el peón.
        if capturada is None and isinstance(pieza, Peon) and (
            movimiento.destino.columna != movimiento.origen.columna
        ):
            capturada = self._piezas.pop(
                Posicion(movimiento.destino.columna, movimiento.origen.fila), None
            )

        self._piezas.pop(movimiento.origen, None)

        if movimiento.promocion is not None:
            nueva = movimiento.promocion(pieza.color, movimiento.destino)
        else:
            nueva = pieza.con_posicion(movimiento.destino)
        self._piezas[movimiento.destino] = nueva

        # En el enroque la torre se mueve a la vez que el rey.
        if isinstance(pieza, Rey) and movimiento.es_enroque:
            self._mover_torre_enroque(movimiento)

        self._actualizar_derechos_enroque(pieza, movimiento, capturada)
        self.ultima_jugada = movimiento
        return capturada

    def _mover_torre_enroque(self, movimiento: Movimiento) -> None:
        """Coloca la torre en su casilla final después de enrocar."""
        columna_torre = 7 if movimiento.destino.columna == 6 else 0
        torre = self._piezas.pop(Posicion(columna_torre, movimiento.origen.fila), None)
        if not isinstance(torre, Torre):
            return
        columna_destino = 5 if movimiento.destino.columna == 6 else 3
        posicion = Posicion(columna_destino, movimiento.origen.fila)
        self._piezas[posicion] = torre.con_posicion(posicion)

    def _actualizar_derechos_enroque(
        self, pieza: Pieza, movimiento: Movimiento, capturada: Pieza | None
    ) -> None:
        """Quita derechos de enroque cuando el rey o una torre se mueven.

        También cuando una torre es capturada en su casilla inicial: el rival
        puede haber comido la torre de a8 y ya no existe el enroque largo negro.
        """
        if isinstance(pieza, Rey):
            self.derechos_enroque -= {"K", "Q"} if pieza.color is Color.BLANCO else {"k", "q"}
        if isinstance(pieza, Torre):
            derecho = DERECHO_POR_CASILLA_TORRE.get(movimiento.origen)
            if derecho is not None:
                self.derechos_enroque.discard(derecho)
        if isinstance(capturada, Torre):
            derecho = DERECHO_POR_CASILLA_TORRE.get(movimiento.destino)
            if derecho is not None:
                self.derechos_enroque.discard(derecho)

    # ------------------------------------------------------------------
    # Reglas especiales consultadas por las piezas
    # ------------------------------------------------------------------

    def puede_capturar_al_paso(self, peon: Pieza, destino: Posicion) -> bool:
        """True si ese peón puede capturar al paso en ``destino``.

        Hace falta que la última jugada haya sido un avance de dos casillas del
        peón rival y que la víctima quede justo al lado.
        """
        if not isinstance(peon, Peon) or self.en_juego(destino):
            return False
        if self.ultima_jugada is None:
            return False

        fila_destino = 5 if peon.color is Color.BLANCO else 2
        if destino.fila != fila_destino:
            return False
        if destino.fila - peon.posicion.fila != peon.direccion:
            return False
        if abs(destino.columna - peon.posicion.columna) != 1:
            return False

        previa = self.ultima_jugada
        if previa.origen.columna != previa.destino.columna:
            return False
        if abs(previa.destino.fila - previa.origen.fila) != 2:
            return False

        casilla_victima = Posicion(destino.columna, peon.posicion.fila)
        if previa.destino != casilla_victima:
            return False

        victima = self._piezas.get(casilla_victima)
        return isinstance(victima, Peon) and victima.color is not peon.color

    def destinos_de_enroque(self, rey: Pieza) -> list[Posicion]:
        """Casillas a las que ese rey puede enrocar en esta posición.

        Se comprueban las cinco condiciones: el rey está en su casilla inicial,
        no está en jaque, conserva el derecho, la torre está en su sitio y las
        casillas del camino están vacías y sin amenaza.
        """
        if not isinstance(rey, Rey):
            return []
        color = rey.color
        if self.esta_en_jaque(color):
            return []

        fila = 0 if color is Color.BLANCO else 7
        if rey.posicion != Posicion(4, fila):
            return []

        destinos: list[Posicion] = []
        for columna_destino, columna_torre, vacias, camino in OPCIONES_ENROQUE:
            derecho = "K" if columna_destino == 6 else "Q"
            if color is Color.NEGRO:
                derecho = derecho.lower()
            if derecho not in self.derechos_enroque:
                continue

            torre = self._piezas.get(Posicion(columna_torre, fila))
            if not isinstance(torre, Torre) or torre.color is not color:
                continue

            if any(self.en_juego(Posicion(columna, fila)) for columna in vacias):
                continue

            if any(
                self.es_ataqueada(Posicion(columna, fila), color.contrario)
                for columna in camino
            ):
                continue

            destinos.append(Posicion(columna_destino, fila))

        return destinos

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------

    def clave(self) -> str:
        """Identificador de la posición, para detectar repeticiones.

        Incluye piezas, derechos de enroque y casilla de captura al paso. El
        turno lo añade ``Partida`` (dos posiciones iguales con distinto turno no
        son la misma posición a efectos de tablas).
        """
        piezas = "".join(
            sorted(f"{pieza.letra_fen}{pieza.posicion.notacion}" for pieza in self._piezas.values())
        )
        derechos = "".join(sorted(self.derechos_enroque)) or "-"
        return f"{piezas}|{derechos}|{self._casilla_al_paso() or '-'}"

    def _casilla_al_paso(self) -> str | None:
        """Casilla de captura al paso disponible, si la última jugada fue doble."""
        ultima = self.ultima_jugada
        if ultima is None:
            return None
        if ultima.origen.columna != ultima.destino.columna:
            return None
        if abs(ultima.destino.fila - ultima.origen.fila) != 2:
            return None
        intermedia = (ultima.origen.fila + ultima.destino.fila) // 2
        return Posicion(ultima.destino.columna, intermedia).notacion

    def __str__(self) -> str:
        filas = []
        for fila in range(7, -1, -1):
            celdas = [
                (pieza.letra_fen if (pieza := self._piezas.get(Posicion(columna, fila))) else ".")
                for columna in range(8)
            ]
            filas.append(f"{fila + 1} " + " ".join(celdas))
        filas.append("  a b c d e f g h")
        return "\n".join(filas)

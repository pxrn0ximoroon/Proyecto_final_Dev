/* =====================================================================
   ChessLab · tablero 3D arquitectónico
   ---------------------------------------------------------------------
   Esta capa SOLO pinta y envía jugadas. No conoce las reglas del ajedrez:
   la lista de destinos legales, el turno, el jaque, el resultado y el
   historial vienen de ``GET /partidas/<id>/estado``. Al soltar una pieza
   se busca el destino en esa lista; si no está, la pieza vuelve sola.
   ===================================================================== */
(function () {
  "use strict";

  var PALETA = {
    navy900: 0x0b122c,
    navy800: 0x15213b,
    slate900: 0x0f172a,
    slate800: 0x1e293b,
    slate700: 0x324154,
    bgLight: 0xf9fafc,
    white: 0xffffff,
    green600: 0x05976a,
    green500: 0x11ab79,
    green800: 0x0c7a5f,
    green50: 0xecfdf5,
    amber600: 0xda7606,
    amber800: 0xbf6a0d,
    amber50: 0xfefbea,
    gray100: 0xf2f5fa
  };

  var NOMBRES_PIEZA = {
    P: "Peón",
    N: "Caballo",
    B: "Alfil",
    R: "Torre",
    Q: "Dama",
    K: "Rey"
  };

  var VALORES_PIEZA = { P: 1, N: 3, B: 3, R: 5, Q: 9, K: 0 };
  var FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];

  function leerEstadoInicial() {
    var nodo = document.getElementById("estado-inicial");
    if (!nodo) {
      return null;
    }
    try {
      return JSON.parse(nodo.textContent);
    } catch (error) {
      console.error("Estado inicial ilegible", error);
      return null;
    }
  }

  function esBlanca(codigo) {
    return codigo === codigo.toUpperCase();
  }

  /* ===================================================================
     Vista
     =================================================================== */
  function Vista(raiz, estadoInicial) {
    this.raiz = raiz;
    this.estadoInicial = estadoInicial;
    this.estado = null;
    this.modo = null;

    this.urls = {
      mover: raiz.getAttribute("data-url-mover"),
      estado: raiz.getAttribute("data-url-estado"),
      analisis: raiz.getAttribute("data-url-analisis"),
      deshacer: raiz.getAttribute("data-url-deshacer"),
      analizar: raiz.getAttribute("data-url-analizar"),
      sugerencia: raiz.getAttribute("data-url-sugerencia"),
      calor: raiz.getAttribute("data-url-calor"),
      bot: raiz.getAttribute("data-url-bot"),
      mejor: raiz.getAttribute("data-url-mejor"),
      jugadasAnalisis: raiz.getAttribute("data-url-jugadas-analisis")
    };
    this.bot = {
      color: raiz.getAttribute("data-bot") || "",
      nivel: parseInt(raiz.getAttribute("data-nivel-bot"), 10) || 2
    };
    this.botPensando = false;
    this.calor = null;
    this.calorActivo = false;
    this.calorToken = 0;
    this.sugerenciaMarca = null;
    this.marcaError = null;
    this.analisisJugadas = [];

    this.seleccion = null;
    this.movimientos = new Map();
    this.fichas = new Map();
    this.ocupadas = new Set();
    this.turnoLetra = "w";
    this.terminada = false;
    this.terminadaAnterior = false;

    this.ocupado = false;
    this.arrastre = null;
    this.pendienteDestino = null;
    this.pendientePromocion = null;
    this.modalMostrado = null;
    this.avisoTimer = null;
    this.estadoTimer = null;
    this.mensajesTimer = null;
    this.analisisTimer = null;

    /* 3D */
    this.THREE = null;
    this.piezas = null;
    this.casillas = null;
    this.primerRender = true;
    this.animaciones = [];
    this.entradas = [];
    this.salidas = [];
    this.necesitaRender = true;
    this.rafId = null;
    this.pausado = false;

    /* 2D */
    this.fbTablero = null;
    this.fbNota = null;
  }

  Vista.prototype.iniciar = function () {
    this.iniciarHud();

    try {
      this.iniciar3d();
      this.modo = "3d";
    } catch (error) {
      console.warn("WebGL no disponible; se usa el tablero de respaldo.", error);
      this.modo = "2d";
    }

    var contenedor = this.raiz.querySelector("#canvas-container");
    var respaldo = this.raiz.querySelector("#tablero-fallback");
    if (contenedor) {
      contenedor.hidden = this.modo !== "3d";
    }
    if (respaldo) {
      respaldo.hidden = this.modo === "3d";
    }
    if (this.modo !== "3d" && contenedor) {
      var lienzo = contenedor.querySelector("canvas");
      if (lienzo && lienzo.parentNode) {
        lienzo.parentNode.removeChild(lienzo);
      }
      this.raiz.querySelectorAll(".panel-camara .hud-btn").forEach(function (boton) {
        boton.disabled = true;
        boton.title = "Solo disponible con WebGL";
      });
    }

    if (this.estadoInicial) {
      this.aplicarEstado(this.estadoInicial, false);
    }
    this.iniciarSondeoAnalisis();
  };

  /* ===================================================================
     HUD compartido
     =================================================================== */
  Vista.prototype.iniciarHud = function () {
    var self = this;

    ["cam-iso", "cam-white", "cam-black"].forEach(function (id) {
      var boton = document.getElementById(id);
      if (!boton) {
        return;
      }
      boton.addEventListener("click", function () {
        if (self.modo !== "3d") {
          return;
        }
        document.querySelectorAll(".panel-camara .hud-btn").forEach(function (otro) {
          otro.classList.remove("hud-btn-activo");
        });
        boton.classList.add("hud-btn-activo");
        self.moverCamara(id.replace("cam-", ""));
      });
    });

    var toggle = document.getElementById("toggle-sidebar");
    var panel = document.getElementById("sidebar-panel");
    if (toggle && panel) {
      toggle.addEventListener("click", function () {
        panel.classList.toggle("abierto");
      });
    }

    var cerrarFin = document.getElementById("gameover-close");
    if (cerrarFin) {
      cerrarFin.addEventListener("click", function () {
        self.ocultarFin();
      });
    }

    document.querySelectorAll(".promo-opcion").forEach(function (boton) {
      boton.addEventListener("click", function () {
        var letra = boton.getAttribute("data-promocion");
        var pendiente = self.pendientePromocion;
        self.pendientePromocion = null;
        self.ocultarPromocion();
        if (pendiente) {
          self.enviarJugada(pendiente.origen, pendiente.destino, letra);
        }
      });
    });

    var cancelarPromo = document.getElementById("promo-cancel");
    if (cancelarPromo) {
      cancelarPromo.addEventListener("click", function () {
        self.cancelarPromocion();
      });
    }

    document.addEventListener("keydown", function (evento) {
      if (evento.key !== "Escape") {
        return;
      }
      if (self.pendientePromocion) {
        self.cancelarPromocion();
      } else {
        self.ocultarFin();
      }
    });

    var respaldo = this.raiz.querySelector("#tablero-fallback");
    if (respaldo) {
      respaldo.addEventListener("click", function (evento) {
        var boton = evento.target.closest(".fb-casilla");
        if (boton) {
          self.alClicCasilla(boton.getAttribute("data-notacion"));
        }
      });
    }

    var deshacer = document.getElementById("btn-undo");
    if (deshacer) {
      deshacer.addEventListener("click", function () {
        self.deshacer();
      });
    }

    this.programarCierreMensajes();
  };

  Vista.prototype.programarCierreMensajes = function () {
    var lista = document.querySelector(".mensajes-flotantes");
    if (!lista) {
      return;
    }
    if (this.mensajesTimer) {
      clearTimeout(this.mensajesTimer);
    }
    this.mensajesTimer = setTimeout(function () {
      lista.classList.add("mensajes-saliendo");
      var quitar = function () {
        if (lista.parentNode) {
          lista.parentNode.removeChild(lista);
        }
      };
      lista.addEventListener("transitionend", quitar, { once: true });
      setTimeout(quitar, 600);
    }, 5200);
  };

  Vista.prototype.pintarHud = function (estado) {
    var texto = document.getElementById("status-text");
    var ficha = document.getElementById("turn-indicator");
    var insignia = document.getElementById("check-badge");
    var self = this;

    if (texto) {
      if (estado.terminada) {
        texto.textContent = this.textoFinal(estado);
      } else {
        texto.textContent =
          "Juegan las " +
          estado.turno_nombre +
          (estado.en_jaque ? " · ¡Jaque!" : "");
      }
      texto.classList.remove("estado-oculto");
      if (this.estadoTimer) {
        clearTimeout(this.estadoTimer);
      }
      this.estadoTimer = setTimeout(function () {
        texto.classList.add("estado-oculto");
        self.estadoTimer = null;
      }, 4600);
    }

    if (ficha) {
      ficha.classList.toggle("negras", estado.turno !== "blanco");
    }

    if (insignia) {
      var mostrar = Boolean(estado.en_jaque) || estado.estado === "jaque mate";
      insignia.hidden = !mostrar;
      insignia.textContent =
        estado.estado === "jaque mate" ? "Jaque mate" : "¡Jaque!";
    }

    this.pintarCapturas(estado);
    this.pintarHistorial(estado);
    this.actualizarBotonDeshacer(estado);
  };

  Vista.prototype.actualizarBotonDeshacer = function (estado) {
    var boton = document.getElementById("btn-undo");
    if (!boton) {
      return;
    }
    boton.disabled = !(estado.historial && estado.historial.length > 0);
  };

  Vista.prototype.textoFinal = function (estado) {
    var quien = estado.ganador_nombre ? " las " + estado.ganador_nombre : "";
    if (estado.estado === "jaque mate") {
      return "Jaque mate · Ganan" + quien;
    }
    if (estado.estado === "ahogado") {
      return "Tablas por ahogado";
    }
    if (estado.estado === "tablas") {
      return "Tablas";
    }
    if (estado.estado === "abandono") {
      return "Partida abandonada · Ganan" + quien;
    }
    return "Partida terminada";
  };

  Vista.prototype.pintarCapturas = function (estado) {
    var contenedor = document.getElementById("captured-by-white");
    var contenedorNegras = document.getElementById("captured-by-black");
    var marcadorBlancas = document.getElementById("white-score");
    var marcadorNegras = document.getElementById("black-score");

    var ventaja = estado.material ? estado.material.ventaja : 0;
    if (marcadorBlancas) {
      marcadorBlancas.textContent = ventaja > 0 ? "+" + ventaja : "";
    }
    if (marcadorNegras) {
      marcadorNegras.textContent = ventaja < 0 ? "+" + Math.abs(ventaja) : "";
    }

    this.pintarListaCapturas(
      contenedor,
      estado.capturadas ? estado.capturadas.blanco : [],
      "chip-blanca"
    );
    this.pintarListaCapturas(
      contenedorNegras,
      estado.capturadas ? estado.capturadas.negro : [],
      "chip-negra"
    );
  };

  Vista.prototype.pintarListaCapturas = function (contenedor, lista, clase) {
    if (!contenedor) {
      return;
    }
    contenedor.textContent = "";
    if (!lista || lista.length === 0) {
      var vacio = document.createElement("span");
      vacio.className = "vacio-mini";
      vacio.textContent = "Ninguna";
      contenedor.appendChild(vacio);
      return;
    }

    var ordenadas = lista.slice().sort(function (a, b) {
      return (VALORES_PIEZA[b.letra] || 0) - (VALORES_PIEZA[a.letra] || 0);
    });

    ordenadas.forEach(function (pieza) {
      var chip = document.createElement("span");
      chip.className = "captura-chip " + clase;
      chip.textContent = NOMBRES_PIEZA[pieza.letra] || pieza.letra;
      contenedor.appendChild(chip);
    });
  };

  Vista.prototype.pintarHistorial = function (estado) {
    var contenedor = document.getElementById("move-history");
    if (!contenedor) {
      return;
    }
    var historial = estado.historial || [];
    contenedor.textContent = "";
    if (historial.length === 0) {
      var vacio = document.createElement("div");
      vacio.className = "vacio-mini centrado";
      vacio.textContent = "Selecciona una pieza para iniciar";
      contenedor.appendChild(vacio);
      return;
    }

    for (var i = 0; i < historial.length; i += 2) {
      var fila = document.createElement("div");
      fila.className = "historial-fila";

      var numero = document.createElement("span");
      numero.className = "historial-num";
      numero.textContent = Math.floor(i / 2) + 1 + ".";

      var blanca = document.createElement("span");
      blanca.className = "historial-blanca";
      blanca.textContent = historial[i] ? historial[i].san : "";

      var negra = document.createElement("span");
      negra.className = "historial-negra";
      negra.textContent = historial[i + 1] ? historial[i + 1].san : "";

      fila.appendChild(numero);
      fila.appendChild(blanca);
      fila.appendChild(negra);
      contenedor.appendChild(fila);
    }
    contenedor.scrollTop = contenedor.scrollHeight;
  };

  /* ===================================================================
     Estado común
     =================================================================== */
  Vista.prototype.aplicarEstado = function (estado, animar) {
    var estabaTerminada = this.terminadaAnterior;
    this.estado = estado;
    this.terminada = Boolean(estado.terminada);
    this.terminadaAnterior = this.terminada;
    this.turnoLetra = estado.turno === "blanco" ? "w" : "b";

    this.fichas = new Map();
    this.ocupadas = new Set();
    (estado.filas || []).forEach(function (fila) {
      fila.forEach(function (celda) {
        if (celda.codigo) {
          this.fichas.set(celda.notacion, {
            codigo: celda.codigo,
            tipo: celda.codigo.toLowerCase(),
            color: esBlanca(celda.codigo) ? "w" : "b"
          });
          this.ocupadas.add(celda.notacion);
        }
      }, this);
    }, this);

    this.movimientos = new Map();
    (estado.movimientos || []).forEach(function (movimiento) {
      if (!this.movimientos.has(movimiento.origen)) {
        this.movimientos.set(movimiento.origen, new Map());
      }
      var destinos = this.movimientos.get(movimiento.origen);
      if (!destinos.has(movimiento.destino)) {
        destinos.set(movimiento.destino, {
          promociones: [],
          notacion: movimiento.notacion
        });
      }
      if (movimiento.promocion) {
        destinos.get(movimiento.destino).promociones.push(movimiento.promocion);
      }
    }, this);

    if (this.seleccion) {
      if (
        !this.fichas.has(this.seleccion) ||
        this.fichas.get(this.seleccion).color !== this.turnoLetra ||
        !this.movimientos.has(this.seleccion)
      ) {
        this.seleccion = null;
      }
    }

    if (this.modo === "3d" && this.piezas) {
      this.sincronizar3d(estado, animar);
    } else {
      this.pintarRespaldo(estado);
    }

    this.pintarHud(estado);
    this.alCambiarEstado();

    if (this.terminada && !estabaTerminada && animar) {
      var self = this;
      setTimeout(function () {
        self.mostrarFin();
      }, 420);
    } else if (!this.terminada && estabaTerminada) {
      var fin = document.getElementById("gameover-modal");
      if (fin) {
        fin.hidden = true;
      }
      this.modalMostrado = null;
    }
  };

  Vista.prototype.puedeSeleccionar = function (notacion) {
    var ficha = this.fichas.get(notacion);
    return Boolean(
      ficha &&
        ficha.color === this.turnoLetra &&
        this.movimientos.has(notacion) &&
        !this.terminada
    );
  };

  Vista.prototype.infoDestino = function (origen, destino) {
    var destinos = this.movimientos.get(origen);
    return destinos ? destinos.get(destino) || null : null;
  };

  Vista.prototype.seleccionar = function (notacion) {
    this.seleccion = notacion;
    if (this.modo === "3d") {
      this.pintarResaltados();
    } else {
      this.pintarRespaldo(this.estado);
    }
  };

  Vista.prototype.alClicCasilla = function (notacion) {
    if (this.ocupado || !this.modalesCerrados()) {
      return;
    }
    if (this.seleccion && this.infoDestino(this.seleccion, notacion)) {
      this.prepararJugada(this.seleccion, notacion);
      return;
    }
    if (this.puedeSeleccionar(notacion)) {
      this.seleccionar(notacion);
      return;
    }
    this.seleccion = null;
    this.pintarRespaldo(this.estado);
  };

  Vista.prototype.prepararJugada = function (origen, destino) {
    if (!origen) {
      return;
    }
    var info = this.infoDestino(origen, destino);
    if (!info) {
      return;
    }
    if (info.promociones.length > 0) {
      this.pendientePromocion = { origen: origen, destino: destino };
      this.mostrarPromocion();
      return;
    }
    this.enviarJugada(origen, destino, null);
  };

  Vista.prototype.enviarJugada = function (origen, destino, promocion) {
    var self = this;
    if (this.ocupado) {
      return;
    }
    this.ocupado = true;

    var cuerpo = new URLSearchParams();
    cuerpo.set("origen", origen);
    cuerpo.set("destino", destino);
    if (promocion) {
      cuerpo.set("promocion", promocion);
    }

    fetch(this.urls.mover, {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"
      },
      body: cuerpo.toString()
    })
      .then(function (respuesta) {
        if (respuesta.ok) {
          return null;
        }
        return respuesta
          .json()
          .catch(function () {
            return {};
          })
          .then(function (datos) {
            throw new Error(datos.error || "Jugada rechazada.");
          });
      })
      .then(function () {
        return self.refrescar();
      })
      .catch(function (error) {
        self.mostrarAviso(error.message || "No se pudo completar la jugada.", "error");
        return self.refrescar().catch(function () {});
      })
      .then(function () {
        self.ocupado = false;
      });
  };

  Vista.prototype.deshacer = function () {
    var self = this;
    if (!this.urls.deshacer || this.ocupado) {
      return;
    }
    this.ocupado = true;

    fetch(this.urls.deshacer, {
      method: "POST",
      headers: { Accept: "application/json" }
    })
      .then(function (respuesta) {
        if (respuesta.ok) {
          return null;
        }
        return respuesta
          .json()
          .catch(function () {
            return {};
          })
          .then(function (datos) {
            throw new Error(datos.error || "No se pudo deshacer la jugada.");
          });
      })
      .then(function () {
        return self.refrescar();
      })
      .catch(function (error) {
        self.mostrarAviso(
          error.message || "No se pudo deshacer la jugada.",
          "error"
        );
        return self.refrescar().catch(function () {});
      })
      .then(function () {
        self.ocupado = false;
      });
  };

  Vista.prototype.refrescar = function () {
    var self = this;
    return fetch(this.urls.estado, {
      headers: { Accept: "application/json" },
      cache: "no-store"
    })
      .then(function (respuesta) {
        if (!respuesta.ok) {
          throw new Error("No se pudo leer el estado de la partida.");
        }
        return respuesta.json();
      })
      .then(function (estado) {
        self.seleccion = null;
        self.aplicarEstado(estado, true);
      });
  };

  Vista.prototype.mostrarAviso = function (texto, tipo) {
    var aviso = document.getElementById("aviso");
    if (!aviso) {
      return;
    }
    aviso.textContent = texto;
    aviso.classList.toggle("ok", tipo === "ok");
    aviso.hidden = false;
    if (this.avisoTimer) {
      clearTimeout(this.avisoTimer);
    }
    var self = this;
    this.avisoTimer = setTimeout(function () {
      aviso.hidden = true;
      self.avisoTimer = null;
    }, 4200);
  };

  Vista.prototype.modalesCerrados = function () {
    var promo = document.getElementById("promotion-modal");
    var fin = document.getElementById("gameover-modal");
    return (!promo || promo.hidden) && (!fin || fin.hidden);
  };

  Vista.prototype.mostrarPromocion = function () {
    var modal = document.getElementById("promotion-modal");
    if (!modal) {
      return;
    }
    modal.hidden = false;
    var primero = modal.querySelector(".promo-opcion");
    if (primero) {
      primero.focus();
    }
  };

  Vista.prototype.ocultarPromocion = function () {
    var modal = document.getElementById("promotion-modal");
    if (modal) {
      modal.hidden = true;
    }
  };

  Vista.prototype.cancelarPromocion = function () {
    var teniaPendiente = Boolean(this.pendientePromocion);
    this.pendientePromocion = null;
    this.ocultarPromocion();
    if (teniaPendiente) {
      this.refrescar().catch(function () {});
    }
  };

  Vista.prototype.mostrarFin = function () {
    if (!this.estado || !this.estado.terminada) {
      return;
    }
    var clave = this.estado.estado + "|" + this.estado.resultado;
    if (this.modalMostrado === clave) {
      return;
    }
    this.modalMostrado = clave;

    var modal = document.getElementById("gameover-modal");
    var subtitulo = document.getElementById("gameover-subtitle");
    var titulo = document.getElementById("gameover-title");
    var descripcion = document.getElementById("gameover-desc");
    if (!modal || !titulo || !descripcion) {
      return;
    }

    var estado = this.estado;
    var ganador = estado.ganador_nombre;
    if (estado.estado === "jaque mate") {
      if (subtitulo) {
        subtitulo.textContent = "Victoria por jaque mate";
      }
      titulo.textContent = "¡Ganan las " + ganador + "!";
      descripcion.textContent =
        "El rey de las " +
        (estado.ganador === "blanco" ? "negras" : "blancas") +
        " no tiene jugadas legales.";
    } else if (estado.estado === "ahogado") {
      if (subtitulo) {
        subtitulo.textContent = "Empate técnico";
      }
      titulo.textContent = "Tablas por ahogado";
      descripcion.textContent =
        "El jugador en turno no está en jaque pero no dispone de jugadas legales.";
    } else if (estado.estado === "tablas") {
      if (subtitulo) {
        subtitulo.textContent = "Empate";
      }
      titulo.textContent = "Tablas";
      descripcion.textContent = "La partida terminó en tablas.";
    } else if (estado.estado === "abandono") {
      if (subtitulo) {
        subtitulo.textContent = "Victoria por abandono";
      }
      titulo.textContent = "¡Ganan las " + ganador + "!";
      descripcion.textContent = "El bando contrario abandonó la partida.";
    } else {
      if (subtitulo) {
        subtitulo.textContent = "Partida finalizada";
      }
      titulo.textContent = estado.estado;
      descripcion.textContent = "Resultado: " + estado.resultado;
    }

    modal.hidden = false;
    var cerrar = document.getElementById("gameover-close");
    if (cerrar) {
      cerrar.focus();
    }
  };

  Vista.prototype.ocultarFin = function () {
    var modal = document.getElementById("gameover-modal");
    if (modal) {
      modal.hidden = true;
    }
  };

  /* ===================================================================
     Escena 3D
     =================================================================== */
  Vista.prototype.iniciar3d = function () {
    if (!window.THREE || !window.THREE.OrbitControls) {
      throw new Error("Three.js no está disponible.");
    }
    var THREE = window.THREE;
    this.THREE = THREE;

    var contenedor = this.raiz.querySelector("#canvas-container");
    if (!contenedor) {
      throw new Error("Falta el contenedor del tablero.");
    }

    var ancho = contenedor.clientWidth || window.innerWidth;
    var alto = contenedor.clientHeight || window.innerHeight;

    this.escena = new THREE.Scene();
    this.escena.background = new THREE.Color(PALETA.navy900);
    this.escena.fog = new THREE.FogExp2(PALETA.navy900, 0.022);

    this.camara = new THREE.PerspectiveCamera(42, ancho / alto, 0.1, 100);
    this.camara.position.set(6.8, 8.2, 7.6);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      powerPreference: "high-performance"
    });
    // Se fija la densidad ANTES del tamaño y nunca por debajo de 1.5: en
    // pantallas de 1x se dibuja a mayor resolución y se reduce (supermuestreo),
    // que es lo que quita el dentado en los bordes de las casillas y las piezas.
    this.renderer.setPixelRatio(
      Math.min(Math.max(window.devicePixelRatio || 1, 1.5), 2)
    );
    this.renderer.setSize(ancho, alto);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    // La luz no se mueve: las sombras solo se recalculan cuando cambia la
    // escena, no en cada fotograma de órbita o zoom.
    this.renderer.shadowMap.autoUpdate = false;
    this.renderer.shadowMap.needsUpdate = true;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.12;
    contenedor.appendChild(this.renderer.domElement);

    this.controles = new THREE.OrbitControls(
      this.camara,
      this.renderer.domElement
    );
    this.controles.enableDamping = true;
    this.controles.dampingFactor = 0.065;
    this.controles.maxPolarAngle = Math.PI / 2 - 0.08;
    this.controles.minDistance = 5.5;
    this.controles.maxDistance = 19;
    this.controles.target.set(0, 0.3, 0);

    this.raycaster = new THREE.Raycaster();
    this.puntero = new THREE.Vector2();
    this.planoArrastre = new THREE.Plane(new THREE.Vector3(0, 1, 0), -0.45);

    this.indicadores = new THREE.Group();
    this.escena.add(this.indicadores);
    this.construirTablero();
    this.prepararMateriales();
    this.piezas = new Map();
    this.primerRender = true;

    this.conectarPuntero();
    this.conectarRedimension();

    var self = this;
    this.renderer.domElement.addEventListener("webglcontextlost", function (evento) {
      evento.preventDefault();
      self.activarRespaldo();
    });

    this.reloj = new THREE.Clock();
    this.bucle = this.bucle.bind(this);
    this.conectarVisibilidad();
    this.solicitarRender();
  };

  Vista.prototype.activarRespaldo = function () {
    if (this.modo === "2d") {
      return;
    }
    this.modo = "2d";
    var contenedor = this.raiz.querySelector("#canvas-container");
    var respaldo = this.raiz.querySelector("#tablero-fallback");
    if (contenedor) {
      contenedor.hidden = true;
    }
    if (respaldo) {
      respaldo.hidden = false;
    }
    this.pintarRespaldo(this.estado);
    this.mostrarAviso("Se perdió WebGL. Se activó el tablero compatible.", "error");
  };

  Vista.prototype.mundo = function (notacion) {
    var columna = notacion.charCodeAt(0) - 97;
    var fila = 8 - Number(notacion.charAt(1));
    var THREE = this.THREE;
    return new THREE.Vector3(columna - 3.5, 0, fila - 3.5);
  };

  Vista.prototype.construirTablero = function () {
    var THREE = this.THREE;
    var grupo = new THREE.Group();

    var base = new THREE.Mesh(
      new THREE.BoxGeometry(9.2, 0.44, 9.2),
      new THREE.MeshStandardMaterial({
        color: PALETA.slate900,
        roughness: 0.45,
        metalness: 0.25
      })
    );
    base.position.y = -0.26;
    base.receiveShadow = true;
    grupo.add(base);

    var marco = new THREE.Mesh(
      new THREE.BoxGeometry(9.34, 0.14, 9.34),
      new THREE.MeshStandardMaterial({
        color: PALETA.slate700,
        roughness: 0.35,
        metalness: 0.4
      })
    );
    marco.position.y = -0.11;
    marco.receiveShadow = true;
    grupo.add(marco);

    var geometria = new THREE.BoxGeometry(1, 0.08, 1);
    this.casillas = new Map();

    for (var fila = 0; fila < 8; fila += 1) {
      for (var columna = 0; columna < 8; columna += 1) {
        var notacion = FILES[columna] + (8 - fila);
        var clara = (fila + columna) % 2 === 0;
        var material = new THREE.MeshStandardMaterial({
          color: clara ? PALETA.bgLight : PALETA.navy800,
          roughness: clara ? 0.38 : 0.42,
          metalness: clara ? 0.05 : 0.18
        });
        var casilla = new THREE.Mesh(geometria, material);
        casilla.position.copy(this.mundo(notacion));
        casilla.position.y = -0.04;
        casilla.receiveShadow = true;
        casilla.userData = {
          esCasilla: true,
          notacion: notacion,
          colorBase: clara ? PALETA.bgLight : PALETA.navy800
        };
        grupo.add(casilla);
        this.casillas.set(notacion, casilla);
      }
    }

    this.agregarCoordenadas(grupo);
    this.escena.add(grupo);

    this.escena.add(new THREE.HemisphereLight(PALETA.bgLight, PALETA.navy800, 0.65));

    var luz = new THREE.DirectionalLight(PALETA.white, 1.05);
    luz.position.set(6.5, 13, 5.5);
    luz.castShadow = true;
    luz.shadow.mapSize.width = 2048;
    luz.shadow.mapSize.height = 2048;
    luz.shadow.normalBias = 0.02;
    luz.shadow.camera.near = 2;
    luz.shadow.camera.far = 28;
    luz.shadow.camera.left = -6.2;
    luz.shadow.camera.right = 6.2;
    luz.shadow.camera.top = 6.2;
    luz.shadow.camera.bottom = -6.2;
    luz.shadow.bias = -0.0005;
    this.escena.add(luz);

    var fria = new THREE.DirectionalLight(PALETA.green500, 0.28);
    fria.position.set(-7, 6, -6);
    this.escena.add(fria);

    var calida = new THREE.DirectionalLight(PALETA.amber600, 0.22);
    calida.position.set(7, 5, -7);
    this.escena.add(calida);
  };

  Vista.prototype.agregarCoordenadas = function (grupo) {
    var THREE = this.THREE;
    var distancia = 4.32;

    for (var i = 0; i < 8; i += 1) {
      var desplazamiento = i - 3.5;

      var inferior = this.planoTexto(FILES[i].toUpperCase());
      inferior.position.set(desplazamiento, -0.035, distancia);
      grupo.add(inferior);

      var superior = this.planoTexto(FILES[i].toUpperCase());
      superior.position.set(desplazamiento, -0.035, -distancia);
      superior.rotation.y = Math.PI;
      grupo.add(superior);

      var etiqueta = String(8 - i);

      var izquierda = this.planoTexto(etiqueta);
      izquierda.position.set(-distancia, -0.035, desplazamiento);
      grupo.add(izquierda);

      var derecha = this.planoTexto(etiqueta);
      derecha.position.set(distancia, -0.035, desplazamiento);
      derecha.rotation.y = Math.PI;
      grupo.add(derecha);
    }

    void THREE;
  };

  Vista.prototype.planoTexto = function (texto) {
    var THREE = this.THREE;
    var lienzo = document.createElement("canvas");
    lienzo.width = 128;
    lienzo.height = 128;
    var ctx = lienzo.getContext("2d");
    ctx.clearRect(0, 0, 128, 128);
    ctx.font = "600 64px system-ui, sans-serif";
    ctx.fillStyle = "#F2F5FA";
    ctx.globalAlpha = 0.55;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(texto, 64, 68);

    var textura = new THREE.CanvasTexture(lienzo);
    textura.anisotropy = 4;
    var material = new THREE.MeshBasicMaterial({
      map: textura,
      transparent: true,
      depthWrite: false
    });
    var geometria = new THREE.PlaneGeometry(0.42, 0.42);
    geometria.rotateX(-Math.PI / 2);
    return new THREE.Mesh(geometria, material);
  };

  /* -------------------------------------------------------------------
     Piezas arquitectónicas
     ------------------------------------------------------------------- */
  Vista.prototype.prepararMateriales = function () {
    var THREE = this.THREE;

    this.materiales = {
      w: {
        main: new THREE.MeshStandardMaterial({
          color: PALETA.white,
          roughness: 0.28,
          metalness: 0.08
        }),
        sub: new THREE.MeshStandardMaterial({
          color: PALETA.gray100,
          roughness: 0.35,
          metalness: 0.1
        }),
        accent: new THREE.MeshStandardMaterial({
          color: PALETA.amber600,
          roughness: 0.3,
          metalness: 0.35
        })
      },
      b: {
        main: new THREE.MeshStandardMaterial({
          color: PALETA.slate900,
          roughness: 0.32,
          metalness: 0.25
        }),
        sub: new THREE.MeshStandardMaterial({
          color: PALETA.slate700,
          roughness: 0.35,
          metalness: 0.3
        }),
        accent: new THREE.MeshStandardMaterial({
          color: PALETA.green600,
          roughness: 0.28,
          metalness: 0.4
        })
      }
    };

    this.contorno = {
      w: new THREE.MeshBasicMaterial({
        color: PALETA.slate900,
        side: THREE.BackSide
      }),
      b: new THREE.MeshBasicMaterial({
        color: PALETA.slate700,
        side: THREE.BackSide
      })
    };

    this.sombraGeometria = new THREE.CircleGeometry(0.46, 32);
    this.sombraGeometria.rotateX(-Math.PI / 2);
    this.sombraMaterial = new THREE.MeshBasicMaterial({
      color: PALETA.navy900,
      transparent: true,
      opacity: 0.22,
      depthWrite: false
    });

    this.geoSeleccion = new THREE.RingGeometry(0.38, 0.46, 48);
    this.geoSeleccion.rotateX(-Math.PI / 2);
    this.geoCaptura = new THREE.RingGeometry(0.33, 0.44, 48);
    this.geoCaptura.rotateX(-Math.PI / 2);
    this.geoPunto = new THREE.CylinderGeometry(0.13, 0.13, 0.035, 32);

    this.matSeleccion = new THREE.MeshBasicMaterial({
      color: PALETA.amber50,
      side: THREE.DoubleSide
    });
    this.matCaptura = new THREE.MeshBasicMaterial({
      color: PALETA.amber600,
      side: THREE.DoubleSide
    });
    this.matPunto = new THREE.MeshStandardMaterial({
      color: PALETA.green500,
      emissive: PALETA.green600,
      emissiveIntensity: 0.6,
      roughness: 0.2
    });
  };

  Vista.prototype.barra = function (ancho, alto, fondo, bisel, material) {
    var THREE = this.THREE;
    var hw = ancho / 2 - bisel;
    var hd = fondo / 2 - bisel;
    var forma = new THREE.Shape();
    forma.moveTo(-hw, -hd);
    forma.lineTo(hw, -hd);
    forma.lineTo(hw, hd);
    forma.lineTo(-hw, hd);
    forma.closePath();

    var geometria = new THREE.ExtrudeGeometry(forma, {
      depth: Math.max(0.02, alto - bisel * 2),
      bevelEnabled: true,
      bevelThickness: bisel,
      bevelSize: bisel,
      bevelSegments: 2
    });
    geometria.rotateX(-Math.PI / 2);
    geometria.translate(0, bisel, 0);
    geometria.computeVertexNormals();
    return new THREE.Mesh(geometria, material);
  };

  Vista.prototype.crearPieza = function (codigo) {
    var THREE = this.THREE;
    var color = esBlanca(codigo) ? "w" : "b";
    var tipo = codigo.toLowerCase();
    var mats = this.materiales[color];
    var grupo = new THREE.Group();

    var plintoAltura = 0.14;
    var plinto = this.barra(0.66, plintoAltura, 0.66, 0.02, mats.sub);
    plinto.castShadow = true;
    plinto.receiveShadow = true;
    grupo.add(plinto);

    var fileteAltura = 0.045;
    var filete = this.barra(0.58, fileteAltura, 0.58, 0.01, mats.accent);
    filete.position.y = plintoAltura;
    filete.castShadow = true;
    filete.receiveShadow = true;
    grupo.add(filete);

    var base = plintoAltura + fileteAltura;

    if (tipo === "p") {
      var cuerpoP = this.barra(0.46, 0.62, 0.46, 0.025, mats.main);
      cuerpoP.position.y = base;
      cuerpoP.castShadow = true;
      cuerpoP.receiveShadow = true;
      grupo.add(cuerpoP);

      var remateP = this.barra(0.36, 0.09, 0.36, 0.018, mats.sub);
      remateP.position.y = base + 0.62;
      remateP.castShadow = true;
      grupo.add(remateP);
    } else if (tipo === "r") {
      var cuerpoT = this.barra(0.52, 1.02, 0.52, 0.025, mats.main);
      cuerpoT.position.y = base;
      cuerpoT.castShadow = true;
      cuerpoT.receiveShadow = true;
      grupo.add(cuerpoT);

      var cornisa = this.barra(0.56, 0.08, 0.56, 0.015, mats.accent);
      cornisa.position.y = base + 1.02;
      cornisa.castShadow = true;
      grupo.add(cornisa);

      var almenas = [
        [-0.17, -0.17],
        [0.17, -0.17],
        [-0.17, 0.17],
        [0.17, 0.17]
      ];
      for (var i = 0; i < almenas.length; i += 1) {
        var almena = this.barra(0.18, 0.16, 0.18, 0.015, mats.main);
        almena.position.set(almenas[i][0], base + 1.1, almenas[i][1]);
        almena.castShadow = true;
        grupo.add(almena);
      }
    } else if (tipo === "n") {
      var total = 1.24;
      var anchoN = 0.5;
      var fondoN = 0.46;
      var mitadN = anchoN / 2;

      var perfil = new THREE.Shape();
      perfil.moveTo(-mitadN, 0);
      perfil.lineTo(mitadN, 0);
      perfil.lineTo(mitadN, total * 0.54);
      perfil.lineTo(mitadN * 0.08, total * 0.68);
      perfil.lineTo(mitadN, total * 0.84);
      perfil.lineTo(mitadN * 0.45, total);
      perfil.lineTo(-mitadN, total * 0.9);
      perfil.closePath();

      var biselN = 0.022;
      var geometriaN = new THREE.ExtrudeGeometry(perfil, {
        depth: fondoN - biselN * 2,
        bevelEnabled: true,
        bevelThickness: biselN,
        bevelSize: biselN,
        bevelSegments: 2
      });
      geometriaN.translate(0, 0, -(fondoN - biselN * 2) / 2);
      geometriaN.computeVertexNormals();

      var caballo = new THREE.Mesh(geometriaN, mats.main);
      caballo.position.y = base;
      caballo.rotation.y = color === "w" ? Math.PI / 2 : -Math.PI / 2;
      caballo.castShadow = true;
      caballo.receiveShadow = true;
      grupo.add(caballo);

      var muesca = this.barra(0.12, 0.12, fondoN * 0.88, 0.01, mats.accent);
      muesca.position.set(
        0,
        base + total * 0.68,
        color === "w" ? -mitadN * 0.42 : mitadN * 0.42
      );
      muesca.rotation.x = Math.PI / 4;
      muesca.castShadow = true;
      grupo.add(muesca);
    } else if (tipo === "b") {
      var cuerpoA = this.barra(0.5, 1.04, 0.5, 0.025, mats.main);
      cuerpoA.position.y = base;
      cuerpoA.castShadow = true;
      cuerpoA.receiveShadow = true;
      grupo.add(cuerpoA);

      var banda = this.barra(0.53, 0.05, 0.53, 0.01, mats.accent);
      banda.position.y = base + 1.04;
      banda.castShadow = true;
      grupo.add(banda);

      var triangulo = new THREE.Shape();
      triangulo.moveTo(-0.25, 0);
      triangulo.lineTo(0.25, 0);
      triangulo.lineTo(0, 0.44);
      triangulo.closePath();

      var biselA = 0.018;
      var geometriaA = new THREE.ExtrudeGeometry(triangulo, {
        depth: 0.5 - biselA * 2,
        bevelEnabled: true,
        bevelThickness: biselA,
        bevelSize: biselA,
        bevelSegments: 2
      });
      geometriaA.translate(0, 0, -(0.5 - biselA * 2) / 2);
      geometriaA.computeVertexNormals();

      var cabezaA = new THREE.Mesh(geometriaA, mats.main);
      cabezaA.position.y = base + 1.09;
      cabezaA.castShadow = true;
      cabezaA.receiveShadow = true;
      grupo.add(cabezaA);
    } else if (tipo === "q") {
      var cuerpoD = this.barra(0.54, 1.28, 0.54, 0.025, mats.main);
      cuerpoD.position.y = base;
      cuerpoD.castShadow = true;
      cuerpoD.receiveShadow = true;
      grupo.add(cuerpoD);

      var corona = this.barra(0.58, 0.07, 0.58, 0.012, mats.accent);
      corona.position.y = base + 1.28;
      corona.castShadow = true;
      grupo.add(corona);

      var picos = [
        [-0.15, -0.15],
        [0.15, -0.15],
        [-0.15, 0.15],
        [0.15, 0.15]
      ];
      var geometriaPico = new THREE.ConeGeometry(0.145, 0.34, 4);
      geometriaPico.rotateY(Math.PI / 4);
      for (var j = 0; j < picos.length; j += 1) {
        var pico = new THREE.Mesh(geometriaPico, mats.main);
        pico.position.set(picos[j][0], base + 1.52, picos[j][1]);
        pico.castShadow = true;
        grupo.add(pico);
      }

      var geometriaCentro = new THREE.ConeGeometry(0.09, 0.24, 4);
      geometriaCentro.rotateY(Math.PI / 4);
      var centro = new THREE.Mesh(geometriaCentro, mats.accent);
      centro.position.set(0, base + 1.47, 0);
      centro.castShadow = true;
      grupo.add(centro);
    } else if (tipo === "k") {
      var cuerpoR = this.barra(0.56, 1.44, 0.56, 0.028, mats.main);
      cuerpoR.position.y = base;
      cuerpoR.castShadow = true;
      cuerpoR.receiveShadow = true;
      grupo.add(cuerpoR);

      var capitel = this.barra(0.6, 0.07, 0.6, 0.012, mats.accent);
      capitel.position.y = base + 1.44;
      capitel.castShadow = true;
      grupo.add(capitel);

      var vertical = this.barra(0.13, 0.42, 0.13, 0.012, mats.main);
      vertical.position.y = base + 1.51;
      vertical.castShadow = true;
      grupo.add(vertical);

      var horizontal = this.barra(0.36, 0.12, 0.13, 0.012, mats.accent);
      horizontal.position.y = base + 1.7;
      horizontal.castShadow = true;
      grupo.add(horizontal);
    }

    var contorno = grupo.clone(true);
    var self = this;
    contorno.traverse(function (objeto) {
      if (objeto.isMesh) {
        objeto.material = self.contorno[color];
        objeto.castShadow = false;
        objeto.receiveShadow = false;
      }
    });
    contorno.scale.setScalar(1.025);
    grupo.add(contorno);

    var sombra = new THREE.Mesh(this.sombraGeometria, this.sombraMaterial);
    sombra.position.y = 0.008;
    grupo.add(sombra);

    grupo.userData = {
      esPieza: true,
      codigo: codigo,
      notacion: null
    };
    return grupo;
  };

  /* -------------------------------------------------------------------
     Sincronización visual con el estado del servidor
     ------------------------------------------------------------------- */
  Vista.prototype.sincronizar3d = function (estado, animar) {
    this.renderer.shadowMap.needsUpdate = true;
    var nuevas = new Map();
    (estado.filas || []).forEach(function (fila) {
      fila.forEach(function (celda) {
        if (!celda.codigo) {
          return;
        }
        nuevas.set(celda.notacion, {
          notacion: celda.notacion,
          codigo: celda.codigo,
          tipo: celda.codigo.toLowerCase(),
          color: esBlanca(celda.codigo) ? "w" : "b"
        });
      });
    });

    if (this.primerRender) {
      var self = this;
      nuevas.forEach(function (nueva) {
        var grupo = self.crearPieza(nueva.codigo);
        grupo.position.copy(self.mundo(nueva.notacion));
        grupo.userData.notacion = nueva.notacion;
        self.escena.add(grupo);
        self.piezas.set(nueva.notacion, {
          grupo: grupo,
          notacion: nueva.notacion,
          codigo: nueva.codigo,
          tipo: nueva.tipo,
          color: nueva.color
        });
      });
      this.primerRender = false;
      this.pintarResaltados();
      return;
    }

    var porClave = new Map();
    this.piezas.forEach(function (vieja) {
      var clave = vieja.color + ":" + vieja.tipo;
      if (!porClave.has(clave)) {
        porClave.set(clave, { viejas: [], nuevas: [] });
      }
      porClave.get(clave).viejas.push(vieja);
    });
    nuevas.forEach(function (nueva) {
      var clave = nueva.color + ":" + nueva.tipo;
      if (!porClave.has(clave)) {
        porClave.set(clave, { viejas: [], nuevas: [] });
      }
      porClave.get(clave).nuevas.push(nueva);
    });

    var resultado = new Map();
    porClave.forEach(function (grupo) {
      var pares = [];
      grupo.nuevas.forEach(function (nueva) {
        grupo.viejas.forEach(function (vieja) {
          var a = this.mundo(vieja.notacion);
          var b = this.mundo(nueva.notacion);
          pares.push({
            nueva: nueva,
            vieja: vieja,
            distancia: Math.abs(a.x - b.x) + Math.abs(a.z - b.z)
          });
        }, this);
      }, this);
      pares.sort(function (a, b) {
        return a.distancia - b.distancia;
      });

      var nuevasUsadas = new Set();
      var viejasUsadas = new Set();
      pares.forEach(function (par) {
        if (nuevasUsadas.has(par.nueva.notacion) || viejasUsadas.has(par.vieja)) {
          return;
        }
        nuevasUsadas.add(par.nueva.notacion);
        viejasUsadas.add(par.vieja);
        this.asignarPieza(par.vieja, par.nueva, animar, resultado);
      }, this);

      grupo.nuevas.forEach(function (nueva) {
        if (nuevasUsadas.has(nueva.notacion)) {
          return;
        }
        var creada = this.crearPieza(nueva.codigo);
        creada.position.copy(this.mundo(nueva.notacion));
        creada.userData.notacion = nueva.notacion;
        this.escena.add(creada);
        var registro = {
          grupo: creada,
          notacion: nueva.notacion,
          codigo: nueva.codigo,
          tipo: nueva.tipo,
          color: nueva.color
        };
        resultado.set(nueva.notacion, registro);
        if (animar) {
          creada.scale.setScalar(0.001);
          this.entradas.push({ grupo: creada, t: 0 });
        }
      }, this);

      grupo.viejas.forEach(function (vieja) {
        if (viejasUsadas.has(vieja)) {
          return;
        }
        if (animar) {
          this.salidas.push({ grupo: vieja.grupo, t: 0 });
        } else {
          this.escena.remove(vieja.grupo);
        }
      }, this);
    }, this);

    this.piezas = resultado;
    this.pintarResaltados();
  };

  Vista.prototype.asignarPieza = function (vieja, nueva, animar, resultado) {
    var grupo = vieja.grupo;
    vieja.notacion = nueva.notacion;
    vieja.codigo = nueva.codigo;
    vieja.tipo = nueva.tipo;
    vieja.color = nueva.color;
    grupo.userData.notacion = nueva.notacion;
    grupo.userData.codigo = nueva.codigo;

    var destino = this.mundo(nueva.notacion);
    if (animar) {
      var arco = nueva.tipo === "n" ? 0.9 : 0.3;
      this.animarHacia(grupo, destino, arco, 0.36);
    } else {
      grupo.position.copy(destino);
    }
    resultado.set(nueva.notacion, vieja);
  };

  Vista.prototype.animarHacia = function (grupo, destino, arco, duracion) {
    this.animaciones = this.animaciones.filter(function (animacion) {
      return animacion.grupo !== grupo;
    });
    this.animaciones.push({
      grupo: grupo,
      desde: grupo.position.clone(),
      hasta: destino.clone(),
      arco: arco || 0,
      duracion: duracion || 0.3,
      t: 0
    });
    this.solicitarRender();
  };

  /* -------------------------------------------------------------------
     Resaltados e indicadores
     ------------------------------------------------------------------- */
  Vista.prototype.pintarResaltados = function () {
    if (!this.estado || !this.casillas) {
      return;
    }
    this.solicitarRender();
    var THREE = this.THREE;

    this.casillas.forEach(function (casilla) {
      casilla.material.color.setHex(casilla.userData.colorBase);
      casilla.material.emissive.setHex(0x000000);
      casilla.material.emissiveIntensity = 0;
    });

    this.indicadores.clear();

    var ultima = this.estado.ultima;
    if (ultima) {
      var origen = this.casillas.get(ultima.origen);
      var destino = this.casillas.get(ultima.destino);
      if (origen) {
        origen.material.emissive.setHex(PALETA.slate700);
        origen.material.emissiveIntensity = 0.45;
      }
      if (destino) {
        destino.material.emissive.setHex(PALETA.green800);
        destino.material.emissiveIntensity = 0.45;
      }
    }

    if (this.estado.en_jaque || this.estado.estado === "jaque mate") {
      var rey = this.turnoLetra === "w" ? "K" : "k";
      var reyNotacion = null;
      this.fichas.forEach(function (ficha, notacion) {
        if (ficha.codigo === rey) {
          reyNotacion = notacion;
        }
      });
      if (reyNotacion) {
        var casillaRey = this.casillas.get(reyNotacion);
        casillaRey.material.color.setHex(PALETA.amber800);
        casillaRey.material.emissive.setHex(PALETA.amber600);
        casillaRey.material.emissiveIntensity = 0.75;
      }
    }

    if (!this.seleccion) {
      return;
    }

    var casillaSeleccion = this.casillas.get(this.seleccion);
    if (!casillaSeleccion) {
      return;
    }
    casillaSeleccion.material.color.setHex(PALETA.amber600);
    casillaSeleccion.material.emissive.setHex(PALETA.amber50);
    casillaSeleccion.material.emissiveIntensity = 0.35;

    var anillo = new THREE.Mesh(this.geoSeleccion, this.matSeleccion);
    anillo.position.copy(this.mundo(this.seleccion));
    anillo.position.y = 0.012;
    this.indicadores.add(anillo);

    var destinos = this.movimientos.get(this.seleccion);
    if (!destinos) {
      return;
    }

    destinos.forEach(function (info, notacion) {
      var posicion = this.mundo(notacion);
      var casilla = this.casillas.get(notacion);

      if (this.ocupadas.has(notacion)) {
        casilla.material.emissive.setHex(PALETA.amber600);
        casilla.material.emissiveIntensity = 0.65;
        var aro = new THREE.Mesh(this.geoCaptura, this.matCaptura);
        aro.position.set(posicion.x, 0.015, posicion.z);
        this.indicadores.add(aro);
      } else {
        casilla.material.emissive.setHex(PALETA.green600);
        casilla.material.emissiveIntensity = 0.4;
        var punto = new THREE.Mesh(this.geoPunto, this.matPunto);
        punto.position.set(posicion.x, 0.02, posicion.z);
        this.indicadores.add(punto);
      }
    }, this);
  };

  /* -------------------------------------------------------------------
     Puntero: clic, arrastre y raycasting
     ------------------------------------------------------------------- */
  Vista.prototype.conectarPuntero = function () {
    var self = this;
    var dom = this.renderer.domElement;

    dom.addEventListener(
      "pointerdown",
      function (evento) {
        self.alPulsar(evento, dom);
      },
      true
    );
    window.addEventListener("pointermove", function (evento) {
      self.alMover(evento);
    }, { passive: false });
    window.addEventListener("pointerup", function (evento) {
      self.alSoltar(evento, dom);
    });
    window.addEventListener("pointercancel", function (evento) {
      self.alSoltar(evento, dom);
    });
    dom.addEventListener("contextmenu", function (evento) {
      evento.preventDefault();
    });
    dom.addEventListener(
      "wheel",
      function () {
        self.solicitarRender();
      },
      { passive: true }
    );
    dom.addEventListener(
      "pointerdown",
      function () {
        self.solicitarRender();
      },
      { passive: true }
    );
  };

  Vista.prototype.alPulsar = function (evento, dom) {
    if (evento.button !== 0 && evento.pointerType === "mouse") {
      return;
    }
    if (this.ocupado || !this.modalesCerrados()) {
      return;
    }

    var casilla = this.casillaEnPuntero(evento);
    if (!casilla) {
      this.seleccion = null;
      this.pintarResaltados();
      return;
    }

    if (this.seleccion && this.infoDestino(this.seleccion, casilla)) {
      evento.preventDefault();
      evento.stopPropagation();
      this.controles.enabled = false;
      this.pendienteDestino = casilla;
      return;
    }

    if (this.puedeSeleccionar(casilla)) {
      evento.preventDefault();
      evento.stopPropagation();
      this.controles.enabled = false;
      this.seleccionar(casilla);

      var registro = this.piezas.get(casilla);
      var punto = this.puntoEnPlano(evento);
      this.arrastre = {
        notacion: casilla,
        grupo: registro ? registro.grupo : null,
        desfase: new this.THREE.Vector3(),
        inicio: { x: evento.clientX, y: evento.clientY },
        movido: false
      };
      if (registro && punto) {
        this.arrastre.desfase.set(
          registro.grupo.position.x - punto.x,
          0,
          registro.grupo.position.z - punto.z
        );
      }
      try {
        dom.setPointerCapture(evento.pointerId);
      } catch (error) {
        void error;
      }
      return;
    }

    this.seleccion = null;
    this.pintarResaltados();
  };

  Vista.prototype.alMover = function (evento) {
    if (!this.arrastre) {
      return;
    }
    var dx = evento.clientX - this.arrastre.inicio.x;
    var dy = evento.clientY - this.arrastre.inicio.y;
    if (!this.arrastre.movido && Math.hypot(dx, dy) > 6) {
      this.arrastre.movido = true;
    }
    if (!this.arrastre.movido || !this.arrastre.grupo) {
      return;
    }
    evento.preventDefault();
    var punto = this.puntoEnPlano(evento);
    if (!punto) {
      return;
    }
    this.arrastre.grupo.position.x = punto.x + this.arrastre.desfase.x;
    this.arrastre.grupo.position.z = punto.z + this.arrastre.desfase.z;
    this.arrastre.grupo.position.y = 0.22;
    this.renderer.shadowMap.needsUpdate = true;
    this.solicitarRender();
  };

  Vista.prototype.alSoltar = function (evento, dom) {
    if (this.arrastre) {
      var notacion = this.arrastre.notacion;
      var movido = this.arrastre.movido;
      var grupo = this.arrastre.grupo;
      this.arrastre = null;
      this.controles.enabled = true;
      try {
        dom.releasePointerCapture(evento.pointerId);
      } catch (error) {
        void error;
      }

      if (movido) {
        var destino = this.casillaEnPuntero(evento);
        if (destino && this.infoDestino(notacion, destino)) {
          this.prepararJugada(notacion, destino);
        } else if (grupo) {
          this.animarHacia(grupo, this.mundo(notacion), 0, 0.2);
        }
      }
      return;
    }

    if (this.pendienteDestino) {
      var elegido = this.pendienteDestino;
      this.pendienteDestino = null;
      this.controles.enabled = true;
      this.prepararJugada(this.seleccion, elegido);
    }
  };

  Vista.prototype.puntoEnPlano = function (evento) {
    var rect = this.renderer.domElement.getBoundingClientRect();
    this.puntero.x = ((evento.clientX - rect.left) / rect.width) * 2 - 1;
    this.puntero.y = -((evento.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.puntero, this.camara);
    var punto = new this.THREE.Vector3();
    return this.raycaster.ray.intersectPlane(this.planoArrastre, punto)
      ? punto
      : null;
  };

  Vista.prototype.casillaEnPuntero = function (evento) {
    var rect = this.renderer.domElement.getBoundingClientRect();
    this.puntero.x = ((evento.clientX - rect.left) / rect.width) * 2 - 1;
    this.puntero.y = -((evento.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.puntero, this.camara);

    var objetos = [];
    this.casillas.forEach(function (casilla) {
      objetos.push(casilla);
    });
    this.piezas.forEach(function (pieza) {
      objetos.push(pieza.grupo);
    });

    var impactos = this.raycaster.intersectObjects(objetos, true);
    for (var i = 0; i < impactos.length; i += 1) {
      var objeto = impactos[i].object;
      while (objeto && !objeto.userData.esCasilla && !objeto.userData.esPieza) {
        objeto = objeto.parent;
      }
      if (objeto) {
        return objeto.userData.notacion;
      }
    }
    return null;
  };

  /* -------------------------------------------------------------------
     Animación y ciclo de dibujo
     ------------------------------------------------------------------- */
  Vista.prototype.conectarRedimension = function () {
    var self = this;
    window.addEventListener("resize", function () {
      if (self.modo !== "3d" || !self.renderer || !self.camara) {
        return;
      }
      var contenedor = self.raiz.querySelector("#canvas-container");
      if (!contenedor) {
        return;
      }
      var ancho = contenedor.clientWidth || window.innerWidth;
      var alto = contenedor.clientHeight || window.innerHeight;
      self.camara.aspect = ancho / alto;
      self.camara.updateProjectionMatrix();
      self.renderer.setPixelRatio(
        Math.min(Math.max(window.devicePixelRatio || 1, 1.5), 2)
      );
      self.renderer.setSize(ancho, alto);
      self.solicitarRender();
    });
  };

  Vista.prototype.conectarVisibilidad = function () {
    var self = this;
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) {
        self.pausado = true;
        if (self.rafId !== null) {
          cancelAnimationFrame(self.rafId);
          self.rafId = null;
        }
        return;
      }
      self.pausado = false;
      if (self.reloj) {
        self.reloj.getDelta();
      }
      self.solicitarRender();
    });
  };

  Vista.prototype.programarBucle = function () {
    if (this.rafId !== null || this.pausado || !this.renderer) {
      return;
    }
    this.rafId = requestAnimationFrame(this.bucle);
  };

  Vista.prototype.solicitarRender = function () {
    this.necesitaRender = true;
    this.programarBucle();
  };

  Vista.prototype.moverCamara = function (preset) {
    if (!this.camara || !this.controles) {
      return;
    }
    var THREE = this.THREE;
    var destino;
    if (preset === "white") {
      destino = new THREE.Vector3(0, 8.6, 8.8);
    } else if (preset === "black") {
      destino = new THREE.Vector3(0, 8.6, -8.8);
    } else {
      destino = new THREE.Vector3(6.8, 8.2, 7.6);
    }
    this.transicionCamara = {
      desde: this.camara.position.clone(),
      hasta: destino,
      desdeObjetivo: this.controles.target.clone(),
      hastaObjetivo: new THREE.Vector3(0, 0.3, 0),
      t: 0,
      duracion: 0.65
    };
    this.solicitarRender();
  };

  Vista.prototype.bucle = function () {
    this.rafId = null;
    if (this.modo !== "3d" || this.pausado) {
      return;
    }
    var dt = Math.min(this.reloj.getDelta(), 0.05);
    var renderizar = this.necesitaRender;
    this.necesitaRender = false;
    var escenaCambiada = false;
    var animados = new Set();
    var self = this;

    for (var i = this.animaciones.length - 1; i >= 0; i -= 1) {
      var animacion = this.animaciones[i];
      animacion.t += dt / animacion.duracion;
      var t = Math.min(animacion.t, 1);
      var ease = 1 - Math.pow(1 - t, 3);
      animacion.grupo.position.lerpVectors(animacion.desde, animacion.hasta, ease);
      animacion.grupo.position.y += Math.sin(t * Math.PI) * animacion.arco;
      renderizar = true;
      escenaCambiada = true;
      if (t >= 1) {
        animacion.grupo.position.copy(animacion.hasta);
        this.animaciones.splice(i, 1);
      } else {
        animados.add(animacion.grupo);
      }
    }

    for (var j = this.entradas.length - 1; j >= 0; j -= 1) {
      var entrada = this.entradas[j];
      entrada.t += dt / 0.25;
      var escala = Math.min(entrada.t, 1);
      entrada.grupo.scale.setScalar(Math.max(0.001, escala));
      renderizar = true;
      escenaCambiada = true;
      if (escala >= 1) {
        entrada.grupo.scale.setScalar(1);
        this.entradas.splice(j, 1);
      }
    }

    for (var k = this.salidas.length - 1; k >= 0; k -= 1) {
      var salida = this.salidas[k];
      salida.t += dt / 0.25;
      var resta = Math.min(salida.t, 1);
      salida.grupo.scale.setScalar(Math.max(0.001, 1 - resta));
      salida.grupo.position.y -= dt * 1.4;
      renderizar = true;
      escenaCambiada = true;
      if (resta >= 1) {
        this.escena.remove(salida.grupo);
        this.salidas.splice(k, 1);
      }
    }

    var ahora = performance.now();
    var piezaSel =
      this.seleccion && this.piezas ? this.piezas.get(this.seleccion) : null;
    var grupoSel = piezaSel ? piezaSel.grupo : null;
    var flotando = false;
    var grupoArrastrado = this.arrastre ? this.arrastre.grupo : null;

    if (this.piezas) {
      this.piezas.forEach(function (pieza) {
        var grupo = pieza.grupo;
        if (grupo === grupoSel || grupo === grupoArrastrado) {
          return;
        }
        if (animados.has(grupo)) {
          return;
        }
        if (Math.abs(grupo.position.y) <= 0.001) {
          grupo.position.y = 0;
          return;
        }
        grupo.position.y *= 0.82;
        if (Math.abs(grupo.position.y) <= 0.001) {
          grupo.position.y = 0;
        } else {
          flotando = true;
        }
        renderizar = true;
        escenaCambiada = true;
      });
    }

    if (grupoSel && grupoSel !== grupoArrastrado && !animados.has(grupoSel)) {
      grupoSel.position.y = 0.08 + Math.sin(ahora * 0.005) * 0.03;
      flotando = true;
      renderizar = true;
      escenaCambiada = true;
    }

    if (this.transicionCamara) {
      var camara = this.transicionCamara;
      camara.t += dt / camara.duracion;
      var avance = Math.min(camara.t, 1);
      var suave = 1 - Math.pow(1 - avance, 3);
      this.camara.position.lerpVectors(camara.desde, camara.hasta, suave);
      this.controles.target.lerpVectors(
        camara.desdeObjetivo,
        camara.hastaObjetivo,
        suave
      );
      renderizar = true;
      if (avance >= 1) {
        this.transicionCamara = null;
      }
    }

    var camaraMovida = this.controles.update();
    if (camaraMovida) {
      renderizar = true;
    }

    if (escenaCambiada) {
      this.renderer.shadowMap.needsUpdate = true;
    }
    if (renderizar) {
      this.renderer.render(this.escena, this.camara);
    }

    var hayTrabajo =
      this.animaciones.length > 0 ||
      this.entradas.length > 0 ||
      this.salidas.length > 0 ||
      this.transicionCamara !== null ||
      flotando ||
      this.necesitaRender;
    if (hayTrabajo) {
      this.programarBucle();
    }
  };

  /* ===================================================================
     Tablero de respaldo (DOM)
     =================================================================== */
  Vista.prototype.pintarRespaldo = function (estado) {
    var contenedor = this.raiz.querySelector("#tablero-fallback");
    if (!contenedor || !estado) {
      return;
    }

    if (!this.fbTablero) {
      contenedor.textContent = "";
      var marco = document.createElement("div");
      marco.className = "fb-marco";
      this.fbTablero = document.createElement("div");
      this.fbTablero.className = "fb-tablero";
      this.fbTablero.setAttribute("role", "grid");
      this.fbTablero.setAttribute("aria-label", "Tablero de la partida");
      marco.appendChild(this.fbTablero);
      contenedor.appendChild(marco);
      this.fbNota = document.createElement("p");
      this.fbNota.className = "fb-nota";
      this.fbNota.textContent =
        "Modo compatible: WebGL no está disponible. Toca una pieza y luego su destino.";
      contenedor.appendChild(this.fbNota);
    }

    this.fbTablero.textContent = "";

    var rey = this.turnoLetra === "w" ? "K" : "k";
    var reyNotacion = null;
    this.fichas.forEach(function (ficha, notacion) {
      if (ficha.codigo === rey) {
        reyNotacion = notacion;
      }
    });
    var enJaque =
      (estado.en_jaque || estado.estado === "jaque mate") && reyNotacion;

    var self = this;
    (estado.filas || []).forEach(function (fila) {
      fila.forEach(function (celda) {
        var boton = document.createElement("button");
        boton.type = "button";
        boton.className = "fb-casilla " + (celda.oscura ? "oscura" : "clara");
        boton.setAttribute("data-notacion", celda.notacion);
        boton.setAttribute(
          "aria-label",
          celda.notacion + (celda.pieza ? " " + celda.pieza : " vacía")
        );
        boton.textContent = celda.pieza || "";

        if (celda.resaltada) {
          boton.classList.add("resaltada");
        }
        if (enJaque && celda.notacion === reyNotacion) {
          boton.classList.add("jaque");
        }
        if (self.seleccion === celda.notacion) {
          boton.classList.add("seleccion");
        }
        if (self.seleccion && self.infoDestino(self.seleccion, celda.notacion)) {
          var marca = document.createElement("span");
          if (celda.codigo) {
            marca.className = "fb-captura";
          } else {
            marca.className = "fb-punto";
          }
          boton.appendChild(marca);
        }
        self.fbTablero.appendChild(boton);
      });
    });
  };

  /* ===================================================================
     Bot, sugerencias, mapa de calor y análisis por jugada
     =================================================================== */
  var MARCAS = { imprecision: "?!", error: "?", error_grave: "??" };
  var NOMBRES_TIPO = {
    buena: "Buena",
    imprecision: "Imprecisión",
    error: "Error",
    error_grave: "Error grave"
  };

  function peones(valor) {
    var v = valor / 100;
    return (v > 0 ? "+" : "") + v.toFixed(2);
  }

  function colorCalor(relativo) {
    return "hsl(" + Math.round(relativo * 120) + ", 70%, 42%)";
  }

  function pedirJSON(url, opciones) {
    var config = opciones || {};
    config.headers = Object.assign({ Accept: "application/json" }, config.headers || {});
    config.cache = "no-store";
    return fetch(url, config).then(function (respuesta) {
      return respuesta
        .json()
        .catch(function () {
          return {};
        })
        .then(function (datos) {
          if (!respuesta.ok) {
            throw new Error(datos.error || "La petición falló.");
          }
          return datos;
        });
    });
  }

  function cuerpoForm(campos) {
    var cuerpo = new URLSearchParams();
    Object.keys(campos).forEach(function (clave) {
      cuerpo.set(clave, String(campos[clave]));
    });
    return {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8" },
      body: cuerpo.toString()
    };
  }

  Vista.prototype.iniciarExtras = function () {
    var self = this;
    var enlazar = function (id, evento, fn) {
      var el = document.getElementById(id);
      if (el) {
        el.addEventListener(evento, fn);
      }
    };
    enlazar("btn-analizar", "click", function () {
      self.analizarPartida();
    });
    enlazar("btn-sugerir", "click", function () {
      self.sugerir();
    });
    enlazar("btn-calor", "click", function () {
      self.alternarCalor();
    });
    var cambioBot = function () {
      var color = document.getElementById("bot-color");
      var nivel = document.getElementById("bot-nivel");
      self.bot.color = color ? color.value : "";
      self.bot.nivel = nivel ? parseInt(nivel.value, 10) || 2 : 2;
      self.sincronizarPanelBot();
      self.revisarTurnoBot();
    };
    enlazar("bot-color", "change", cambioBot);
    enlazar("bot-nivel", "change", cambioBot);
    this.sincronizarPanelBot();

    if (this.bot.color === "blanco" && this.modo === "3d") {
      var camara = document.getElementById("cam-black");
      if (camara) {
        camara.click();
      }
    }
    this.cargarAnalisisJugadas(false);
    setTimeout(function () {
      self.revisarTurnoBot();
    }, 600);
  };

  Vista.prototype.alCambiarEstado = function () {
    var self = this;
    this.calor = null;
    this.sugerenciaMarca = null;
    this.marcaError = null;
    this.sincronizarPanelBot();
    if (this.calorActivo) {
      this.cargarCalor();
    }
    setTimeout(function () {
      self.revisarTurnoBot();
    }, 450);
  };

  Vista.prototype.repintar = function () {
    if (!this.estado) {
      return;
    }
    if (this.modo === "3d" && this.casillas) {
      this.pintarResaltados();
    } else {
      this.pintarRespaldo(this.estado);
    }
  };

  /* ---------- Bot ---------- */
  Vista.prototype.turnoDelBot = function () {
    return Boolean(
      this.bot.color && this.estado && !this.terminada && this.estado.turno === this.bot.color
    );
  };

  Vista.prototype.sincronizarPanelBot = function () {
    var color = document.getElementById("bot-color");
    var nivel = document.getElementById("bot-nivel");
    if (color) {
      color.value = this.bot.color || "";
    }
    if (nivel) {
      nivel.value = String(this.bot.nivel);
    }
    if (window.history && window.history.replaceState && window.URL) {
      var url = new URL(window.location.href);
      if (this.bot.color) {
        url.searchParams.set("bot", this.bot.color);
        url.searchParams.set("nivel", String(this.bot.nivel));
      } else {
        url.searchParams.delete("bot");
        url.searchParams.delete("nivel");
      }
      window.history.replaceState(null, "", url.toString());
    }
  };

  Vista.prototype.revisarTurnoBot = function () {
    if (this.turnoDelBot() && !this.botPensando && !this.ocupado) {
      this.jugarBot();
    }
  };

  Vista.prototype.jugarBot = function () {
    var self = this;
    this.botPensando = true;
    this.ocupado = true;
    var texto = document.getElementById("status-text");
    if (texto) {
      texto.textContent = "El bot está pensando…";
      texto.classList.remove("estado-oculto");
    }
    return pedirJSON(this.urls.bot, cuerpoForm({ nivel: this.bot.nivel }))
      .then(function () {
        return self.refrescar();
      })
      .catch(function (error) {
        self.mostrarAviso(error.message || "El bot no pudo jugar.", "error");
        self.bot.color = "";
        self.sincronizarPanelBot();
        return self.refrescar().catch(function () {});
      })
      .then(function () {
        self.botPensando = false;
        self.ocupado = false;
      });
  };

  var puedeSeleccionarOriginal = Vista.prototype.puedeSeleccionar;
  Vista.prototype.puedeSeleccionar = function (notacion) {
    if (this.botPensando || this.turnoDelBot()) {
      return false;
    }
    return puedeSeleccionarOriginal.call(this, notacion);
  };

  var seleccionarOriginal = Vista.prototype.seleccionar;
  Vista.prototype.seleccionar = function (notacion) {
    seleccionarOriginal.call(this, notacion);
    if (this.calorActivo) {
      this.cargarCalor();
    }
  };

  var clicOriginal = Vista.prototype.alClicCasilla;
  Vista.prototype.alClicCasilla = function (notacion) {
    var antes = this.seleccion;
    clicOriginal.call(this, notacion);
    if (this.seleccion !== antes && !this.ocupado) {
      this.repintar();
      if (this.calorActivo) {
        this.cargarCalor();
      }
    }
  };

  // Con el bot activo, deshacer retira también la respuesta del bot.
  Vista.prototype.deshacer = function () {
    var self = this;
    if (!this.urls.deshacer || this.ocupado) {
      return;
    }
    this.ocupado = true;
    var veces =
      this.bot.color &&
      this.estado &&
      this.estado.turno !== this.bot.color &&
      this.estado.historial.length >= 2
        ? 2
        : 1;
    var una = function () {
      return pedirJSON(self.urls.deshacer, { method: "POST" });
    };
    var cadena = una();
    if (veces === 2) {
      cadena = cadena.then(una);
    }
    cadena
      .then(function () {
        return self.refrescar();
      })
      .catch(function (error) {
        self.mostrarAviso(error.message || "No se pudo deshacer la jugada.", "error");
        return self.refrescar().catch(function () {});
      })
      .then(function () {
        self.ocupado = false;
      });
  };

  /* ---------- Sugerencia ---------- */
  Vista.prototype.sugerir = function () {
    var self = this;
    if (this.terminada || this.ocupado) {
      return;
    }
    var boton = document.getElementById("btn-sugerir");
    if (boton) {
      boton.disabled = true;
      boton.textContent = "Pensando…";
    }
    pedirJSON(this.urls.sugerencia)
      .then(function (datos) {
        var sugerencia = datos.sugerencia;
        if (!sugerencia) {
          self.mostrarAviso("No hay jugadas que sugerir.", "error");
          return;
        }
        self.sugerenciaMarca = sugerencia;
        self.marcaError = null;
        self.repintar();
        self.mostrarAviso(
          "Sugerencia: " +
            sugerencia.origen +
            " → " +
            sugerencia.destino +
            " (evaluación " +
            peones(sugerencia.evaluacion) +
            ")",
          "ok"
        );
      })
      .catch(function (error) {
        self.mostrarAviso(error.message, "error");
      })
      .then(function () {
        if (boton) {
          boton.disabled = false;
          boton.textContent = "Sugerir jugada";
        }
      });
  };

  /* ---------- Mapa de calor ---------- */
  Vista.prototype.alternarCalor = function () {
    this.calorActivo = !this.calorActivo;
    var boton = document.getElementById("btn-calor");
    var leyenda = document.getElementById("leyenda-calor");
    if (boton) {
      boton.classList.toggle("hud-btn-activo", this.calorActivo);
      boton.setAttribute("aria-pressed", this.calorActivo ? "true" : "false");
    }
    if (leyenda) {
      leyenda.hidden = !this.calorActivo;
    }
    if (this.calorActivo) {
      this.cargarCalor();
    } else {
      this.calor = null;
      this.repintar();
    }
  };

  Vista.prototype.cargarCalor = function () {
    var self = this;
    if (!this.calorActivo || this.terminada || this.turnoDelBot()) {
      return;
    }
    var token = (this.calorToken += 1);
    var url = this.urls.calor + (this.seleccion ? "?origen=" + this.seleccion : "");
    pedirJSON(url)
      .then(function (datos) {
        if (token !== self.calorToken || !self.calorActivo) {
          return;
        }
        var mapa = new Map();
        var mejor = null;
        datos.casillas.forEach(function (casilla) {
          mapa.set(casilla.destino, casilla);
          if (!mejor || casilla.valor > mejor.valor) {
            mejor = casilla;
          }
        });
        self.calor = mapa;
        var texto = document.getElementById("texto-calor");
        if (texto) {
          texto.textContent = mejor
            ? (self.seleccion
                ? "Mejor destino de esta pieza: "
                : "Mejor jugada: " + mejor.origen + " → ") +
              mejor.destino +
              " (" +
              peones(mejor.valor) +
              ")."
            : "Sin jugadas disponibles.";
        }
        self.repintar();
      })
      .catch(function (error) {
        self.mostrarAviso(error.message, "error");
      });
  };

  var resaltadosOriginal = Vista.prototype.pintarResaltados;
  Vista.prototype.pintarResaltados = function () {
    resaltadosOriginal.call(this);
    if (!this.estado || !this.casillas) {
      return;
    }
    var THREE = this.THREE;
    var casillas = this.casillas;
    var teñir = function (notacion, hex, intensidad) {
      var casilla = casillas.get(notacion);
      if (!casilla) {
        return;
      }
      casilla.material.color.setHex(hex);
      casilla.material.emissive.setHex(hex);
      casilla.material.emissiveIntensity = intensidad;
    };
    if (this.calor) {
      this.calor.forEach(function (info, notacion) {
        var casilla = casillas.get(notacion);
        if (!casilla) {
          return;
        }
        var color = new THREE.Color().setHSL(info.relativo * 0.33, 0.72, 0.42);
        casilla.material.color.copy(color);
        casilla.material.emissive.copy(color);
        casilla.material.emissiveIntensity = 0.45;
      });
    }
    if (this.marcaError) {
      teñir(this.marcaError.jugada.origen, 0xb91c1c, 0.6);
      teñir(this.marcaError.jugada.destino, 0xef4444, 0.8);
      if (this.marcaError.mejor) {
        teñir(this.marcaError.mejor.origen, 0x0891b2, 0.6);
        teñir(this.marcaError.mejor.destino, 0x22d3ee, 0.8);
      }
    }
    if (this.sugerenciaMarca) {
      teñir(this.sugerenciaMarca.origen, 0x0891b2, 0.6);
      teñir(this.sugerenciaMarca.destino, 0x22d3ee, 0.8);
    }
    this.solicitarRender();
  };

  var respaldoOriginal = Vista.prototype.pintarRespaldo;
  Vista.prototype.pintarRespaldo = function (estado) {
    respaldoOriginal.call(this, estado);
    if (!this.fbTablero) {
      return;
    }
    var tablero = this.fbTablero;
    var pintar = function (notacion, fondo) {
      var boton = tablero.querySelector('[data-notacion="' + notacion + '"]');
      if (boton) {
        boton.style.background = fondo;
      }
    };
    if (this.calor) {
      this.calor.forEach(function (info, notacion) {
        pintar(notacion, colorCalor(info.relativo));
      });
    }
    if (this.marcaError) {
      pintar(this.marcaError.jugada.origen, "#b91c1c");
      pintar(this.marcaError.jugada.destino, "#ef4444");
      if (this.marcaError.mejor) {
        pintar(this.marcaError.mejor.origen, "#0891b2");
        pintar(this.marcaError.mejor.destino, "#22d3ee");
      }
    }
    if (this.sugerenciaMarca) {
      pintar(this.sugerenciaMarca.origen, "#0891b2");
      pintar(this.sugerenciaMarca.destino, "#22d3ee");
    }
  };

  /* ---------- Análisis por jugada ---------- */
  Vista.prototype.pintarHistorial = function (estado) {
    var contenedor = document.getElementById("move-history");
    if (!contenedor) {
      return;
    }
    var self = this;
    var historial = estado.historial || [];
    contenedor.textContent = "";
    if (historial.length === 0) {
      var vacio = document.createElement("div");
      vacio.className = "vacio-mini centrado";
      vacio.textContent = "Selecciona una pieza para iniciar";
      contenedor.appendChild(vacio);
      return;
    }
    for (var i = 0; i < historial.length; i += 2) {
      var fila = document.createElement("div");
      fila.className = "historial-fila";
      var numero = document.createElement("span");
      numero.className = "historial-num";
      numero.textContent = Math.floor(i / 2) + 1 + ".";
      fila.appendChild(numero);
      [0, 1].forEach(function (k) {
        var indice = i + k;
        var celda = document.createElement("span");
        celda.className = k === 0 ? "historial-blanca" : "historial-negra";
        var jugada = historial[indice];
        if (jugada) {
          celda.classList.add("historial-jugada");
          celda.textContent = jugada.san;
          var info = self.analisisJugadas[indice];
          if (info && info.error) {
            var tipo = info.error.tipo;
            celda.classList.add("con-error", "error-" + tipo);
            var marca = document.createElement("b");
            marca.className = "marca-jugada";
            marca.textContent = MARCAS[tipo] || "";
            celda.appendChild(marca);
            celda.title =
              NOMBRES_TIPO[tipo] + ": pierde " + (info.error.perdida / 100).toFixed(1) + " peones";
          } else if (info && info.evaluacion !== null && info.evaluacion !== undefined) {
            celda.classList.add("analizada");
            celda.title = "Buena jugada";
          }
          celda.addEventListener("click", function () {
            self.mostrarMejor(indice);
          });
        }
        fila.appendChild(celda);
      });
      contenedor.appendChild(fila);
    }
    contenedor.scrollTop = contenedor.scrollHeight;
  };

  Vista.prototype.mostrarMejor = function (indice) {
    var self = this;
    var info = this.analisisJugadas[indice];
    this.sugerenciaMarca = null;
    if (!info || info.evaluacion === null || info.evaluacion === undefined) {
      this.marcaError = null;
      this.repintar();
      this.mostrarAviso("Pulsa «Analizar partida» para clasificar esta jugada.", "ok");
      return;
    }
    if (!info.error) {
      this.marcaError = null;
      this.repintar();
      this.mostrarAviso(info.san + " fue una buena jugada.", "ok");
      return;
    }
    pedirJSON(this.urls.mejor.replace("/jugadas/0/", "/jugadas/" + indice + "/"))
      .then(function (datos) {
        self.marcaError = {
          jugada: { origen: info.origen, destino: info.destino },
          mejor: datos.mejor
        };
        self.repintar();
        self.mostrarAviso(
          NOMBRES_TIPO[info.error.tipo] +
            ": " +
            info.san +
            " pierde " +
            (info.error.perdida / 100).toFixed(1) +
            " peones" +
            (datos.mejor
              ? ". El motor jugaba " + datos.mejor.origen + " → " + datos.mejor.destino + " (azul)."
              : "."),
          "error"
        );
      })
      .catch(function (error) {
        self.mostrarAviso(error.message, "error");
      });
  };

  Vista.prototype.cargarAnalisisJugadas = function (avisar) {
    var self = this;
    if (!this.urls.jugadasAnalisis) {
      return;
    }
    pedirJSON(this.urls.jugadasAnalisis)
      .then(function (datos) {
        self.analisisJugadas = datos.jugadas || [];
        var resumen = document.getElementById("resumen-analisis");
        if (resumen) {
          resumen.hidden = !datos.analizada;
          var textos = {
            buena: " buenas",
            imprecision: " imprecisiones",
            error: " errores",
            error_grave: " graves"
          };
          resumen.querySelectorAll(".chip").forEach(function (chip) {
            var tipo = chip.getAttribute("data-tipo");
            chip.textContent = (datos.resumen[tipo] || 0) + textos[tipo];
          });
        }
        if (self.estado) {
          self.pintarHistorial(self.estado);
        }
        if (avisar) {
          var malas =
            datos.resumen.imprecision + datos.resumen.error + datos.resumen.error_grave;
          self.mostrarAviso(
            malas === 0
              ? "Análisis listo: no se detectaron errores."
              : "Análisis listo: " +
                  malas +
                  " jugada(s) con fallos. Toca una marcada en el historial.",
            malas === 0 ? "ok" : "error"
          );
        }
      })
      .catch(function () {});
  };

  Vista.prototype.analizarPartida = function () {
    var self = this;
    var bloque = document.getElementById("analisis");
    pedirJSON(this.urls.analizar, { method: "POST" })
      .then(function () {
        if (bloque) {
          bloque.setAttribute("data-estado", "en curso");
        }
        self.sondearAnalisis();
      })
      .catch(function (error) {
        self.mostrarAviso(error.message || "No se pudo lanzar el análisis.", "error");
      });
  };

  Vista.prototype.sondearAnalisis = function () {
    var bloque = document.getElementById("analisis");
    if (!bloque || this.analisisTimer) {
      return;
    }
    var url = bloque.getAttribute("data-url");
    var self = this;
    var detener = function () {
      clearInterval(self.analisisTimer);
      self.analisisTimer = null;
    };
    var consultar = function () {
      pedirJSON(url)
        .then(function (datos) {
          var texto = bloque.querySelector(".progreso-texto");
          if (texto) {
            texto.textContent =
              datos.estado + ": " + datos.hechas + "/" + datos.total + " (" + datos.porcentaje + "%)";
          }
          var barra = bloque.querySelector(".barra");
          if (barra) {
            barra.style.width = datos.porcentaje + "%";
          }
          var error = bloque.querySelector(".mensaje.error");
          if (datos.error) {
            if (!error) {
              error = document.createElement("p");
              error.className = "mensaje error";
              bloque.appendChild(error);
            }
            error.textContent = datos.error;
          } else if (error) {
            error.remove();
          }
          if (datos.estado !== "en curso") {
            detener();
            bloque.setAttribute("data-estado", datos.estado);
            if (datos.estado === "terminado") {
              self.cargarAnalisisJugadas(true);
            }
          }
        })
        .catch(detener);
    };
    consultar();
    this.analisisTimer = setInterval(consultar, 700);
  };

  Vista.prototype.iniciarSondeoAnalisis = function () {
    this.iniciarExtras();
    var bloque = document.getElementById("analisis");
    if (bloque && bloque.getAttribute("data-estado") === "en curso") {
      this.sondearAnalisis();
    }
  };

  /* ===================================================================
     Arranque
     =================================================================== */
  function iniciar() {
    var raiz = document.getElementById("tablero3d");
    if (!raiz) {
      return;
    }
    var estadoInicial = leerEstadoInicial();
    var vista = new Vista(raiz, estadoInicial);
    vista.iniciar();
    if (!estadoInicial) {
      vista.mostrarAviso("No se pudo leer el estado inicial de la partida.", "error");
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar);
  } else {
    iniciar();
  }
})();

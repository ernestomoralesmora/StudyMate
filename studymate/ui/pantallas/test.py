"""Test al final de un bloque o directo (RF16), del número de preguntas elegido. Se responde con el ratón o
con las teclas que se indican en pantalla. Enter pasa a la siguiente."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout

from studymate.sesion.controlador import que_repasar

from studymate.gamificacion import zoo as z
from ..comun import Pagina, boton, etiqueta, minutos, tarjeta
from ..companero import Companero

LETRAS = ("A", "B", "C")


def _poner_estilo(boton_, nombre: str) -> None:
    """Cambia el aspecto de un botón (verde si es la correcta, rojo si se falló)."""
    boton_.setObjectName(nombre)
    for w in (boton_, *boton_.findChildren(type(boton_.letra))):
        w.style().unpolish(w)
        w.style().polish(w)


class OpcionTest(QPushButton):
    """Una respuesta del test: la letra en un círculo y el texto, que pasa a varias
    líneas si es largo (un QPushButton normal no corta el texto y se salía de la ventana)."""

    def __init__(self, letra: str):
        super().__init__()
        self.setObjectName("opcion")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        capa = QHBoxLayout(self)
        capa.setContentsMargins(14, 12, 18, 12)
        capa.setSpacing(14)
        self.letra = etiqueta(letra, "letra_opcion", ajustar=False)
        self.letra.setFixedSize(34, 34)
        self.letra.setAlignment(Qt.AlignCenter)
        self.texto = etiqueta("", "texto_opcion", ajustar=True)
        self.texto.setTextFormat(Qt.PlainText)
        capa.addWidget(self.letra, 0, Qt.AlignVCenter)
        capa.addWidget(self.texto, 1)
        for w in (self.letra, self.texto):  # el clic lo recibe el botón
            w.setAttribute(Qt.WA_TransparentForMouseEvents)

    def setText(self, texto: str) -> None:  # noqa: N802 (nombre de Qt)
        self.texto.setText(texto)
        self.setAccessibleName(f"Respuesta {self.letra.text()}: {texto}")
        self.updateGeometry()

    def sizeHint(self):  # noqa: N802
        return self.layout().sizeHint()

    def minimumSizeHint(self):  # noqa: N802
        return self.layout().minimumSize()

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, ancho: int) -> int:  # noqa: N802
        return self.layout().totalHeightForWidth(ancho)


class PantallaTest(Pagina):
    def __init__(self, ventana):
        super().__init__(ventana)
        self.preguntas: list[dict] = []
        self.respuestas: list[str] = []
        self.actual = 0
        self.respondida = False
        self.terminado = False

        self.companero = Companero("pregunta", lado_minimo=64)
        self.companero.setFixedSize(64, 64)
        self.titulo = etiqueta("", "titulo")
        self.titulo.setTextFormat(Qt.PlainText)
        self.progreso = etiqueta("", "subtitulo")
        cabecera = QHBoxLayout()
        cabecera.addWidget(self.companero)
        textos = QVBoxLayout()
        textos.addWidget(self.titulo)
        textos.addWidget(self.progreso)
        cabecera.addLayout(textos, 1)

        self.enunciado = etiqueta("", "cifra", ajustar=True)
        self.enunciado.setTextFormat(Qt.PlainText)
        self.opciones = [OpcionTest(l) for l in LETRAS]
        for l, b in zip(LETRAS, self.opciones):
            b.clicked.connect(lambda _=False, l=l: self._responder(l))
        self.explicacion = etiqueta("", ajustar=True)
        self.explicacion.setTextFormat(Qt.PlainText)
        self.caja = tarjeta(self.enunciado, *self.opciones, self.explicacion, espacio=12, margen=24)

        self.saltar = boton("Saltar el test", None, self._saltar)
        self.siguiente = boton("Siguiente  (Enter)", "primario", self._siguiente)
        botones = QHBoxLayout()
        botones.addWidget(self.saltar)
        botones.addStretch()
        botones.addWidget(self.siguiente)

        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 24, 28, 24)
        capa.setSpacing(16)
        capa.addLayout(cabecera)
        capa.addWidget(self.caja, 1)
        capa.addLayout(botones)

    # --- Carga de las preguntas (se generan en segundo plano al empezar el bloque)
    def al_mostrar(self) -> None:
        self.titulo.setText(self.ventana.titulo_test())
        self.saltar.setText("Salir del test" if self.ventana.test_libre else "Saltar el test")
        self.preguntas, self.respuestas, self.actual = [], [], 0
        self.respondida = self.terminado = False
        self.en_intro = not self.ventana.test_libre
        if self.en_intro:
            self._intro()
        else:
            self.actualizar_preguntas()
        self.setFocus()

    def _intro(self) -> None:
        """Pantalla de paso entre el estudio y el test: se empieza cuando se quiera."""
        c = self.ventana.controlador
        self.companero.set_expresion("feliz")
        estudiado = c.estudiado_por_bloque[-1] if c.estudiado_por_bloque else 0
        self.progreso.setText(f"Bloque {c.indice + 1} de {c.numero_bloques}  ·  has estudiado "
                              f"{minutos(estudiado)} de {minutos(c.objetivo_bloque_s)}")
        self.enunciado.setText("¡Se acabó el tiempo de estudio!")
        n = self.ventana.preguntas_pedidas()
        self.explicacion.setText(
            f"Ahora toca el test: {n} preguntas sobre «{c.bloque.tema}». Tómate un momento, respira "
            "y, cuando estés listo, empieza. Puedes responder con el ratón o con las teclas indicadas en cada pregunta.")
        for b in self.opciones:
            b.hide()
        self.siguiente.setText("Empezar el test  (Enter)")
        self.siguiente.show()
        self.siguiente.setEnabled(True)
        self.siguiente.setFocus()

    def actualizar_preguntas(self) -> None:
        """La ventana lo llama también cuando terminan de generarse."""
        if self.preguntas or getattr(self, "en_intro", False):
            return
        estado, datos = self.ventana.preguntas_del_bloque()
        if estado == "listo":
            self.preguntas = datos
            self._mostrar_pregunta()
        elif estado == "error":
            salir = "Sal del test y vuelve a intentarlo." if self.ventana.test_libre else \
                "Pulsa «Saltar el test» para seguir con la sesión."
            self._mensaje("No se ha podido preparar el test", f"{datos}\n\n{salir}", "triste")
        else:
            sobre = "los temas que has marcado" if self.ventana.test_libre else "este bloque"
            self._mensaje("Preparando las preguntas…",
                          f"El asistente está escribiendo {self.ventana.preguntas_pedidas()} preguntas "
                          f"sobre {sobre}.", "pregunta")

    def _mensaje(self, titulo: str, texto: str, cara: str) -> None:
        self.companero.set_expresion(cara)
        self.progreso.setText("")
        self.enunciado.setText(titulo)
        self.explicacion.setText(texto)
        for b in self.opciones:
            b.hide()
        # Mientras se preparan (o si fallan), solo se puede salir o saltar el test.
        self.siguiente.hide()
        self.siguiente.setEnabled(False)
        self.terminado = True

    # --- Preguntas -------------------------------------------------------------------
    def _mostrar_pregunta(self) -> None:
        p = self.preguntas[self.actual]
        self.companero.set_expresion("pregunta")
        cantidad = len(p["opciones"])
        teclas = "A o B" if cantidad == 2 else "A, B o C"
        self.progreso.setText(f"Pregunta {self.actual + 1} de {len(self.preguntas)}  ·  "
                              f"responde con el ratón o con {teclas}")
        self.enunciado.setText(p["enunciado"])
        for b in self.opciones[cantidad:]:
            b.hide()
        for b, texto in zip(self.opciones, p["opciones"]):
            b.setText(texto)
            _poner_estilo(b, "opcion")
            b.setEnabled(True)
            b.show()
        self.explicacion.setText("")
        self.siguiente.setText("Siguiente  (Enter)")
        self.siguiente.show()
        self.siguiente.setEnabled(False)
        self.respondida = False
        self.terminado = False

    def _responder(self, letra: str) -> None:
        if self.respondida or self.terminado or not self.preguntas:
            return
        p = self.preguntas[self.actual]
        if letra not in LETRAS[:len(p["opciones"])]:
            return
        self.respuestas.append(letra)
        self.respondida = True
        acierto = letra == p["correcta"]
        for l, b in zip(LETRAS, self.opciones):
            if l == p["correcta"]:
                _poner_estilo(b, "correcta")
            elif l == letra:
                _poner_estilo(b, "fallada")
        self.companero.set_expresion("feliz" if acierto else "triste")
        respuesta = p["opciones"][LETRAS.index(p["correcta"])]
        self.explicacion.setText(("✓ ¡Correcto! " if acierto else f"✗ La respuesta era «{respuesta}». ")
                                 + p["explicacion"])
        self.siguiente.setEnabled(True)
        self.siguiente.setFocus()

    def _siguiente(self) -> None:
        if getattr(self, "en_intro", False):
            self.en_intro = False
            self.actualizar_preguntas()
            self.setFocus()
            return
        if self.terminado:
            self._finalizar()
            return
        if not self.respondida:
            return
        self.actual += 1
        if self.actual < len(self.preguntas):
            self._mostrar_pregunta()
        else:
            self._resultado()

    def _resultado(self) -> None:
        aciertos = sum(r == p["correcta"] for r, p in zip(self.respuestas, self.preguntas))
        total = len(self.preguntas)
        repasar = que_repasar(self.preguntas, self.respuestas)
        self.terminado = True
        self._aciertos, self._total = aciertos, total
        self.companero.set_expresion({"bien": "feliz", "normal": "concentrado", "mal": "triste"}[
            z.resultado_test(z.nota_test(aciertos, total))])
        nota = z.nota_test(aciertos, total)
        cambios = self.ventana.aplicar_test(aciertos, total)
        self.progreso.setText(" ".join(cambios))
        self.enunciado.setText(f"Has acertado {aciertos} de {total} · un {f'{nota:g}'.replace('.', ',')}")
        for b in self.opciones:
            b.hide()
        if repasar:
            self.explicacion.setText("Qué repasar:\n\n" + "\n\n".join(f"•  {r}" for r in repasar))
        else:
            self.explicacion.setText("¡Todo correcto! Este bloque lo llevas bien.")
        self.siguiente.setText("Continuar  (Enter)")
        self.siguiente.setEnabled(True)
        self.siguiente.setFocus()

    def _finalizar(self) -> None:
        aciertos, total = getattr(self, "_aciertos", 0), getattr(self, "_total", 0)
        self._aciertos = self._total = 0
        self.ventana.test_terminado(aciertos, total)

    def _saltar(self) -> None:
        self._aciertos = self._total = 0
        self.ventana.test_terminado(0, 0)

    def keyPressEvent(self, evento):
        teclas = {Qt.Key_A: "A", Qt.Key_B: "B", Qt.Key_C: "C"}
        if evento.key() in teclas and self.opciones[0].isVisible():
            self._responder(teclas[evento.key()])
        elif evento.key() in (Qt.Key_Return, Qt.Key_Enter) and self.siguiente.isEnabled():
            self._siguiente()
        else:
            super().keyPressEvent(evento)

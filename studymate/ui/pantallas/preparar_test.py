"""Hacer un test directamente (sin sesión de estudio): se eligen los apuntes de la
asignatura y cuántas preguntas quieres (5, 10, 15… o las que escribas), y el
asistente las prepara sobre esos apuntes. No usa la cámara. La nota cambia el zoo
de la asignatura."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from studymate.gamificacion import zoo as z
from studymate.llm.preguntas import MAX_PREGUNTAS, MIN_PREGUNTAS, NUM_PREGUNTAS

from ..comun import Pagina, boton, etiqueta, selector_formato_test, selector_preguntas, tarjeta
from ..selector_apuntes import SelectorApuntes
from ..zoo_widget import AnimalIcono


class PantallaPrepararTest(Pagina):
    def __init__(self, ventana):
        super().__init__(ventana)
        self.icono = AnimalIcono("pez", 56)
        self.titulo = etiqueta("", "titulo")
        self.titulo.setTextFormat(Qt.PlainText)
        cabecera = QHBoxLayout()
        cabecera.addWidget(self.icono)
        textos = QVBoxLayout()
        textos.addWidget(self.titulo)
        textos.addWidget(etiqueta("Elige los apuntes, el número de preguntas y el formato del test.", "subtitulo"))
        cabecera.addLayout(textos, 1)

        self.selector = SelectorApuntes()
        self.preguntas = selector_preguntas()
        self.formato_test = selector_formato_test()
        fila_preguntas = QHBoxLayout()
        fila_preguntas.setSpacing(12)
        titulo_preguntas = etiqueta("¿De cuántas preguntas?", "etiqueta_campo", ajustar=False)
        titulo_preguntas.setBuddy(self.preguntas)
        fila_preguntas.addWidget(titulo_preguntas)
        fila_preguntas.addWidget(self.preguntas)
        fila_preguntas.addWidget(self.formato_test)
        fila_preguntas.addStretch()
        self.error = etiqueta("", "error")
        caja = tarjeta(etiqueta("¿Sobre qué quieres el test?", "etiqueta_campo"), self.selector,
                       etiqueta("Cada apunte marcado es un tema: las preguntas serán solo sobre "
                                "los temas que marques.", "nota"),
                       fila_preguntas,
                       etiqueta(f"Elige en la lista o escribe el número que quieras (de {MIN_PREGUNTAS} a "
                                f"{MAX_PREGUNTAS}). Con muchas preguntas tarda un poco más en prepararse.",
                                "nota"),
                       self.error, espacio=12, margen=24)
        contenido = QWidget()
        capa_contenido = QVBoxLayout(contenido)
        capa_contenido.setContentsMargins(0, 0, 8, 0)
        capa_contenido.addWidget(caja)
        capa_contenido.addStretch()
        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setWidget(contenido)

        botones = QHBoxLayout()
        botones.addWidget(boton("Volver al zoo", None, lambda: ventana.ir("inicio")))
        botones.addStretch()
        self.empezar = boton("Empezar el test", "primario", self._empezar)
        botones.addWidget(self.empezar)

        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 24, 28, 24)
        capa.setSpacing(16)
        capa.addLayout(cabecera)
        capa.addWidget(desplazable, 1)
        capa.addLayout(botones)

    def al_mostrar(self) -> None:
        recinto = z.cargar(self.ventana.carpeta).recinto(self.ventana.asignatura)
        self.icono.set_especie(recinto.especie)
        self.titulo.setText(f"Test de {recinto.asignatura}")
        self.selector.cargar(self.ventana.carpeta, recinto.asignatura)
        # Se propone el número del último test de esta asignatura.
        self.preguntas.setValue(recinto.ultimo_cuestionario.get("preguntas_test_libre", NUM_PREGUNTAS))
        self.formato_test.setCurrentIndex(int(bool(recinto.ultimo_cuestionario.get("verdadero_falso_libre"))))
        self.error.setText("")
        self.empezar.setFocus()

    def _empezar(self) -> None:
        elegidos = self.selector.elegidos()
        if not elegidos:
            self.error.setText("No hay ningún tema seleccionado para hacer el test. "
                               + ("Marca al menos uno." if self.selector.hay_apuntes()
                                  else "Sube primero los apuntes del tema."))
            return
        cuantas = self.preguntas.value()
        zoo = z.cargar(self.ventana.carpeta)
        preferencias = zoo.recinto(self.ventana.asignatura).ultimo_cuestionario
        verdadero_falso = self.formato_test.currentIndex() == 1
        preferencias["preguntas_test_libre"] = cuantas
        preferencias["verdadero_falso_libre"] = verdadero_falso
        z.guardar(zoo, self.ventana.carpeta)
        self.ventana.empezar_test_libre(elegidos, cuantas, verdadero_falso=verdadero_falso)

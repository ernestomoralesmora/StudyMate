"""Cuestionario antes de cada sesión (RF6): con él se adapta el plan."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QHBoxLayout, QPlainTextEdit,
                               QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from studymate.gamificacion import zoo as z
from studymate.llm.apuntes import unir
from studymate.llm.preguntas import MAX_PREGUNTAS, MIN_PREGUNTAS, NUM_PREGUNTAS
from studymate.llm.cuestionario import NIVELES_CANSANCIO, NIVELES_CONOCIMIENTO, PerfilSesion

from ..comun import ComboSinRueda, Pagina, SelectorMinutos, boton, etiqueta, selector_formato_test, selector_preguntas, tarjeta
from ..selector_apuntes import SelectorApuntes, nombre_tema
from ..zoo_widget import AnimalIcono


class OpcionMovil(QPushButton):
    """Tarjeta que se puede elegir (icono, título y explicación) para decir dónde va el móvil."""

    def __init__(self, icono: str, titulo: str, texto: str):
        super().__init__()
        self.setObjectName("tarjeta_opcion")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"{titulo}. {texto}")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        capa = QHBoxLayout(self)
        capa.setContentsMargins(16, 14, 16, 14)
        capa.setSpacing(14)
        dibujo = etiqueta(icono, "icono_opcion")
        dibujo.setAlignment(Qt.AlignCenter)
        textos = QVBoxLayout()
        textos.setSpacing(4)
        nombre = etiqueta(titulo)
        nombre.setStyleSheet("font-weight: 600;")
        explicacion = etiqueta(texto, "nota")
        textos.addWidget(nombre)
        textos.addWidget(explicacion)
        capa.addWidget(dibujo)
        capa.addLayout(textos, 1)
        for w in (dibujo, nombre, explicacion):  # el clic lo recibe el botón
            w.setAttribute(Qt.WA_TransparentForMouseEvents)

    def sizeHint(self):
        return self.layout().sizeHint()

    def minimumSizeHint(self):
        return self.layout().minimumSize()


def _pregunta(texto: str, campo, ayuda: str | None = None) -> QWidget:
    caja = QWidget()
    capa = QVBoxLayout(caja)
    capa.setContentsMargins(0, 0, 0, 6)
    capa.setSpacing(6)
    titulo = etiqueta(texto)
    titulo.setStyleSheet("font-weight: 600;")
    titulo.setBuddy(campo)  # lectores de pantalla: la pregunta nombra el campo
    capa.addWidget(titulo)
    if ayuda:
        capa.addWidget(etiqueta(ayuda, "nota"))
    capa.addWidget(campo)
    return caja


class PantallaCuestionario(Pagina):
    def __init__(self, ventana):
        super().__init__(ventana)
        # Tiempos: se eligen en la lista o se escriben; la rueda del ratón no los cambia.
        self.tiempo = SelectorMinutos([15, 20, 30, 45, 60, 75, 90, 120, 150, 180, 240], 10, 480)
        self.concentracion = SelectorMinutos([10, 15, 20, 25, 30, 40, 45, 50, 60, 90], 5, 120)
        # La concentración no puede pasar del tiempo que hay hoy para estudiar.
        self.tiempo.currentIndexChanged.connect(self._ajustar_concentracion)
        self.tiempo.lineEdit().editingFinished.connect(self._ajustar_concentracion)
        self.cansancio = ComboSinRueda()
        for k, v in NIVELES_CANSANCIO.items():
            self.cansancio.addItem(f"{k} · {v}", k)
        self.conocimiento = ComboSinRueda()
        for k, v in NIVELES_CONOCIMIENTO.items():
            self.conocimiento.addItem(f"{k} · {v}", k)
        # Forma de estudiar: con apuntes, con tablet o con las dos cosas. Con tablet, lo que
        # parezca un móvil en la mano no pausa (COCO no distingue tablet de móvil), pero
        # se sigue vigilando el sitio del móvil si está a la vista.
        self.con_apuntes = QCheckBox("Con apuntes (papel, libro…)")
        self.con_tablet = QCheckBox("Con tablet")
        self.con_ordenador = QCheckBox("Con el ordenador")
        dispositivos = QWidget()
        fila = QVBoxLayout(dispositivos)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.addWidget(self.con_apuntes)
        fila.addWidget(self.con_tablet)
        fila.addWidget(self.con_ordenador)
        # Dónde va a estar el móvil: dos tarjetas, se elige una.
        self.movil_mesa = OpcionMovil(
            "📱", "En su zona, a la vista",
            "Mejor de pie en un soporte; si no, tumbado en la mesa. Si lo coges, te avisamos.")
        self.movil_guardado = OpcionMovil(
            "🎒", "Guardado, fuera de la vista",
            "En la mochila, en otra habitación… Solo se pausa si aparece en tu mano.")
        self.donde_movil = QButtonGroup(self)
        self.donde_movil.setExclusive(True)
        caja_movil = QWidget()
        capa_movil = QHBoxLayout(caja_movil)
        capa_movil.setContentsMargins(0, 0, 0, 0)
        capa_movil.setSpacing(12)
        for opcion in (self.movil_mesa, self.movil_guardado):
            self.donde_movil.addButton(opcion)
            capa_movil.addWidget(opcion, 1)
        self.movil_mesa.setChecked(True)
        self.con_test = QCheckBox("Quiero un test al final de cada bloque, de")
        self.preguntas = selector_preguntas()
        self.formato_test = selector_formato_test()
        self.con_test.toggled.connect(self.formato_test.setEnabled)
        self.con_test.toggled.connect(self.preguntas.setEnabled)
        caja_test = QWidget()
        capa_test = QHBoxLayout(caja_test)
        capa_test.setContentsMargins(0, 0, 0, 0)
        capa_test.setSpacing(10)
        capa_test.addWidget(self.con_test)
        capa_test.addWidget(self.preguntas)
        capa_test.addWidget(self.formato_test)
        capa_test.addStretch()
        # Apuntes guardados de ESTA asignatura (se marcan los de hoy) y texto pegado solo para hoy.
        self.selector = SelectorApuntes()
        self.apuntes = QPlainTextEdit()
        self.apuntes.setPlaceholderText("O pega aquí un texto solo para esta sesión (opcional).")
        self.apuntes.setFixedHeight(70)
        caja_apuntes = QWidget()
        capa_apuntes = QVBoxLayout(caja_apuntes)
        capa_apuntes.setContentsMargins(0, 0, 0, 0)
        capa_apuntes.setSpacing(8)
        capa_apuntes.addWidget(self.selector)
        capa_apuntes.addWidget(self.apuntes)
        self.error = etiqueta("", "error")

        formulario = tarjeta(
            _pregunta("¿Qué vas a estudiar hoy?", caja_apuntes,
                      "Marca los apuntes de hoy: cada uno será un tema del plan. Los que subes se quedan "
                      "guardados en esta asignatura para las próximas veces. Se guarda solo su texto, en "
                      "este ordenador, y al asistente se le manda solo la parte de cada tema."),
            _pregunta("¿Cuánto tiempo tienes hoy para estudiar?", self.tiempo,
                      "Elige en la lista o escribe los minutos."),
            _pregunta("¿Cuántos minutos seguidos sueles aguantar concentrado?", self.concentracion,
                      "Con esto se decide lo largo que es cada bloque. Como mucho, el tiempo que tienes hoy."),
            _pregunta("¿Cómo de cansado estás?", self.cansancio),
            _pregunta("¿Cuánto sabes ya del tema?", self.conocimiento),
            _pregunta("¿Cómo vas a estudiar?", dispositivos,
                      "Marca las que quieras. Con tablet, usarla no pausará el tiempo."),
            _pregunta("¿Dónde vas a dejar el móvil?", caja_movil),
            _pregunta("Test", caja_test,
                      f"Elige en la lista o escribe cuántas quieres (de {MIN_PREGUNTAS} a {MAX_PREGUNTAS}). "
                      "El test va aparte: no se descuenta de tu tiempo de estudio."),
            espacio=14, margen=24,
        )

        contenido = QWidget()
        capa_contenido = QVBoxLayout(contenido)
        capa_contenido.setContentsMargins(0, 0, 8, 0)
        capa_contenido.addWidget(formulario)
        capa_contenido.addStretch()
        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setWidget(contenido)

        botones = QHBoxLayout()
        botones.addWidget(boton("Volver al zoo", None, lambda: ventana.ir("inicio")))
        botones.addStretch()
        self.siguiente = boton("Crear mi plan", "primario", self._enviar)
        botones.addWidget(self.siguiente)

        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 24, 28, 24)
        capa.setSpacing(14)
        self.icono = AnimalIcono("pez", 56)
        self.titulo = etiqueta("", "titulo")
        self.titulo.setTextFormat(Qt.PlainText)
        cabecera = QHBoxLayout()
        cabecera.addWidget(self.icono)
        textos = QVBoxLayout()
        textos.addWidget(self.titulo)
        textos.addWidget(etiqueta("Unas preguntas rápidas para adaptar esta sesión a cómo estás hoy.",
                                  "subtitulo"))
        cabecera.addLayout(textos, 1)
        capa.addLayout(cabecera)
        capa.addWidget(desplazable, 1)
        capa.addWidget(self.error)
        capa.addLayout(botones)

    def _recinto(self) -> z.Recinto | None:
        return z.cargar(self.ventana.carpeta).recinto(self.ventana.asignatura)

    def _ajustar_concentracion(self, *_):
        self.concentracion.poner_maximo(self.tiempo.value())

    def al_mostrar(self) -> None:
        recinto = self._recinto()
        self.icono.set_especie(recinto.especie)
        self.titulo.setText(f"Estudiar {recinto.asignatura}")
        # Se proponen las respuestas de la última sesión de ESTA asignatura.
        u = recinto.ultimo_cuestionario
        self.tiempo.setValue(u.get("tiempo_disponible_min", 60))
        self.concentracion.poner_maximo(self.tiempo.value())
        self.concentracion.setValue(u.get("concentracion_min", 25))
        self.cansancio.setCurrentIndex(u.get("cansancio", 2) - 1)
        self.conocimiento.setCurrentIndex(u.get("conocimiento_previo", 2) - 1)
        self.con_tablet.setChecked("tablet" in u.get("dispositivos_permitidos", []))
        self.con_apuntes.setChecked(u.get("con_apuntes", True))
        self.con_ordenador.setChecked(u.get("con_ordenador", False))
        (self.movil_mesa if u.get("movil_a_la_vista", True) else self.movil_guardado).setChecked(True)
        self.con_test.setChecked(u.get("con_test", True))
        self.preguntas.setValue(u.get("preguntas_test", NUM_PREGUNTAS))
        self.preguntas.setEnabled(self.con_test.isChecked())
        self.formato_test.setCurrentIndex(int(bool(u.get("verdadero_falso"))))
        self.formato_test.setEnabled(self.con_test.isChecked())
        self.apuntes.clear()
        # Se marcan los de la última sesión de esta asignatura (la primera vez, todos).
        anteriores = set(u["apuntes"]) if u.get("apuntes") else None
        self.selector.cargar(self.ventana.carpeta, recinto.asignatura, anteriores)
        self.error.setText("")
        self.tiempo.setFocus()

    def _enviar(self) -> None:
        self._ajustar_concentracion()  # por si el tiempo se escribió sin salir del campo
        asignatura = self.ventana.asignatura
        # Lo que se estudia hoy son los apuntes marcados: cada archivo es un tema del plan.
        elegidos = self.selector.elegidos()
        pegado = self.apuntes.toPlainText().strip()
        if not elegidos and not pegado:
            self.error.setText("Marca los apuntes que vas a estudiar hoy (o sube alguno, o pega un texto).")
            return
        if not (self.con_apuntes.isChecked() or self.con_tablet.isChecked() or self.con_ordenador.isChecked()):
            self.error.setText("Marca cómo vas a estudiar: con apuntes, con tablet o con el ordenador "
                               "(puedes marcar varias).")
            return
        temas = [nombre_tema(nombre) for nombre, _ in elegidos] or [asignatura]
        dispositivos = ["tablet"] if self.con_tablet.isChecked() else []
        try:
            perfil = PerfilSesion(
                tiempo_disponible_min=self.tiempo.value(),
                concentracion_min=self.concentracion.value(),
                cansancio=self.cansancio.currentData(),
                temas=temas,
                conocimiento_previo=self.conocimiento.currentData(),
                dispositivos_permitidos=dispositivos,
                con_test=self.con_test.isChecked(),
                preguntas_test=self.preguntas.value(),
                verdadero_falso=self.formato_test.currentIndex() == 1,
                movil_a_la_vista=self.movil_mesa.isChecked(),
                con_ordenador=self.con_ordenador.isChecked(),
                asignatura=asignatura,
            )
        except ValueError as error:
            self.error.setText(str(error))
            return
        # Se guardan en la asignatura para proponerlas la próxima vez (cada asignatura las suyas).
        zoo = z.cargar(self.ventana.carpeta)
        anterior = zoo.recinto(asignatura).ultimo_cuestionario
        zoo.recinto(asignatura).ultimo_cuestionario = {
            # El número del test directo (se elige en otra pantalla) se conserva.
            **{campo: anterior[campo] for campo in ("preguntas_test_libre", "verdadero_falso_libre")
               if campo in anterior},
            "tiempo_disponible_min": perfil.tiempo_disponible_min,
            "concentracion_min": perfil.concentracion_min, "cansancio": perfil.cansancio,
            "conocimiento_previo": perfil.conocimiento_previo,
            "dispositivos_permitidos": perfil.dispositivos_permitidos,
            "con_apuntes": self.con_apuntes.isChecked(),
            "con_ordenador": perfil.con_ordenador,
            "movil_a_la_vista": perfil.movil_a_la_vista, "con_test": perfil.con_test,
            "preguntas_test": perfil.preguntas_test,
            "verdadero_falso": perfil.verdadero_falso,
            "apuntes": sorted(self.selector.marcados()),
        }
        z.guardar(zoo, self.ventana.carpeta)
        self.ventana.cuestionario_listo(perfil, unir(pegado, elegidos))

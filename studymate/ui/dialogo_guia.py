"""Guía de uso: qué se puede hacer en StudyMate y para qué sirve cada cosa.

Se abre con el botón «Guía» de arriba a la derecha del zoo o con la tecla F1.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from studymate.gamificacion import zoo as z
from studymate.gamificacion.calificacion import UMBRAL_MALA, UMBRAL_MUY_BUENA
from studymate.vision.config import MARGEN_AUSENTE_S, MARGEN_CAMBIO_S

from .comun import boton, etiqueta, tarjeta


def _s(segundos: float) -> str:
    return f"{segundos:g}".replace(".", ",")

# (título, [(subtítulo o "", texto)])
SECCIONES = [
    ("¿Para qué sirve StudyMate?", [
        ("", "Es un compañero de estudio. Te prepara un plan de bloques a tu medida, la cámara "
             "comprueba que sigues estudiando (el tiempo se para si coges el móvil o te vas), "
             "haces un test sobre tus apuntes al acabar cada bloque y tu zoo crece cuando "
             "aprendes. Al final ves cuánto has estudiado de verdad."),
    ]),
    ("Tu zoo", [
        ("Asignaturas", "Cada asignatura es un recinto con su animal. Añádela con «Añadir una "
                        "asignatura» y quítala con «Quitar» en su tarjeta."),
        ("Animales", f"Con un {z.NOTA_BIEN} o más en un test llega otro animal (hasta "
                     f"{z.MAX_ANIMALES}); si suspendes, se va uno. El porcentaje es lo lleno que "
                     "está el recinto: la barra se pone amarilla por debajo del 50 % y naranja si se vacía."),
        ("Modo presentación", "Abajo a la derecha: añade o quita animales con + y − sin hacer "
                              "tests, para enseñar cómo cambia el zoo."),
        ("Tu nombre", "«Cambiar el nombre» le pone nombre a tu zoo."),
    ]),
    ("Una sesión de estudio, paso a paso", [
        ("1. Cuestionario", "Pulsa «Estudiar» en una asignatura. Marca los apuntes de hoy (cada "
                            "uno es un tema), cuánto tiempo tienes, cuántos minutos aguantas "
                            "concentrado y lo cansado que estás. Indica también si usas tablet u "
                            "ordenador para estudiar y si quieres test, de cuántas preguntas y de "
                            "qué tipo (tres opciones o verdadero o falso)."),
        ("2. Tu plan", "El asistente reparte tus temas en bloques con cifras redondas (15, 20, "
                       "25… min) y descansos cortos. Si no te convence, pulsa «Pedir otro plan» "
                       "(puedes decir qué cambiarías), «Editar manualmente» para escribir tú los "
                       "minutos o «Cambiar mis respuestas»."),
        ("3. Prepara tu sitio", "Siéntate como vas a estudiar y deja el móvil en su zona, a la "
                                "vista de la cámara. Cuando la aplicación lo encuentre, pulsa "
                                "«Empezar la sesión» (o Enter). Hasta entonces no cuenta el tiempo."),
        ("4. Estudiar", f"Solo tienes que estudiar. Si coges el móvil (a los "
                        f"{_s(MARGEN_CAMBIO_S)} s) o te levantas (a los {_s(MARGEN_AUSENTE_S)} s), "
                        "suena un pitido y el tiempo del bloque se para; vuelve a "
                        "contar solo cuando regresas. Si la cámara no está segura, te pregunta "
                        "«¿Sigues estudiando?» (responde con S o N). Puedes minimizar StudyMate: "
                        "verás una ventana pequeña con el tiempo."),
        ("5. Test", "Al acabar cada bloque, un test sobre esos apuntes. Responde con el ratón o "
                    "con las teclas A, B y C (A y B en verdadero o falso); Enter pasa a la "
                    "siguiente pregunta."),
        ("6. Descanso", "Un descanso corto con cuenta atrás: 2 min tras un bloque de hasta 19 "
                        "min, 3 de 20 a 29, 4 de 30 a 39… Si estudias el bloque sin parar ni una "
                        "vez, ganas 1 min; si paras varias veces, se acorta. Puedes empezar antes "
                        "el siguiente bloque."),
        ("7. Resumen", f"Tu nota es el tiempo que has estudiado de verdad sobre el que ha durado "
                       f"la sesión: muy buena desde {UMBRAL_MUY_BUENA}, mala por debajo de "
                       f"{UMBRAL_MALA}. Verás qué ha ido bien, qué mejorar y cómo ha cambiado tu zoo."),
    ]),
    ("Otras cosas que puedes hacer", [
        ("Hacer un test", "Desde la tarjeta de una asignatura, sin cámara ni sesión: eliges los "
                          "apuntes, cuántas preguntas y el tipo de test."),
        ("Historial", "«Ver el historial» muestra todas tus sesiones (puedes filtrar por "
                      "asignatura), los totales y la gráfica de la semana. Haz doble clic en una "
                      "para ver su resumen."),
        ("Terminar antes", "«Terminar la sesión» acaba cuando quieras; se califica con lo que "
                           "llevas."),
    ]),
    ("Tu privacidad", [
        ("", "Las imágenes de la cámara se analizan en tu ordenador y nunca se guardan ni se "
             "envían. Al asistente solo le llega el texto de tus apuntes. Cada usuario tiene su "
             "contraseña, su zoo y su historial."),
        ("Sin internet", "Si no hay conexión, la aplicación te avisa y calcula ella sola un plan "
                         "básico. La cámara funciona igual; lo que no se puede es generar tests."),
    ]),
    ("Teclas útiles", [
        ("", "F1: esta guía  ·  Enter: empezar o seguir  ·  A, B, C: responder el test  ·  "
             "S / N: responder a «¿Sigues estudiando?»"),
    ]),
]


class DialogoGuia(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Guía de StudyMate")
        self.setModal(True)
        self.resize(760, 640)

        contenido = QWidget()
        capa_contenido = QVBoxLayout(contenido)
        capa_contenido.setContentsMargins(0, 0, 8, 0)
        capa_contenido.setSpacing(14)
        for titulo, apartados in SECCIONES:
            partes = [etiqueta(titulo.upper(), "seccion")]
            for subtitulo, texto in apartados:
                if subtitulo:
                    nombre = etiqueta(subtitulo)
                    nombre.setStyleSheet("font-weight: 600;")
                    partes.append(nombre)
                partes.append(etiqueta(texto))
            capa_contenido.addWidget(tarjeta(*partes, espacio=6, margen=18))
        capa_contenido.addStretch()

        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setFrameShape(QFrame.NoFrame)
        desplazable.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        desplazable.setWidget(contenido)

        cerrar = boton("Entendido", "primario", self.accept)
        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(cerrar)

        capa = QVBoxLayout(self)
        capa.setContentsMargins(24, 24, 24, 24)
        capa.setSpacing(12)
        capa.addWidget(etiqueta("Guía de StudyMate", "cifra"))
        capa.addWidget(etiqueta("Todo lo que puedes hacer y para qué sirve.", "subtitulo"))
        capa.addWidget(desplazable, 1)
        capa.addLayout(fila)
        cerrar.setFocus()

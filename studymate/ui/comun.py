"""Piezas comunes de la interfaz: tarjetas, textos, botones e hilos de trabajo."""

import sys
import threading

import cv2
from PySide6.QtCore import QRectF, QRegularExpression, QSize, QThread, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QRegularExpressionValidator
from PySide6.QtWidgets import QAbstractButton, QComboBox, QFrame, QLabel, QMessageBox, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from studymate.llm.preguntas import MAX_PREGUNTAS, MIN_PREGUNTAS, NUM_PREGUNTAS, OPCIONES_PREGUNTAS

from . import estilo


class Pagina(QWidget):
    """Una pantalla. Recibe el foco al mostrarse para que funcionen las teclas."""

    def __init__(self, ventana):
        super().__init__()
        self.ventana = ventana
        self.setObjectName("pagina")
        self.setFocusPolicy(Qt.StrongFocus)  # para recibir las teclas (S/N, A/B/C, Enter)

    def al_mostrar(self) -> None:
        """La ventana lo llama cada vez que se enseña esta pantalla."""

    def al_ocultar(self) -> None:
        """La ventana lo llama al cambiar a otra pantalla."""


def tarjeta(*hijos, espacio: int = 12, margen: int = 20) -> QFrame:
    marco = QFrame()
    marco.setObjectName("tarjeta")
    capa = QVBoxLayout(marco)
    capa.setContentsMargins(margen, margen, margen, margen)
    capa.setSpacing(espacio)
    for h in hijos:
        if isinstance(h, QWidget):
            capa.addWidget(h)
        else:
            capa.addLayout(h)
    return marco


# Textos de una sola línea (cifras grandes, rótulos): sin ajuste de línea.
UNA_LINEA = ("cifra", "cifra_pequena", "grande", "seccion")


def etiqueta(texto: str = "", nombre: str | None = None, ajustar: bool | None = None) -> QLabel:
    e = QLabel(texto)
    if nombre:
        e.setObjectName(nombre)
    e.setWordWrap(nombre not in UNA_LINEA if ajustar is None else ajustar)
    # Que la ventana nunca la haga más baja de lo que necesita el texto: si no,
    # al maximizar se cortaban las letras. (Se modifica la política que ya tiene
    # para no perder el "alto según el ancho" de los textos con varias líneas.)
    politica = e.sizePolicy()
    politica.setVerticalPolicy(QSizePolicy.Minimum)
    e.setSizePolicy(politica)
    return e


def boton(texto: str, nombre: str | None = None, al_pulsar=None) -> QPushButton:
    b = QPushButton(texto)
    if nombre:
        b.setObjectName(nombre)
    if al_pulsar:
        b.clicked.connect(al_pulsar)
    return b


def minutos(segundos: float) -> str:
    s = max(0, int(round(segundos)))
    return f"{s // 60:02d}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def frame_a_pixmap(frame_bgr) -> QPixmap:
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    alto, ancho = rgb.shape[:2]
    imagen = QImage(rgb.data, ancho, alto, 3 * ancho, QImage.Format_RGB888)
    return QPixmap.fromImage(imagen.copy())


class Trabajo(QThread):
    """Ejecuta una función lenta (LLM) sin congelar la ventana.

    Emite (etiqueta, resultado) o (etiqueta, mensaje de error). Conviene
    conectarlo a métodos de la ventana (no a lambdas) para que la respuesta se
    procese en el hilo de la interfaz.
    """

    listo = Signal(object, object)
    fallo = Signal(object, str)

    def __init__(self, funcion, etiqueta=None, parent=None):
        super().__init__(parent)
        self._funcion = funcion
        self.etiqueta = etiqueta

    def run(self) -> None:
        try:
            resultado = self._funcion()
        except Exception as error:  # se enseña al usuario
            self.fallo.emit(self.etiqueta, str(error))
            return
        self.listo.emit(self.etiqueta, resultado)


class ComboSinRueda(QComboBox):
    """Desplegable que no cambia con la rueda del ratón: la rueda mueve la página.

    Así, al bajar por un formulario con la rueda, no se cambia un valor sin querer.
    """

    def wheelEvent(self, evento):  # noqa: N802 (nombre de Qt)
        evento.ignore()


class SelectorNumero(ComboSinRueda):
    """Un número (minutos, preguntas…): se elige en la lista que se despliega o se
    escribe con el teclado.

    No hay flechas ni rueda. Lo escrito se limita al rango [minimo, maximo].
    """

    def __init__(self, opciones: list[int], minimo: int, maximo: int, unidad: str = "min", parent=None):
        super().__init__(parent)
        self.minimo, self.maximo, self.unidad = minimo, maximo, unidad
        self.opciones, self.tope = list(opciones), maximo
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)  # lo escrito no se añade a la lista
        self._llenar()
        self.lineEdit().setValidator(
            QRegularExpressionValidator(QRegularExpression(r"^\s*\d{0,3}\s*[a-zA-ZáéíóúÁÉÍÓÚ]*\s*$"), self))
        self.lineEdit().editingFinished.connect(lambda: self.setValue(self.value()))

    def _llenar(self) -> None:
        self.clear()
        opciones = [m for m in self.opciones if self.minimo <= m <= self.maximo]
        if self.maximo not in opciones and self.maximo < self.tope:
            opciones.append(self.maximo)  # p. ej., con 25 min de estudio, la opción «25 min»
        for m in opciones:
            self.addItem(f"{m} {self.unidad}", m)

    def poner_maximo(self, maximo: int) -> None:
        """Cambia el máximo (sin pasar del original) y ajusta la lista y el valor elegido."""
        actual = self.value()
        self.maximo = max(self.minimo, min(self.tope, int(maximo)))
        self._llenar()
        self.setValue(min(actual, self.maximo))

    def value(self) -> int:
        cifras = "".join(c for c in self.currentText() if c.isdigit())
        valor = int(cifras) if cifras else self.minimo
        return max(self.minimo, min(self.maximo, valor))

    def setValue(self, minutos: int) -> None:  # noqa: N802 (como QSpinBox)
        minutos = max(self.minimo, min(self.maximo, int(minutos)))
        indice = self.findData(minutos)
        if indice >= 0:
            self.setCurrentIndex(indice)
        else:
            self.setEditText(f"{minutos} {self.unidad}")


def selector_formato_test() -> ComboSinRueda:
    selector = ComboSinRueda()
    selector.setAccessibleName("Formato del test")
    selector.addItems(["Tres opciones", "Verdadero o falso"])
    return selector


def selector_preguntas(valor: int = NUM_PREGUNTAS) -> SelectorNumero:
    """Cuántas preguntas tiene el test: 5, 10, 15… en la lista, o el número que se escriba."""
    selector = SelectorNumero(list(OPCIONES_PREGUNTAS), MIN_PREGUNTAS, MAX_PREGUNTAS, "preguntas")
    selector.setValue(valor)
    selector.setAccessibleName("Número de preguntas del test")
    selector.setMinimumWidth(150)
    return selector


class SelectorMinutos(SelectorNumero):
    """Minutos (la lista dice «25 min»)."""

    def __init__(self, opciones: list[int], minimo: int, maximo: int, parent=None):
        super().__init__(opciones, minimo, maximo, "min", parent)


class Interruptor(QAbstractButton):
    """Interruptor tipo móvil (encendido/apagado), con una pequeña animación.

    Funciona como una casilla: se marca con clic, con Espacio o desde una
    etiqueta asociada, y emite toggled(bool).
    """

    ANCHO, ALTO = 46, 26

    def __init__(self, marcado: bool = False, nombre: str = ""):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(marcado)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(self.ANCHO, self.ALTO)
        self.setAccessibleName(nombre)
        self._pos = 1.0 if marcado else 0.0  # 0 = izquierda (apagado), 1 = derecha
        self._animacion = QVariantAnimation(self)
        self._animacion.setDuration(140)
        self._animacion.valueChanged.connect(self._mover)
        self.toggled.connect(self._animar)

    def _animar(self, marcado: bool) -> None:
        self._animacion.stop()
        self._animacion.setStartValue(self._pos)
        self._animacion.setEndValue(1.0 if marcado else 0.0)
        self._animacion.start()

    def _mover(self, valor) -> None:
        self._pos = float(valor)
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 (nombre de Qt)
        return QSize(self.ANCHO, self.ALTO)

    def paintEvent(self, _evento):  # noqa: N802 (nombre de Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        encendido = QColor(estilo.ACENTO)
        apagado = QColor(estilo.BORDE)
        fondo = QColor(
            int(apagado.red() + (encendido.red() - apagado.red()) * self._pos),
            int(apagado.green() + (encendido.green() - apagado.green()) * self._pos),
            int(apagado.blue() + (encendido.blue() - apagado.blue()) * self._pos),
        )
        p.setPen(QPen(QColor(estilo.ACENTO if self.hasFocus() else estilo.BORDE), 1.5))
        p.setBrush(fondo)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        lado = r.height() - 6
        x = r.x() + 3 + (r.width() - lado - 6) * self._pos
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#07110D") if self._pos > 0.5 else QColor(estilo.TEXTO_2))
        p.drawEllipse(QRectF(x, r.y() + 3, lado, lado))
        p.end()


def preguntar(padre, titulo: str, texto: str, si: str = "Sí", no: str = "No") -> bool:
    """Pregunta de sí o no con los botones en español (los de Qt salen como «Yes» y «No»).
    Por defecto está marcado «No», para no hacer nada sin querer al pulsar Enter."""
    caja = QMessageBox(padre)
    caja.setIcon(QMessageBox.Question)
    caja.setWindowTitle(titulo)
    caja.setText(texto)
    boton_si = caja.addButton(si, QMessageBox.YesRole)
    boton_no = caja.addButton(no, QMessageBox.NoRole)
    caja.setDefaultButton(boton_no)
    caja.setEscapeButton(boton_no)
    caja.exec()
    return caja.clickedButton() is boton_si


def pitar(frecuencia: int = 880, duracion_ms: int = 350, veces: int = 2) -> None:
    """Pitido que se oye bien (en Windows, con winsound; si no, el de Qt).

    Va en un hilo aparte para no parar la interfaz mientras suena.
    """
    if sys.platform != "win32":
        from PySide6.QtWidgets import QApplication
        QApplication.beep()
        return

    def sonar():
        import winsound
        try:
            for _ in range(veces):
                winsound.Beep(frecuencia, duracion_ms)
        except RuntimeError:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)

    threading.Thread(target=sonar, daemon=True).start()

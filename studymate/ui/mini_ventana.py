"""Ventana pequeña flotante (estilo Discord) mientras StudyMate está minimizada.

Durante una sesión, StudyMate se puede minimizar o dejar detrás de otras
ventanas sin que se pare nada (estudie con apuntes, tablet u ordenador): la
cámara sigue detectando en su hilo y el tiempo sigue contando con las mismas
reglas (móvil, ausencia…). Mientras tanto, abajo a la derecha aparece esta
tarjeta, siempre encima de las demás ventanas y sin quitarles el foco:

    ▌(compañero)  Diseño de Sistemas Interactivos   [↗] ┌────────┐
    ▌             ● Estudiando   00:37 · quedan 9:12    │ cámara │
    ▌             ¿Sigues estudiando?   [Sí] [No]       └────────┘
                  (la última línea, solo si hay duda)

La cámara pequeña solo sale si en la sesión está encendido «Mostrar mi cámara».

La barra de la izquierda tiene el color del estado. Se puede arrastrar. «↗»
(o doble clic) vuelve a abrir StudyMate.
"""

import cv2
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import estilo
from .comun import frame_a_pixmap
from .companero import Companero

ANCHO = 450
ANCHO_SIN_CAMARA = ANCHO - 130  # sin la cámara (120) ni su separación (10)
MARGEN = 16  # separación del borde de la pantalla


class MiniCamara(QWidget):
    """La cámara del estudiante en pequeño, con el borde del color del estado."""

    LADO = (120, 90)

    def __init__(self):
        super().__init__()
        self.setFixedSize(*self.LADO)
        self._pixmap = None
        self._color = QColor(estilo.ACENTO)
        self.setAccessibleName("Tu cámara")

    def set_frame(self, frame_bgr, color: str) -> None:
        # Se reduce antes de convertirla (el doble para pantallas con escala).
        pequena = cv2.resize(frame_bgr, (self.LADO[0] * 2, self.LADO[1] * 2), interpolation=cv2.INTER_AREA)
        self._pixmap = frame_a_pixmap(pequena)
        self._color = QColor(color)
        self.update()

    def paintEvent(self, _evento):  # noqa: N802 (nombre de Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        camino = QPainterPath()
        camino.addRoundedRect(r, 8, 8)
        p.setClipPath(camino)
        if self._pixmap is not None:
            p.drawPixmap(r.toRect(), self._pixmap)
        else:
            p.fillRect(r, QColor(estilo.SUPERFICIE_2))
        p.setClipping(False)
        p.setPen(QPen(self._color, 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 8, 8)


class MiniVentana(QWidget):
    def __init__(self, al_abrir, al_responder, al_guardado):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)  # no roba el foco a lo que estés haciendo
        self.setWindowTitle("StudyMate")
        self.setFixedWidth(ANCHO)
        self._color = QColor(estilo.ACENTO)
        self._arrastre: QPoint | None = None
        self._colocada = False
        self._con_camara = True

        self.companero = Companero("concentrado", lado_minimo=44)
        self.companero.setFixedSize(44, 44)
        self.asignatura = QLabel("")
        self.asignatura.setStyleSheet(f"color: {estilo.TEXTO}; font-size: 13px; font-weight: 700;")
        self.asignatura.setTextFormat(Qt.PlainText)
        self.estado = QLabel("")
        self.estado.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.tiempo = QLabel("")
        self.tiempo.setStyleSheet(f"color: {estilo.TEXTO_2}; font-size: 12px;")
        abrir = self._boton("↗", al_abrir, "Abrir StudyMate")
        abrir.setFixedSize(28, 28)

        # Línea extra: duda (con Sí / No) o aviso del móvil.
        self.aviso = QLabel("")
        self.aviso.setWordWrap(True)
        self.aviso.setStyleSheet(f"color: {estilo.TEXTO}; font-size: 12px;")
        self.si = self._boton("Sí", lambda: al_responder(True), "Sí, sigo estudiando", principal=True)
        self.no = self._boton("No", lambda: al_responder(False), "No estoy estudiando")
        self.guardado = self._boton("Lo he guardado", al_guardado, "He guardado el móvil")
        fila_aviso = QHBoxLayout()
        fila_aviso.setSpacing(6)
        fila_aviso.addWidget(self.aviso, 1)
        for b in (self.si, self.no, self.guardado):
            fila_aviso.addWidget(b)
        self.caja_aviso = QWidget()
        self.caja_aviso.setLayout(fila_aviso)
        fila_aviso.setContentsMargins(0, 4, 0, 0)
        self.caja_aviso.hide()

        arriba = QHBoxLayout()
        arriba.setSpacing(6)
        arriba.addWidget(self.asignatura, 1)
        arriba.addWidget(abrir, 0, Qt.AlignTop)
        linea = QHBoxLayout()
        linea.setSpacing(10)
        linea.addWidget(self.estado)
        linea.addWidget(self.tiempo, 1)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        textos.addLayout(arriba)
        textos.addLayout(linea)
        textos.addWidget(self.caja_aviso)

        capa = QHBoxLayout(self)
        capa.setContentsMargins(18, 10, 10, 10)  # 18: deja sitio a la barra de color
        capa.setSpacing(10)
        self.camara = MiniCamara()
        capa.addWidget(self.companero, 0, Qt.AlignTop)
        capa.addLayout(textos, 1)
        capa.addWidget(self.camara, 0, Qt.AlignTop)

    @staticmethod
    def _boton(texto, accion, nombre, principal=False):
        b = QPushButton(texto)
        b.setCursor(Qt.PointingHandCursor)
        b.setAccessibleName(nombre)
        b.setToolTip(nombre)
        b.setFocusPolicy(Qt.NoFocus)
        fondo, letra = (estilo.ACENTO, "#07110D") if principal else (estilo.SUPERFICIE_2, estilo.TEXTO)
        b.setStyleSheet(f"QPushButton {{ background: {fondo}; color: {letra}; border: 1px solid {estilo.BORDE};"
                        f" border-radius: 8px; min-height: 26px; padding: 0 10px; font-size: 12px; }}"
                        f"QPushButton:hover {{ border: 1px solid {estilo.ACENTO}; }}")
        b.clicked.connect(lambda _=False: accion())
        return b

    # --- Contenido -----------------------------------------------------------------------
    def mostrar_camara(self, ver: bool) -> None:
        """Con «Mostrar mi cámara» apagado, la tarjeta sale sin imagen y más estrecha."""
        if ver == self._con_camara:
            return
        self._con_camara = ver
        self.camara.setVisible(ver)
        self.setFixedWidth(ANCHO if ver else ANCHO_SIN_CAMARA)
        self.adjustSize()
        if not self._arrastrada:
            self.colocar()
        elif self.isVisible():  # si la ha movido, se mantiene su borde derecho
            delta = ANCHO - ANCHO_SIN_CAMARA
            self.move(self.x() + (delta if not ver else -delta), self.y())
        self.update()

    def actualizar(self, asignatura: str, estado: str, estudiado: str, restante: str,
                   pregunta: str | None = None, movil_fuera: bool = False,
                   nombre: str | None = None, color: str | None = None, frame=None) -> None:
        color = color or estilo.COLOR_ESTADO[estado]
        if frame is not None and self._con_camara:
            self.camara.set_frame(frame, color)
        self._color = QColor(color)
        self.companero.set_estado(estado)
        self.asignatura.setText(self.asignatura.fontMetrics().elidedText(asignatura, Qt.ElideRight, 220))
        self.asignatura.setToolTip(asignatura)
        self.estado.setText(f"● {nombre or estilo.NOMBRE_ESTADO[estado]}")
        self.estado.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")
        self.tiempo.setText(f"{estudiado}{' · ' + restante if restante else ''}")
        if pregunta:
            self.aviso.setText(pregunta)
        elif movil_fuera:
            self.aviso.setText("📱 Tu móvil no está en su zona.")
        self.si.setVisible(bool(pregunta))
        self.no.setVisible(bool(pregunta))
        self.guardado.setVisible(movil_fuera and not pregunta)
        hay_aviso = bool(pregunta) or movil_fuera
        if hay_aviso != self.caja_aviso.isVisible():
            self.caja_aviso.setVisible(hay_aviso)
            self.adjustSize()
            if not self._arrastrada:
                self.colocar()
        self.update()

    # --- Posición: abajo a la derecha (o donde se arrastre) ------------------------------------
    _arrastrada = False

    def colocar(self) -> None:
        pantalla = QGuiApplication.primaryScreen().availableGeometry()
        self.adjustSize()
        self.move(pantalla.right() - self.width() - MARGEN, pantalla.bottom() - self.height() - MARGEN)

    def mostrar(self) -> None:
        if not self._arrastrada:
            self.colocar()
        self.show()
        self.raise_()

    # --- Dibujo: tarjeta oscura redondeada con la barra del color del estado ---------------
    def paintEvent(self, _evento):  # noqa: N802 (nombre de Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(estilo.BORDE), 1))
        p.setBrush(QColor(estilo.SUPERFICIE))
        p.drawRoundedRect(r, 12, 12)
        p.setPen(Qt.NoPen)
        p.setBrush(self._color)
        p.drawRoundedRect(r.x() + 6, r.y() + 10, 4, r.height() - 20, 2, 2)

    # --- Arrastrar y doble clic -------------------------------------------------------------
    def mousePressEvent(self, e):  # noqa: N802
        if e.button() == Qt.LeftButton:
            self._arrastre = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):  # noqa: N802
        if self._arrastre is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._arrastre)
            self._arrastrada = True

    def mouseReleaseEvent(self, _e):  # noqa: N802
        self._arrastre = None

    def mouseDoubleClickEvent(self, _e):  # noqa: N802
        self._abrir_por_doble_clic()

    def _abrir_por_doble_clic(self):
        for b in self.findChildren(QPushButton):
            if b.accessibleName() == "Abrir StudyMate":
                b.click()
                return

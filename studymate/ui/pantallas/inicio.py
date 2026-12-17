"""Panel principal: el zoo (un recinto por asignatura), la última sesión y empezar a estudiar."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QInputDialog, QMessageBox, QProgressBar,
                               QScrollArea, QVBoxLayout, QWidget)

from studymate.gamificacion import zoo as z
from studymate.sesion.historial import cargar_historial, estadisticas

from .. import estilo
from ..comun import Interruptor, Pagina, boton, etiqueta, preguntar, tarjeta
from ..companero import Companero
from ..dialogo_asignatura import DialogoAsignatura
from ..dialogo_guia import DialogoGuia
from ..zoo_widget import AnimalIcono, RecintoWidget


def color_salud(salud: int) -> str:
    return estilo.ACENTO if salud >= 50 else estilo.DUDOSO if salud > 0 else estilo.MOVIL


def horas(minutos: float) -> str:
    m = int(round(minutos))
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


class BarrasAvance(QWidget):
    """Las últimas 10 sesiones de una asignatura: color = calificación, alto = minutos."""

    def __init__(self, sesiones: list[dict]):
        super().__init__()
        self.sesiones = sesiones[-10:]
        self.setFixedHeight(26)
        nombres = {"muy_buena": "muy buena", "regular": "regular", "mala": "mala"}
        self.setAccessibleName("Últimas sesiones: " + (", ".join(
            nombres.get(s["calificacion"], s["calificacion"]) for s in self.sesiones) or "ninguna"))

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if not self.sesiones:
            p.setPen(QColor(estilo.TEXTO_2))
            p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft, "Aún no hay sesiones")
            p.end()
            return
        ancho = min(18.0, (self.width() - 9 * 5) / 10)
        maximo = max(60.0, max(s.get("minutos", 0) for s in self.sesiones))
        for i, s in enumerate(self.sesiones):
            alto = 6 + 20 * min(1.0, s.get("minutos", 0) / maximo)
            p.setBrush(QColor(estilo.COLOR_CALIFICACION.get(s["calificacion"], estilo.TEXTO_2)))
            p.drawRoundedRect(QRectF(i * (ancho + 5), self.height() - alto, ancho, alto), 4, 4)
        p.end()


ANCHO_TARJETA = 260

# Tarjetas y panel más compactos: letra y botones algo más pequeños que en el resto.
ESTILO_TARJETA = """
QLabel#nota { font-size: 12px; }
QLabel#seccion { font-size: 11px; }
QPushButton { min-height: 32px; font-size: 13px; padding: 0 10px; border-radius: 10px; }
QProgressBar { height: 8px; }
"""
ESTILO_LATERAL = """
QLabel { font-size: 14px; }
QLabel#cifra { font-size: 20px; }
QLabel#nota { font-size: 12px; }
QPushButton { min-height: 36px; font-size: 14px; }
"""


class TarjetaRecinto(QFrame):
    def __init__(self, recinto: z.Recinto, al_quitar, al_estudiar, al_test,
                 al_cambiar_animales=None):
        super().__init__()
        self.setObjectName("tarjeta")
        self.setFixedWidth(ANCHO_TARJETA)  # tamaño fijo: no se estiran aunque haya pocas
        self.setStyleSheet(ESTILO_TARJETA)
        r = recinto
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 12)
        capa.setSpacing(8)
        capa.addWidget(RecintoWidget(r))

        cuerpo = QVBoxLayout()
        cuerpo.setContentsMargins(12, 0, 12, 0)
        cuerpo.setSpacing(6)
        cabecera = QHBoxLayout()
        cabecera.setSpacing(8)
        cabecera.addWidget(AnimalIcono(r.especie, 28))
        textos = QVBoxLayout()
        textos.setSpacing(2)
        # El nombre ocupa SIEMPRE dos líneas (aunque sea corto) y, si no cabe, se
        # corta con «…»: así todas las tarjetas miden lo mismo.
        nombre = etiqueta("", "cifra", ajustar=True)
        nombre.setTextFormat(Qt.PlainText)
        nombre.setStyleSheet("font-size: 15px;")
        letra = QFont(nombre.font())
        letra.setPixelSize(15)
        letra.setBold(True)
        medida = QFontMetrics(letra)
        ancho_texto = ANCHO_TARJETA - 24 - 28 - 8  # márgenes, icono y separación
        nombre.setText(en_dos_lineas(r.asignatura, medida, ancho_texto))
        nombre.setFixedHeight(medida.lineSpacing() * 2 + 2)
        nombre.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        nombre.setToolTip(r.asignatura)
        textos.addWidget(nombre)
        detalle = f"{r.animal.habitat} · {r.describir_animales()}"
        linea = etiqueta(detalle, "nota", ajustar=False)
        linea.setText(QFontMetrics(linea.font()).elidedText(detalle, Qt.ElideRight, ancho_texto))
        linea.setToolTip(detalle)
        textos.addWidget(linea)
        cabecera.addLayout(textos, 1)
        cuerpo.addLayout(cabecera)

        salud = QProgressBar()
        salud.setRange(0, 100)
        salud.setValue(r.salud)
        salud.setTextVisible(False)
        salud.setAccessibleName(f"Salud del recinto: {r.salud} por ciento")
        salud.setStyleSheet(f"QProgressBar::chunk {{ background: {color_salud(r.salud)}; border-radius: 6px; }}")
        fila_salud = QHBoxLayout()
        fila_salud.addWidget(salud, 1)
        fila_salud.addWidget(etiqueta(f"{r.salud} % salud", "nota", ajustar=False))
        cuerpo.addLayout(fila_salud)

        fila_avance = QHBoxLayout()
        fila_avance.addWidget(etiqueta("AVANCE", "seccion"))
        fila_avance.addStretch()
        resumen = f"{len(r.sesiones)} sesiones · {horas(r.minutos)}" if r.sesiones else "sin sesiones"
        if r.racha_buenas:
            resumen += f" · racha {r.racha_buenas}"
        fila_avance.addWidget(etiqueta(resumen, "nota", ajustar=False))
        cuerpo.addLayout(fila_avance)
        cuerpo.addWidget(BarrasAvance(r.sesiones))
        estudiar = boton("Estudiar", "primario", lambda: al_estudiar(r.asignatura))
        estudiar.setAccessibleName(f"Estudiar {r.asignatura}")
        test = boton("Hacer un test", None, lambda: al_test(r.asignatura))
        test.setAccessibleName(f"Hacer un test de {r.asignatura}")
        quitar = boton("Quitar", None, lambda: al_quitar(r))
        quitar.setAccessibleName(f"Quitar {r.asignatura} del zoo")
        acciones = QHBoxLayout()
        acciones.addWidget(test, 1)
        acciones.addWidget(quitar)
        cuerpo.addWidget(estudiar)
        cuerpo.addLayout(acciones)
        if al_cambiar_animales is not None:
            # Modo presentación: enseñar cómo crece o se vacía el recinto sin hacer tests.
            menos = boton(f"− {r.animal.nombre.lower()}", None, lambda: al_cambiar_animales(r, -1))
            mas = boton(f"+ {r.animal.nombre.lower()}", None, lambda: al_cambiar_animales(r, 1))
            menos.setAccessibleName(f"Quitar un animal de {r.asignatura}")
            mas.setAccessibleName(f"Añadir un animal a {r.asignatura}")
            menos.setEnabled(r.animales > 0)
            mas.setEnabled(r.animales < z.MAX_ANIMALES)
            demo = QHBoxLayout()
            demo.addWidget(menos, 1)
            demo.addWidget(mas, 1)
            cuerpo.addLayout(demo)
        capa.addLayout(cuerpo)


def en_dos_lineas(texto: str, medida: QFontMetrics, ancho: int) -> str:
    """Parte el texto en dos líneas como mucho (por palabras); lo que sobra, con «…»."""
    lineas, actual = [], ""
    for palabra in texto.split():
        prueba = f"{actual} {palabra}".strip()
        if medida.horizontalAdvance(prueba) <= ancho or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = palabra
    lineas.append(actual)
    if len(lineas) > 2:
        lineas = [lineas[0], " ".join(lineas[1:])]
    return "\n".join(medida.elidedText(l, Qt.ElideRight, ancho) for l in lineas)


class PantallaInicio(Pagina):
    def __init__(self, ventana):
        super().__init__(ventana)
        cabecera = QHBoxLayout()
        self.companero = Companero("concentrado", lado_minimo=72)
        self.companero.setFixedSize(72, 72)
        titulos = QVBoxLayout()
        self.titulo = etiqueta("Mi zoo", "titulo")
        self.titulo.setTextFormat(Qt.PlainText)
        fila_titulo = QHBoxLayout()
        fila_titulo.addWidget(self.titulo)
        renombrar = boton("Cambiar el nombre", None, self._renombrar)
        renombrar.setMinimumHeight(34)
        fila_titulo.addWidget(renombrar)
        fila_titulo.addStretch()
        titulos.addLayout(fila_titulo)
        self.subtitulo = etiqueta("", "subtitulo")
        titulos.addWidget(self.subtitulo)
        cabecera.addWidget(self.companero)
        cabecera.addLayout(titulos, 1)
        guia = boton("?  Guía", None, self._abrir_guia)
        guia.setToolTip("Qué puedes hacer en StudyMate (F1)")
        guia.setAccessibleName("Guía de uso")
        cabecera.addWidget(guia, 0, Qt.AlignTop)
        cabecera.addWidget(boton("Cerrar sesión", None, ventana.cerrar_sesion), 0, Qt.AlignTop)
        QShortcut(QKeySequence(Qt.Key_F1), self, self._abrir_guia)

        # Recintos (se rehacen cada vez que se muestra la pantalla).
        self.contenido = QWidget()
        self.rejilla = QGridLayout(self.contenido)
        self.rejilla.setContentsMargins(0, 0, 8, 0)
        self.rejilla.setSpacing(16)
        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setWidget(self.contenido)

        self.mensaje = etiqueta("")
        self.anadir = boton("Añadir una asignatura", None, self._anadir)
        acciones = tarjeta(self.mensaje, self.anadir,
                           boton("Ver el historial", None, lambda: ventana.ir("historial")))

        self.cifras = {}
        cifras = QGridLayout()
        cifras.setHorizontalSpacing(16)
        for i, (clave, texto) in enumerate([("asignaturas", "asignaturas"), ("animales", "animales"),
                                           ("semana", "min esta semana"), ("total", "estudiado en total")]):
            cifra = etiqueta("0", "cifra")
            self.cifras[clave] = cifra
            cifras.addWidget(cifra, (i // 2) * 2, i % 2)
            cifras.addWidget(etiqueta(texto, "nota"), (i // 2) * 2 + 1, i % 2)
        resumen = tarjeta(etiqueta("TU ZOO", "seccion"), cifras)

        # Modo presentación: botones + y − en cada recinto para enseñar el zoo.
        self.presentacion = Interruptor(False, "Modo presentación")
        self.presentacion.toggled.connect(self._cambiar_presentacion)
        fila_presentacion = QHBoxLayout()
        fila_presentacion.addWidget(self.presentacion)
        fila_presentacion.addWidget(etiqueta("Modo presentación", "etiqueta_campo", ajustar=False))
        fila_presentacion.addStretch()
        self.explica_presentacion = etiqueta("Añade o quita animales sin hacer tests, para enseñar "
                                             "cómo cambia el zoo.", "nota")
        self.aviso_presentacion = etiqueta("", "nota")
        self.explica_presentacion.hide()  # solo con el modo activado: así el panel cabe
        self.aviso_presentacion.hide()
        caja_presentacion = tarjeta(fila_presentacion, self.explica_presentacion, self.aviso_presentacion)

        # Antes había aquí una tarjeta «Tu última sesión» al volver de una sesión; se
        # solapaba con el resto y repetía lo que ya está en el resumen y el historial.
        lateral = QVBoxLayout()
        lateral.setSpacing(16)
        lateral.addWidget(acciones)
        lateral.addWidget(resumen)
        lateral.addWidget(caja_presentacion)
        lateral.addStretch()
        caja_lateral = QWidget()
        caja_lateral.setLayout(lateral)
        caja_lateral.setFixedWidth(280)
        caja_lateral.setStyleSheet(ESTILO_LATERAL)
        # Si la ventana es baja, el panel se desplaza en vez de aplastar (y cortar) los textos.
        lateral_desplazable = QScrollArea()
        lateral_desplazable.setWidgetResizable(True)
        lateral_desplazable.setFrameShape(QFrame.NoFrame)
        lateral_desplazable.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lateral_desplazable.setWidget(caja_lateral)
        lateral_desplazable.setFixedWidth(280 + 14)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(16)
        cuerpo.addWidget(desplazable, 1)
        cuerpo.addWidget(lateral_desplazable)

        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 24, 28, 24)
        capa.setSpacing(18)
        capa.addLayout(cabecera)
        capa.addLayout(cuerpo, 1)

    def al_mostrar(self) -> None:
        carpeta = self.ventana.carpeta
        zoo = z.cargar(carpeta)
        self.titulo.setText(zoo.nombre)
        animo_arriba, animo_panel = z.frases_animo(2)
        self.subtitulo.setText(f"Hola, {self.ventana.usuario.nombre.split()[0]}. {animo_arriba}")
        self._pintar_recintos(zoo)
        self.mensaje.setText(animo_panel)
        e = estadisticas(cargar_historial(carpeta))
        self.cifras["asignaturas"].setText(f"{len(zoo.recintos)}/{z.MAX_RECINTOS}")
        self.cifras["animales"].setText(str(zoo.total_animales))
        self.cifras["semana"].setText(str(e["minutos_semana"]))
        self.cifras["total"].setText(horas(zoo.total_minutos))
        peor = zoo.necesita_atencion()
        self.companero.set_expresion("neutro" if peor is None else "feliz" if peor.salud >= 80
                                     else "concentrado" if peor.salud > 0 else "triste")

        self.anadir.setFocus()

    def _pintar_recintos(self, zoo: z.Zoo) -> None:
        while self.rejilla.count():
            item = self.rejilla.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not zoo.recintos:
            vacio = tarjeta(
                etiqueta("Tu zoo está vacío", "cifra"),
                etiqueta("Añade las asignaturas de este curso y elige un animal para cada una. "
                         "Cada recinto empieza con un animal (10 %) y crece con las notas de tus tests."),
                boton("Añadir mi primera asignatura", "primario", self._anadir),
            )
            self.tarjetas = []
            self.rejilla.addWidget(vacio, 0, 0)
            self.rejilla.setRowStretch(1, 1)
            return
        cambiar = self._cambiar_animales if self.presentacion.isChecked() else None
        self.tarjetas = [TarjetaRecinto(r, self._quitar, self.ventana.elegir_asignatura,
                                        self.ventana.preparar_test_libre, cambiar) for r in zoo.recintos]
        self._recolocar()

    def _recolocar(self) -> None:
        """Tantas columnas como quepan; las tarjetas no cambian de tamaño."""
        tarjetas = getattr(self, "tarjetas", [])
        if not tarjetas:
            return
        for t in tarjetas:
            self.rejilla.removeWidget(t)
        columnas = max(1, (self.contenido.width() + 16) // (ANCHO_TARJETA + 16))
        for i, t in enumerate(tarjetas):
            self.rejilla.addWidget(t, i // columnas, i % columnas, Qt.AlignTop | Qt.AlignLeft)
        for c in range(self.rejilla.columnCount()):
            self.rejilla.setColumnStretch(c, 0)
        self.rejilla.setColumnStretch(columnas, 1)
        self.rejilla.setRowStretch((len(tarjetas) + columnas - 1) // columnas, 1)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._recolocar()

    def _cambiar_presentacion(self, activo: bool) -> None:
        self.aviso_presentacion.setText("")
        self.aviso_presentacion.hide()
        self.explica_presentacion.setVisible(activo)
        self._pintar_recintos(z.cargar(self.ventana.carpeta))

    def _cambiar_animales(self, recinto: z.Recinto, cambio: int) -> None:
        zoo = z.cargar(self.ventana.carpeta)
        self.aviso_presentacion.setText(z.cambiar_animales(zoo, recinto.asignatura, cambio))
        self.aviso_presentacion.show()
        z.guardar(zoo, self.ventana.carpeta)
        self.al_mostrar()

    def _abrir_guia(self) -> None:
        DialogoGuia(self).exec()

    def _renombrar(self) -> None:
        zoo = z.cargar(self.ventana.carpeta)
        nombre, aceptado = QInputDialog.getText(self, "Nombre del zoo", "¿Cómo se llama tu zoo?", text=zoo.nombre)
        if not aceptado:
            return
        try:
            zoo.renombrar(nombre)
        except z.ErrorZoo as error:
            QMessageBox.warning(self, "Nombre del zoo", str(error))
            return
        z.guardar(zoo, self.ventana.carpeta)
        self.titulo.setText(zoo.nombre)

    def _anadir(self) -> None:
        dialogo = DialogoAsignatura(z.cargar(self.ventana.carpeta), self.ventana.carpeta, self)
        if dialogo.exec():
            self.al_mostrar()

    def _quitar(self, recinto: z.Recinto) -> None:
        if preguntar(self, "Quitar asignatura",
                     f"¿Quitar {recinto.asignatura} del zoo? Se pierden su recinto, sus "
                     f"{recinto.animal.plural} y su avance. No se puede deshacer.", si="Sí, quitar"):
            zoo = z.cargar(self.ventana.carpeta)
            zoo.quitar(recinto.asignatura)
            z.guardar(zoo, self.ventana.carpeta)
            self.al_mostrar()

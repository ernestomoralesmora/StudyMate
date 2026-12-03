"""Historial de sesiones: totales, minutos de los últimos 7 días y la lista."""

from datetime import datetime

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QGridLayout, QHBoxLayout, QHeaderView,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from studymate.gamificacion import zoo as z
from studymate.sesion.historial import cargar_historial, estadisticas, minutos_por_dia

from .. import estilo
from ..comun import Pagina, boton, etiqueta, tarjeta

DIAS = "LMXJVSD"


class GraficaSemana(QWidget):
    """Barras con los minutos estudiados cada día de la última semana."""

    def __init__(self):
        super().__init__()
        self.datos: list = []
        self.setMinimumHeight(96)
        self.setMaximumHeight(110)
        self.setAccessibleName("Minutos estudiados en los últimos 7 días")

    def set_datos(self, datos) -> None:
        self.datos = datos
        self.setAccessibleDescription(", ".join(f"{d.strftime('%d/%m')}: {round(m)} min" for d, m in datos))
        self.update()

    def paintEvent(self, _evento):
        if not self.datos:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fuente = QFont(self.font())
        fuente.setPixelSize(12)
        p.setFont(fuente)
        maximo = max(max(m for _, m in self.datos), 1)
        n = len(self.datos)
        hueco = self.width() / n
        alto_barras = self.height() - 40
        for i, (dia, mins) in enumerate(self.datos):
            ancho = min(42, hueco * 0.6)
            x = i * hueco + (hueco - ancho) / 2
            h = alto_barras * mins / maximo
            hoy = i == n - 1
            color = QColor(estilo.ACENTO if hoy else "#2BBF6A")
            p.setPen(Qt.NoPen)
            p.setBrush(color if mins else QColor(estilo.BORDE))
            p.drawRoundedRect(QRectF(x, 18 + alto_barras - max(h, 3), ancho, max(h, 3)), 5, 5)
            p.setPen(QColor(estilo.TEXTO if mins else estilo.TEXTO_2))
            p.drawText(QRectF(i * hueco, 18 + alto_barras - max(h, 3) - 18, hueco, 16),
                       Qt.AlignCenter, f"{round(mins)}" if mins else "")
            p.setPen(QColor(estilo.TEXTO if hoy else estilo.TEXTO_2))
            p.drawText(QRectF(i * hueco, self.height() - 22, hueco, 18), Qt.AlignCenter,
                       "Hoy" if hoy else DIAS[dia.weekday()])
        p.end()


class PantallaHistorial(Pagina):
    COLUMNAS = ["Fecha", "Asignatura", "Temas", "Estudiado", "Previsto", "Nota", "Test", "Móvil", "Ausencias"]

    def __init__(self, ventana):
        super().__init__(ventana)
        self.cifras = {}
        self.asignaturas: list[str] = []  # las del zoo ahora mismo
        rejilla = QGridLayout()
        rejilla.setHorizontalSpacing(20)
        rejilla.setVerticalSpacing(0)
        for i, (clave, texto) in enumerate([("sesiones", "sesiones"), ("minutos_total", "min en total"),
                                           ("minutos_semana", "min esta semana"),
                                           ("media_puntuacion", "nota media"),
                                           ("acierto_test", "% aciertos en tests")]):
            cifra = etiqueta("0", "cifra_pequena")
            self.cifras[clave] = cifra
            rejilla.addWidget(cifra, 0, i)
            rejilla.addWidget(etiqueta(texto, "nota"), 1, i)
        self.grafica = GraficaSemana()
        # Abajo y compacto: lo principal es la lista de sesiones.
        abajo = QHBoxLayout()
        abajo.setSpacing(16)
        totales = tarjeta(etiqueta("EN TOTAL", "seccion"), rejilla, espacio=8, margen=14)
        semana = tarjeta(etiqueta("ÚLTIMOS 7 DÍAS (MIN)", "seccion"), self.grafica, espacio=4, margen=14)
        abajo.addWidget(totales, 3)
        abajo.addWidget(semana, 2)

        self.tabla = QTableWidget(0, len(self.COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(self.COLUMNAS)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setShowGrid(False)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tabla.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tabla.setCursor(Qt.PointingHandCursor)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setMouseTracking(True)  # para el resaltado al pasar el ratón
        # Sin el foco, la fila elegida se pinta igual que con él: antes Windows le ponía
        # su color de «sin foco», muy claro y con el texto casi invisible.
        paleta = self.tabla.palette()
        for grupo in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
            paleta.setColor(grupo, QPalette.Highlight, QColor("#17392A"))
            paleta.setColor(grupo, QPalette.HighlightedText, QColor(estilo.TEXTO))
        self.tabla.setPalette(paleta)
        self.tabla.setAccessibleName("Sesiones. Pulsa Enter o haz doble clic para ver una entera")
        # Doble clic o Enter en una fila: se abre la sesión con la pantalla del resumen.
        self.tabla.activated.connect(lambda indice: self._ver(indice.row()))
        self.tabla.itemSelectionChanged.connect(self._seleccion_cambiada)
        self._elegida = -1  # fila elegida (la usa «Ver la sesión»)
        self.registros: list = []  # el registro de cada fila de la tabla
        self.vacio = etiqueta("Todavía no hay sesiones. ¡La primera te espera!", "subtitulo")
        self.pista = etiqueta("Haz doble clic en una sesión (o selecciónala y pulsa Enter) para verla "
                              "entera, como al terminarla.", "nota")

        # Cada asignatura va por separado: se puede ver solo una.
        self.filtro = QComboBox()
        self.filtro.setMinimumWidth(280)
        self.filtro.setAccessibleName("Asignatura")
        self.filtro.currentIndexChanged.connect(self._pintar)  # al cambiar, se vuelve a pintar (sin elegida)
        fila_filtro = QHBoxLayout()
        fila_filtro.addWidget(etiqueta("Asignatura:", None, ajustar=False))
        fila_filtro.addWidget(self.filtro)
        fila_filtro.addStretch()

        self.ver = boton("Ver la sesión", "primario", lambda: self._ver(self._elegida))
        self.ver.setEnabled(False)
        fila = QHBoxLayout()
        fila.addWidget(boton("Volver al zoo", None, lambda: ventana.ir("inicio")))
        fila.addStretch()
        fila.addWidget(self.ver)

        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 24, 28, 24)
        capa.setSpacing(16)
        capa.addWidget(etiqueta("Historial", "titulo"))
        capa.addLayout(fila_filtro)
        capa.addWidget(self.vacio)
        capa.addWidget(self.pista)
        capa.addWidget(self.tabla, 1)
        capa.addLayout(abajo)
        capa.addLayout(fila)

    def al_mostrar(self) -> None:
        # Solo las asignaturas que hay AHORA en el zoo (en su orden). Las sesiones de
        # asignaturas quitadas siguen guardadas, pero no se muestran.
        self.asignaturas = [r.asignatura for r in z.cargar(self.ventana.carpeta).recintos]
        asignaturas = self.asignaturas
        antes = self.filtro.currentData() or ""  # al volver de ver una sesión, el mismo filtro
        self.filtro.blockSignals(True)
        self.filtro.clear()
        self.filtro.addItem("Todas", "")
        for a in asignaturas:
            self.filtro.addItem(a, a)
        if antes in asignaturas:
            self.filtro.setCurrentIndex(asignaturas.index(antes) + 1)
        self.filtro.blockSignals(False)
        self._pintar()

    def _pintar(self) -> None:
        elegida = self.filtro.currentData() or ""
        historial = [r for r in cargar_historial(self.ventana.carpeta)
                     if r.asignatura == elegida or (not elegida and r.asignatura in self.asignaturas)]
        e = estadisticas(historial)
        for clave, cifra in self.cifras.items():
            valor = e[clave]
            cifra.setText("–" if valor is None else str(valor))
        self.grafica.set_datos(minutos_por_dia(historial))
        self.vacio.setVisible(not historial)
        self.pista.setVisible(bool(historial))
        self.tabla.setRowCount(0)
        self.registros = list(reversed(historial))
        self.ver.setEnabled(False)
        for r in self.registros:
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            fecha = datetime.fromisoformat(r.fecha).strftime("%d/%m/%Y %H:%M")
            valores = [
                fecha + ("  (prueba)" if r.modo_prueba else ""),
                r.asignatura or "—",
                ", ".join(r.temas),
                f"{round(r.estudiado_min)} min",
                f"{round(r.planificado_min)} min",
                f"{estilo.NOMBRE_CALIFICACION.get(r.calificacion, r.calificacion)} ({r.puntuacion})",
                f"{r.test_aciertos}/{r.test_total}" if r.test_total else "–",
                str(r.pausas_movil),
                str(r.pausas_ausente),
            ]
            for col, texto in enumerate(valores):
                item = QTableWidgetItem(texto)
                if col == 5:
                    item.setForeground(QColor(estilo.COLOR_CALIFICACION.get(r.calificacion, estilo.TEXTO)))
                self.tabla.setItem(fila, col, item)

    def _ver(self, fila: int) -> None:
        if 0 <= fila < len(self.registros):
            self.ventana.ver_sesion(self.registros[fila])

    def _seleccion_cambiada(self) -> None:
        filas = self.tabla.selectionModel().selectedRows()
        self._elegida = filas[0].row() if filas else -1
        self.ver.setEnabled(self._elegida >= 0)

    def mousePressEvent(self, evento):  # noqa: N802
        # Un clic en una zona vacía de la pantalla también quita la selección.
        self.tabla.clearSelection()
        self.ver.setEnabled(False)
        super().mousePressEvent(evento)

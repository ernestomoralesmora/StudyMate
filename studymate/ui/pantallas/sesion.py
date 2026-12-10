"""La sesión de estudio: tiempo del bloque, estado de la cámara y el compañero.

El tiempo del bloque solo avanza mientras estás estudiando (lo decide la
cámara). Si hay una duda, aparece una pregunta abajo: se responde con los
botones o con las teclas S y N. Si el móvil se mueve de su sitio, suena un aviso.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout,
                               QProgressBar, QVBoxLayout)

from studymate.vision.estados import Estado
from studymate.vision.observacion import SitioMovil

from .. import estilo
from ..camara_widget import CamaraWidget
from ..comun import Interruptor, Pagina, boton, etiqueta, minutos, pitar, preguntar, tarjeta
from ..companero import Companero


class PantallaSesion(Pagina):
    def __init__(self, ventana):
        super().__init__(ventana)
        self._banner_visible = False

        self.bloque = etiqueta("", "titulo")
        self.bloque.setTextFormat(Qt.PlainText)
        self.objetivo = etiqueta("", "subtitulo")
        self.objetivo.setTextFormat(Qt.PlainText)
        cabecera = QHBoxLayout()
        textos = QVBoxLayout()
        textos.addWidget(self.bloque)
        textos.addWidget(self.objetivo)
        self.pista = etiqueta("Puedes minimizar StudyMate: seguirá contando y verás una ventana "
                              "pequeña abajo a la derecha.", "nota")
        textos.addWidget(self.pista)
        cabecera.addLayout(textos, 1)
        cabecera.addWidget(boton("Terminar la sesión", "peligro", self._terminar), 0, Qt.AlignTop)

        # Columna principal: compañero, estado y tiempo.
        self.companero = Companero("concentrado", lado_minimo=150)
        self.estado = etiqueta("", "cifra")
        self.estado.setAlignment(Qt.AlignCenter)
        self.restante = etiqueta("00:00", "grande")
        self.restante.setAlignment(Qt.AlignCenter)
        self.progreso = QProgressBar()
        self.progreso.setRange(0, 1000)
        self.progreso.setTextVisible(False)
        self.progreso.setAccessibleName("Progreso del bloque")
        self.total = etiqueta("", "nota")
        self.total.setAlignment(Qt.AlignCenter)
        # Descanso que toca después (baja si se repiten las pausas en el bloque).
        self.descanso = etiqueta("", "nota", ajustar=True)
        self.descanso.setAlignment(Qt.AlignCenter)
        principal = tarjeta(self.companero, self.estado, etiqueta("QUEDA DE ESTE BLOQUE", "seccion"),
                            self.restante, self.progreso, self.total, self.descanso,
                            espacio=10, margen=24)

        # Columna de la cámara.
        self.camara = CamaraWidget(permitir_marcar=False)
        # Interruptor para verse o no (la detección sigue igual). También decide si la
        # ventana flotante enseña la cámara al minimizar.
        self.ver_camara = Interruptor(True, "Mostrar mi cámara")
        self.ver_camara.toggled.connect(self._cambiar_camara)
        titulo_ver = etiqueta("Mostrar mi cámara", "etiqueta_campo")
        titulo_ver.setBuddy(self.ver_camara)
        self.explica_ver = etiqueta("", "nota")
        textos_ver = QVBoxLayout()
        textos_ver.setSpacing(2)
        textos_ver.addWidget(titulo_ver)
        textos_ver.addWidget(self.explica_ver)
        self.fila_ver = QFrame()
        self.fila_ver.setObjectName("fila_interruptor")
        self.fila_ver.setCursor(Qt.PointingHandCursor)
        self.fila_ver.mousePressEvent = lambda _e: self.ver_camara.toggle()
        fila = QHBoxLayout(self.fila_ver)
        fila.setContentsMargins(14, 10, 14, 10)
        fila.setSpacing(12)
        fila.addWidget(etiqueta("📷", "icono_fila"))
        fila.addLayout(textos_ver, 1)
        fila.addWidget(self.ver_camara, 0, Qt.AlignVCenter)
        self._explicar_camara(True)
        self.sitio = etiqueta("", "nota")
        self.guardado = boton("He guardado el móvil", None, self._movil_guardado)
        self.guardado.setToolTip("Si lo has guardado (mochila, otra habitación…), deja de vigilarse su sitio.")
        self.guardado.hide()
        self._sitio_anterior = None
        lateral = tarjeta(etiqueta("CÁMARA", "seccion"), self.camara, self.fila_ver, self.sitio, self.guardado,
                          etiqueta("Las imágenes se analizan en tu ordenador y no se guardan.", "nota"))

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(16)
        cuerpo.addWidget(principal, 3)
        cuerpo.addWidget(lateral, 2)

        # Pregunta cuando hay una duda.
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        self.pregunta = etiqueta("", "cifra", ajustar=True)
        self.si = boton("Sí, sigo estudiando  (S)", "primario", lambda: self._responder(True))
        self.no = boton("No  (N)", None, lambda: self._responder(False))
        fila = QHBoxLayout(self.banner)
        fila.setContentsMargins(20, 14, 20, 14)
        fila.addWidget(self.pregunta, 1)
        fila.addWidget(self.si)
        fila.addWidget(self.no)
        self.banner.hide()

        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 24, 28, 24)
        capa.setSpacing(16)
        capa.addLayout(cabecera)
        capa.addLayout(cuerpo, 1)
        capa.addWidget(self.banner)

    def al_mostrar(self) -> None:
        c = self.ventana.controlador
        b = c.bloque
        self.bloque.setText(f"Bloque {c.indice + 1} de {c.numero_bloques} · {b.tema}")
        self.objetivo.setText(f"Objetivo: {b.objetivo}")
        self.banner.hide()
        self._banner_visible = False
        self._estado_anterior = None
        # Se recuerda lo elegido en la sesión anterior (mientras la app está abierta).
        self.ver_camara.setChecked(self.ventana.mostrar_camara)
        self.setFocus()

    def _mostrar_descanso(self, c) -> None:
        if c.es_ultimo_bloque or c.bloque.minutos_descanso <= 0:
            self.descanso.setText("")
            return
        texto = f"Descanso después: {c.minutos_descanso} min"
        if c.descanso_quitado_min:
            texto += (f" (te he quitado {c.descanso_quitado_min} por parar "
                      f"{c.pausas_bloque} veces en este bloque)")
            self.descanso.setStyleSheet(f"color: {estilo.MOVIL};")
        elif c.pausas_bloque == 0:
            texto += " (+1 de premio si no paras en todo el bloque)"
            self.descanso.setStyleSheet(f"color: {estilo.ACENTO};")
        else:
            texto += ". Si vuelves a parar en este bloque, se acorta."
            self.descanso.setStyleSheet("")
        self.descanso.setText(texto)

    def _cambiar_camara(self, ver: bool) -> None:
        self.ventana.mostrar_camara = ver
        self.camara.set_oculta(not ver)
        self._explicar_camara(ver)
        self.setFocus()  # para que sigan funcionando las teclas S y N

    def _explicar_camara(self, ver: bool) -> None:
        self.explica_ver.setText("También en la ventana pequeña al minimizar." if ver
                                 else "No te ves, ni aquí ni al minimizar. Se sigue vigilando.")

    def con_instantanea(self, inst) -> None:
        if inst is None:
            return
        c = self.ventana.controlador
        estado = inst.estado.value
        color = estilo.COLOR_ESTADO[estado]
        self.estado.setText(estilo.NOMBRE_ESTADO[estado])
        self.estado.setStyleSheet(f"color: {color};")
        self.companero.set_estado(estado)
        self.restante.setText(minutos(c.restante_bloque_s))
        self.restante.setStyleSheet(f"color: {estilo.TEXTO if estado == 'ESTUDIANDO' else estilo.TEXTO_2};")
        self.progreso.setValue(int(1000 * c.progreso_bloque))
        pausa = "  ·  el tiempo está parado" if c.parado else ""
        self.total.setText(f"Estudiado hoy: {minutos(c.estudiado_s)}{pausa}")
        # Pitido al pasar a «Usando el móvil» o «Ausente»: StudyMate te ha visto.
        if (inst.estado in (Estado.USANDO_MOVIL, Estado.AUSENTE)
                and inst.estado != self._estado_anterior and c.ha_empezado):
            pitar(660 if inst.estado == Estado.AUSENTE else 880)
        self._estado_anterior = inst.estado
        self._mostrar_descanso(c)

        if self.ver_camara.isChecked():
            self.camara.set_frame(inst.frame)
        self.camara.set_borde(color)
        recuadro = self.ventana.motor.recuadro_zona if self.ventana.motor else None
        sitio = inst.sitio_movil
        if sitio == SitioMovil.EN_SU_SITIO and recuadro:
            self.camara.set_sitio(recuadro, estilo.ACENTO, "móvil en su sitio")
            self.sitio.setText("📱 Tu móvil está en su sitio.")
        elif sitio == SitioMovil.POSIBLE_USO and recuadro:
            self.camara.set_sitio(recuadro, estilo.DUDOSO, "¿y el móvil?")
            self.sitio.setText("📱 Tu móvil no está en su zona. Si lo dejas otra vez, no pasa nada.")
        elif sitio in (SitioMovil.FUERA, SitioMovil.DESAPARECIDO) and recuadro:
            self.camara.set_sitio(recuadro, estilo.MOVIL, "¡no está!")
            self.sitio.setText("📱 Tu móvil no está en su zona: el tiempo se para hasta que lo dejes.")
        else:
            self.camara.set_sitio(None)
            self.sitio.setText("Se vigila el móvil en tus manos." if sitio != SitioMovil.SIN_USAR
                               else "")

        self.guardado.setVisible(sitio in (SitioMovil.POSIBLE_USO, SitioMovil.FUERA, SitioMovil.DESAPARECIDO))
        self._sitio_anterior = sitio
        duda = inst.estado == Estado.DUDOSO and inst.esperando_confirmacion
        if duda and not self._banner_visible:
            if sitio in (SitioMovil.FUERA, SitioMovil.DESAPARECIDO):
                self.pregunta.setText("Tu móvil no está en su zona. ¿Sigues estudiando?")
                pitar()  # la alarma
            else:
                self.pregunta.setText("No te veo bien. ¿Sigues estudiando?")
            self.banner.show()
            self.si.setFocus()
        elif not duda and self._banner_visible:
            self.banner.hide()
            self.setFocus()
        self._banner_visible = duda

    def _movil_guardado(self) -> None:
        if self.ventana.motor:
            self.ventana.motor.movil_guardado()
        self.guardado.hide()
        self.setFocus()

    def _responder(self, estudiando: bool) -> None:
        self.ventana.responder_duda(estudiando)
        self.banner.hide()
        self._banner_visible = False
        self.setFocus()

    def _terminar(self) -> None:
        if preguntar(self, "Terminar la sesión",
                     "¿Seguro que quieres terminar ya? La sesión se calificará con lo que llevas.",
                     si="Sí, terminar", no="No, seguir estudiando"):
            self.ventana.terminar_sesion()

    def keyPressEvent(self, evento):
        if self._banner_visible and evento.key() == Qt.Key_S:
            self._responder(True)
        elif self._banner_visible and evento.key() == Qt.Key_N:
            self._responder(False)
        else:
            super().keyPressEvent(evento)

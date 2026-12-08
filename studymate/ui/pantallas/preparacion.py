"""Preparación: la cámara enseña el sitio de estudio y se marca el móvil.

No hay cuenta atrás: la sesión empieza cuando el estudiante pulsa «Empezar».
Idea de Ramón Hervás y Laura Villa: el móvil se deja a la vista y, si desaparece de ese
sitio durante la sesión, salta un aviso. El tiempo todavía no cuenta.
"""

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout

from studymate.vision.observacion import SitioMovil
from studymate.vision.preparacion import Preparacion

from .. import estilo
from ..camara_widget import CamaraWidget
from ..comun import Pagina, boton, etiqueta, tarjeta


class PantallaPreparacion(Pagina):
    def __init__(self, ventana):
        super().__init__(ventana)
        self.preparacion: Preparacion | None = None
        self._ultimo_frame = None

        self.camara = CamaraWidget(permitir_marcar=True)
        self.camara.movil_marcado.connect(self._marcar)
        self.instrucciones = etiqueta("")
        self.estado_movil = etiqueta("", "nota")
        self.empezar = boton("Empezar la sesión  (Enter)", "primario", self._empezar)
        self.empezar.setEnabled(False)

        lateral = QVBoxLayout()
        lateral.setSpacing(16)
        lateral.addWidget(tarjeta(etiqueta("QUÉ HACER", "seccion"), self.instrucciones, self.estado_movil))
        lateral.addWidget(tarjeta(etiqueta("SIN PRISA", "seccion"),
                                  etiqueta("El tiempo de estudio aún no cuenta. Empieza cuando "
                                           "lo tengas todo listo.", "nota")))
        lateral.addStretch()
        lateral.addWidget(self.empezar)
        lateral.addWidget(boton("Cancelar", None, ventana.cancelar_sesion))

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(16)
        cuerpo.addWidget(self.camara, 3)
        cuerpo.addLayout(lateral, 1)

        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 24, 28, 24)
        capa.setSpacing(14)
        capa.addWidget(etiqueta("Prepara tu sitio de estudio", "titulo"))
        capa.addWidget(etiqueta("Comprueba que la cámara te ve bien y pulsa «Empezar la sesión» "
                                "cuando estés listo.", "subtitulo"))
        capa.addLayout(cuerpo, 1)

    def al_mostrar(self) -> None:
        self.preparacion = None
        self._ultimo_frame = None
        a_la_vista = self.ventana.perfil.movil_a_la_vista
        self.camara.permitir_marcar = a_la_vista
        self.camara.set_sitio(None)
        self.camara.set_mensaje("Abriendo la cámara y cargando los modelos…")
        self.empezar.setEnabled(False)
        if a_la_vista:
            self.instrucciones.setText(
                "1. Siéntate como vas a estudiar.\n"
                "2. Deja el móvil en su zona: mejor de pie en un soporte, de cara a la "
                "cámara; si no, tumbado en la mesa, donde la cámara lo vea.\n"
                "3. Espera a que ponga «Móvil en su zona». Si tarda, rodéalo con el ratón.\n"
                "4. Cuando estés listo, pulsa «Empezar la sesión».")
        else:
            self.instrucciones.setText(
                "Siéntate como vas a estudiar y comprueba que se te ve la cara. "
                "Cuando estés listo, pulsa «Empezar la sesión».")
        self.estado_movil.setText("")
        self.setFocus()

    def con_instantanea(self, inst) -> None:
        """La ventana le pasa el último análisis de la cámara (unas 20 veces por segundo)."""
        if inst is None:
            return
        ahora = time.monotonic()
        if self.preparacion is None:  # se puede empezar cuando la cámara ya funciona
            self.preparacion = Preparacion(inicio=ahora)
            self.empezar.setEnabled(True)
            self.empezar.setFocus()
        self._ultimo_frame = inst.frame
        self.camara.set_frame(inst.frame)

        if self.ventana.perfil.movil_a_la_vista:
            recuadro = self.ventana.motor.recuadro_zona if self.ventana.motor else None
            if inst.sitio_movil == SitioMovil.EN_SU_SITIO and recuadro:
                self.camara.set_sitio(recuadro, estilo.ACENTO, "móvil en su zona")
                self.estado_movil.setText("✓ Móvil en su zona. ¡Listo para empezar! "
                                          "(Si el recuadro no está bien, vuelve a marcarlo.)")
            elif inst.sitio_movil != SitioMovil.BUSCANDO and recuadro:
                self.camara.set_sitio(recuadro, estilo.DUDOSO, "zona vacía")
                self.estado_movil.setText("No veo el móvil en su zona. Déjalo ahí o vuelve a "
                                          "marcar la zona con el ratón.")
            else:
                self.camara.set_sitio(None)
                self.estado_movil.setText("Buscando el móvil… Si tarda (sobre todo tumbado), "
                                          "rodéalo con el ratón.")
        if not inst.observacion.hay_cara:
            self.camara.set_borde(estilo.DUDOSO)
        else:
            self.camara.set_borde(None)

        if self.preparacion.debe_empezar(ahora):
            self._empezar()

    def _marcar(self, recuadro) -> None:
        if self.preparacion is None or self._ultimo_frame is None:
            return
        if self.preparacion.marcar_movil(*recuadro):
            self.ventana.motor.marcar_movil(self._ultimo_frame, self.preparacion.movil_marcado)

    def _empezar(self) -> None:
        if self.preparacion is None or self.preparacion.empezada:
            return
        self.preparacion.empezar()
        self.ventana.empezar_sesion()

    def keyPressEvent(self, evento):
        if evento.key() in (Qt.Key_Return, Qt.Key_Enter) and self.empezar.isEnabled():
            self._empezar()
        else:
            super().keyPressEvent(evento)

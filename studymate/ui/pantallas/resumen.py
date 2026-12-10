"""Resumen al terminar: nota de la sesión, autocrítica y cómo queda el recinto del zoo (RF18)."""

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from studymate.gamificacion import calificacion as pc
from studymate.gamificacion import zoo as z
from studymate.sesion.historial import RegistroSesion

from .. import estilo
from ..comun import Pagina, boton, etiqueta, minutos, tarjeta
from ..companero import Companero
from ..zoo_widget import RecintoWidget


def _lista(lineas: list[str]) -> str:
    return "\n".join(f"•  {l}" for l in lineas)


class PantallaResumen(Pagina):
    def __init__(self, ventana):
        super().__init__(ventana)
        self.companero = Companero("feliz", lado_minimo=96)
        self.companero.setFixedSize(96, 96)
        self.titulo = etiqueta("Sesión terminada", "titulo")
        self.nota = etiqueta("", "cifra", ajustar=True)
        cabecera = QHBoxLayout()
        cabecera.addWidget(self.companero)
        textos = QVBoxLayout()
        textos.addWidget(self.titulo)
        textos.addWidget(self.nota)
        cabecera.addLayout(textos, 1)

        self.cifras = {}
        rejilla = QGridLayout()
        rejilla.setHorizontalSpacing(18)
        rejilla.setVerticalSpacing(2)
        for i, (clave, texto) in enumerate([
                ("estudiado", "estudiado de verdad"), ("plan", "estudio previsto"),
                ("aprovechado", "aprovechado"), ("perdido", "en pausas"),
                ("bloques", "bloques completos"), ("test", "aciertos en tests"),
                ("movil", "veces con el móvil"), ("ausente", "ausencias")]):
            cifra = etiqueta("–", "cifra")
            self.cifras[clave] = cifra
            fila = (i // 4) * 3
            rejilla.addWidget(cifra, fila, i % 4)
            rejilla.addWidget(etiqueta(texto, "nota"), fila + 1, i % 4)
            if i < 4:
                rejilla.setRowMinimumHeight(fila + 2, 14)
        self.tu_tiempo = etiqueta("", "nota")
        self.desglose = etiqueta("")
        self.bien = etiqueta("")
        self.mejorar = etiqueta("")
        autocritica = tarjeta(etiqueta("CÓMO HA IDO", "seccion"), rejilla, self.tu_tiempo,
                              etiqueta("DE DÓNDE SALE LA NOTA", "seccion"), self.desglose,
                              etiqueta("QUÉ HA IDO BIEN", "seccion"), self.bien,
                              etiqueta("QUÉ PUEDO MEJORAR", "seccion"), self.mejorar)

        self.titulo_recinto = etiqueta("TU ZOO", "seccion")
        self.recinto = RecintoWidget(z.Recinto("—", "pez"))
        self.recinto.setMinimumSize(420, 236)
        self.cambios = etiqueta("")
        caja_recinto = tarjeta(self.titulo_recinto, self.recinto, self.cambios)

        contenido = QWidget()
        cuerpo = QHBoxLayout(contenido)
        cuerpo.setContentsMargins(0, 0, 8, 0)
        cuerpo.setSpacing(16)
        cuerpo.addWidget(autocritica, 1, Qt.AlignTop)   # arriba, sin estirarse
        cuerpo.addWidget(caja_recinto, 1, Qt.AlignTop)
        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setWidget(contenido)

        self.volver = boton("Volver al zoo", "primario", self._volver)
        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(self.volver)

        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 24, 28, 24)
        capa.setSpacing(16)
        capa.addLayout(cabecera)
        capa.addWidget(desplazable, 1)
        capa.addLayout(fila)

    def mostrar(self, r: RegistroSesion, recinto: z.Recinto | None, cuenta: bool = True,
                desde_historial: bool = False) -> None:
        """Pinta el resumen de una sesión a partir de su registro (el mismo que se guarda
        en el historial), así se ve igual al acabar y al consultarla después."""
        self._desde_historial = desde_historial
        self.volver.setText("Volver al historial" if desde_historial else "Volver al zoo")
        cal = r.calificacion
        if not cuenta or cal not in estilo.NOMBRE_CALIFICACION:
            self.nota.setText("Sesión demasiado corta: no tiene nota")
            self.nota.setStyleSheet(f"color: {estilo.TEXTO_2};")
            self.companero.set_expresion("neutro")
        else:
            self.nota.setText(f"Sesión {estilo.NOMBRE_CALIFICACION[cal].lower()} · {r.puntuacion}/100")
            self.nota.setStyleSheet(f"color: {estilo.COLOR_CALIFICACION[cal]};")
            self.companero.set_expresion({"muy_buena": "feliz", "regular": "concentrado",
                                          "mala": "triste"}[cal])
        if desde_historial:
            fecha = datetime.fromisoformat(r.fecha).strftime("%d/%m/%Y a las %H:%M")
            self.titulo.setText(f"{r.asignatura or 'Sesión'} · {fecha}")
        else:
            self.titulo.setText("Sesión terminada antes de tiempo" if r.terminada_antes else "¡Sesión terminada!")

        estudiado, previsto = r.estudiado_min * 60, r.planificado_min * 60
        self.cifras["estudiado"].setText(minutos(estudiado))
        self.cifras["plan"].setText(minutos(previsto))
        parado = (r.perdido_min or 0) * 60 if r.tiempo_parado else 0
        total = previsto + parado
        aprovechado = (r.puntuacion if r.tiempo_parado and cuenta
                       else round(100 * min(1, estudiado / total)) if total else 0)
        self.cifras["aprovechado"].setText(f"{aprovechado} %")
        self.cifras["perdido"].setText("–" if r.perdido_min is None else minutos(r.perdido_min * 60))
        self.cifras["bloques"].setText(f"{r.bloques_completados}/{r.bloques_totales}")
        self.cifras["test"].setText(f"{r.test_aciertos}/{r.test_total}" if r.test_total else "–")
        self.cifras["movil"].setText(str(r.pausas_movil))
        self.cifras["ausente"].setText(str(r.pausas_ausente))

        partes = [f"{round(r.planificado_min)} min de estudio"]
        if r.descanso_min:
            partes.append(f"{r.descanso_min} de descanso")
        inicio = (f"Tenías {r.tiempo_disponible_min} min" if r.tiempo_disponible_min
                  else "El plan tenía")
        self.tu_tiempo.setText(
            f"{inicio}: {' y '.join(partes)}{' (los tests van aparte)' if r.con_test else ''}. "
            + ("Al coger el móvil o ausentarte, el tiempo se para y la sesión se alarga."
               if r.tiempo_parado else
               "Al coger el móvil o ausentarte, el tiempo seguía corriendo, pero no contaba como estudiado.")
            + (f" Por repetir pausas en un mismo bloque, se te quitaron {r.descanso_quitado_min} min "
               "de descanso." if r.descanso_quitado_min else "")
            + (f" Por estudiar bloques enteros sin parar, ganaste {r.descanso_ganado_min} min de "
               "descanso." if r.descanso_ganado_min else ""))

        bien, mejorar, desglose = r.bien, r.mejorar, r.desglose
        if not (bien or mejorar or desglose):  # sesión guardada antes de que se guardara todo
            calculo = pc.calificar(pc.ResumenSesion(previsto, estudiado, parado, r.pausas_movil,
                                                    r.pausas_ausente, r.test_aciertos, r.test_total))
            bien, mejorar = calculo.bien, calculo.mejorar
        if desglose and cuenta:
            self.desglose.setText(_lista(desglose) + f"\n\nMuy buena desde {pc.UMBRAL_MUY_BUENA}; mala por "
                                  f"debajo de {pc.UMBRAL_MALA}.")
        elif not cuenta:
            self.desglose.setText(f"Hace falta estudiar al menos {pc.MIN_ESTUDIO_PARA_CONTAR_S // 60} "
                                  "min para que la sesión tenga nota.")
        else:
            self.desglose.setText("Esta sesión es anterior a que se guardara el detalle de la nota.")
        self.bien.setText(_lista(bien) if bien else "—")
        self.mejorar.setText(_lista(mejorar) if mejorar else "¡Nada! Sigue así.")

        cambios = r.cambios
        if recinto is not None:
            self.recinto.show()
            self.recinto.set_recinto(recinto)
            momento = " AL ACABAR" if desde_historial else ""
            self.titulo_recinto.setText(f"RECINTO DE {recinto.asignatura.upper()}{momento} · {recinto.salud} %")
            racha = f"Racha: {r.racha}." if r.racha else ""
            texto = _lista(cambios) if cambios else ""
            self.cambios.setText(texto + ("\n\n" + racha if racha and texto else racha))
        else:
            self.recinto.hide()
            self.titulo_recinto.setText("TU ZOO")
            self.cambios.setText(_lista(cambios) if cambios else "")
        self.volver.setFocus()

    def mostrar_del_historial(self, r: RegistroSesion) -> None:
        """La misma pantalla, para una sesión guardada. El recinto se dibuja como quedó al
        acabarla; en las sesiones antiguas (sin ese dato) no se muestra."""
        recinto = None
        if r.especie in z.ANIMALES and r.animales is not None:
            recinto = z.Recinto(r.asignatura, r.especie, animales=r.animales)
        self.mostrar(r, recinto, cuenta=r.calificacion != "corta", desde_historial=True)

    def _volver(self) -> None:
        self.ventana.ir("historial" if getattr(self, "_desde_historial", False) else "inicio")

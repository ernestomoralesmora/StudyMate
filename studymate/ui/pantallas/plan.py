"""El plan de la sesión (RF7-RF9): se genera con el asistente y se revisa antes de empezar.

Si no convence, el estudiante puede:
- pedir OTRO plan al asistente, diciendo (si quiere) qué cambiar: «bloques más cortos»,
  «empieza por el tema 3»…;
- editarlo manualmente: los minutos de estudio y de descanso de cada bloque y el orden de los
  bloques. La aplicación comprueba que quepa en el tiempo disponible y que ningún bloque
  pase de lo que aguanta concentrado;
- o volver al cuestionario y cambiar sus respuestas.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from studymate.llm.plan import (MAX_DESCANSO, MIN_DESCANSO, MIN_ESTUDIO, Bloque, Plan, ajustar_plan,
                                duracion_maxima_bloque)

from ..comun import Pagina, SelectorMinutos, boton, etiqueta, tarjeta
from ..companero import Companero


def _opciones(minimo: int, maximo: int, paso: int = 5) -> list[int]:
    opciones = sorted({minimo, maximo, *range(paso * ((minimo + paso - 1) // paso), maximo + 1, paso)})
    return [o for o in opciones if minimo <= o <= maximo]


class PantallaPlan(Pagina):
    def __init__(self, ventana):
        super().__init__(ventana)
        self.plan: Plan | None = None
        self.editando = False
        self.companero = Companero("pregunta", lado_minimo=64)
        self.companero.setFixedSize(64, 64)
        self.titulo = etiqueta("Preparando tu plan…", "titulo")
        self.subtitulo = etiqueta("El asistente está repartiendo los temas en bloques.", "subtitulo")
        cabecera = QHBoxLayout()
        cabecera.addWidget(self.companero)
        textos = QVBoxLayout()
        textos.addWidget(self.titulo)
        textos.addWidget(self.subtitulo)
        cabecera.addLayout(textos, 1)

        self.contenido = QWidget()
        self.capa_contenido = QVBoxLayout(self.contenido)
        self.capa_contenido.setContentsMargins(0, 0, 8, 0)
        self.capa_contenido.setSpacing(12)
        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setWidget(self.contenido)

        botones = QHBoxLayout()
        self.volver = boton("Cambiar mis respuestas", None, lambda: ventana.ir("cuestionario"))
        self.ajustar = boton("Editar manualmente", None, self._cambiar_modo)
        botones.addWidget(self.volver)
        botones.addWidget(self.ajustar)
        botones.addStretch()
        self.empezar = boton("Preparar mi sitio y empezar", "primario", ventana.empezar_preparacion)
        botones.addWidget(self.empezar)

        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 24, 28, 24)
        capa.setSpacing(16)
        capa.addLayout(cabecera)
        capa.addWidget(desplazable, 1)
        capa.addLayout(botones)

    def _vaciar(self) -> None:
        while self.capa_contenido.count():
            item = self.capa_contenido.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def cargando(self, otro: bool = False) -> None:
        self._vaciar()
        self.editando = False
        self.companero.set_expresion("pregunta")
        self.titulo.setText("Preparando otro plan…" if otro else "Preparando tu plan…")
        self.subtitulo.setText("El asistente está repartiendo los temas en bloques. Tarda unos segundos.")
        for b in (self.empezar, self.ajustar, self.volver):
            b.setEnabled(False)

    # --- Ver el plan ---------------------------------------------------------------------
    def mostrar(self, plan: Plan) -> None:
        self.plan = plan
        self.editando = False
        self._vaciar()
        self.companero.set_expresion("feliz")
        self.titulo.setText("Tu plan para hoy")
        origen = {"llm": "Plan del asistente", "basico": "Plan básico (sin asistente)",
                  "manual": "Plan ajustado por ti"}.get(plan.origen, "Plan")
        self.subtitulo.setText(f"{origen} · {plan.total} min en total")
        for aviso in plan.avisos:
            self.capa_contenido.addWidget(etiqueta(f"⚠  {aviso}", "aviso"))
        for nota in plan.notas:  # información, no un problema
            self.capa_contenido.addWidget(etiqueta(f"ℹ  {nota}", "nota"))
        perfil = getattr(self.ventana, "perfil", None)
        for i, b in enumerate(plan.bloques, start=1):
            partes = [f"{b.minutos_estudio} min de estudio"]
            if perfil is not None and perfil.con_test:
                partes.append(f"test de {perfil.preguntas_test} preguntas (aparte)")
            if b.minutos_descanso and i < len(plan.bloques):
                partes.append(f"{b.minutos_descanso} min de descanso")
            nombre = etiqueta(f"Bloque {i} · {b.tema}", "cifra", ajustar=True)
            nombre.setTextFormat(Qt.PlainText)
            objetivo = etiqueta(b.objetivo)
            objetivo.setTextFormat(Qt.PlainText)
            self.capa_contenido.addWidget(tarjeta(nombre, objetivo, etiqueta("  ·  ".join(partes), "nota"),
                                                  espacio=6, margen=16))
        if plan.justificacion:
            porque = etiqueta(plan.justificacion, "nota")
            porque.setTextFormat(Qt.PlainText)
            self.capa_contenido.addWidget(tarjeta(etiqueta("POR QUÉ ESTE PLAN", "seccion"), porque))
        self.capa_contenido.addWidget(self._tarjeta_otro_plan())
        self.capa_contenido.addStretch()
        self.ajustar.setText("Editar manualmente")
        for b in (self.empezar, self.ajustar, self.volver):
            b.setEnabled(True)
        self.empezar.setFocus()

    def _tarjeta_otro_plan(self):
        self.peticion = QLineEdit()
        self.peticion.setPlaceholderText("Opcional: qué cambiarías (p. ej., «bloques más cortos» o "
                                         "«empieza por el tema 3»)")
        self.peticion.setMaxLength(300)
        self.peticion.returnPressed.connect(self._pedir_otro)
        pedir = boton("Pedir otro plan", None, self._pedir_otro)
        fila = QHBoxLayout()
        fila.setSpacing(10)
        fila.addWidget(self.peticion, 1)
        fila.addWidget(pedir)
        return tarjeta(etiqueta("¿NO TE CONVENCE?", "seccion"),
                       etiqueta("Pide otro plan al asistente y, si quieres, dile qué cambiar. También "
                                "puedes cambiar tú los minutos con «Editar manualmente».", "nota"),
                       fila, espacio=8, margen=16)

    def _pedir_otro(self) -> None:
        self.ventana.rehacer_plan(self.peticion.text().strip())

    # --- Editar manualmente ------------------------------------------------------------------
    def _cambiar_modo(self) -> None:
        if self.plan is None:
            return
        if not self.editando:
            self._borrador = [Bloque(**vars(b)) for b in self.plan.bloques]
            self._editar()
            return
        # «Guardar cambios»: se aplica si cumple los límites
        nuevo = Plan(self._borrador, self.plan.justificacion, origen="manual",
                     notas=[n for n in self.plan.notas if not n.startswith("Hecho a partir")])
        errores = ajustar_plan(nuevo, self.ventana.perfil)
        if errores:
            self.error_ajuste.setText("  ".join(errores))
            return
        self.ventana.plan_ajustado(nuevo)

    def _editar(self) -> None:
        self.editando = True
        self._vaciar()
        self.companero.set_expresion("concentrado")
        self.titulo.setText("Edita tu plan")
        perfil = self.ventana.perfil
        maximo = duracion_maxima_bloque(perfil)
        self.subtitulo.setText(f"Cambia los minutos o el orden de los bloques. Cada bloque, de "
                               f"{MIN_ESTUDIO} a {maximo} min (lo que aguantas concentrado).")
        n = len(self._borrador)
        for i, b in enumerate(self._borrador):
            nombre = etiqueta(f"Bloque {i + 1} · {b.tema}", "etiqueta_campo", ajustar=True)
            nombre.setMinimumHeight(nombre.sizeHint().height())
            nombre.setTextFormat(Qt.PlainText)
            estudio = SelectorMinutos(_opciones(MIN_ESTUDIO, maximo), MIN_ESTUDIO, maximo)
            estudio.setValue(b.minutos_estudio)
            estudio.setAccessibleName(f"Minutos de estudio del bloque {i + 1}")
            estudio.setMinimumWidth(130)  # que no se corte el número
            estudio.currentTextChanged.connect(lambda _t, i=i, s=estudio: self._cambio(i, "estudio", s))
            fila = QHBoxLayout()
            fila.setSpacing(10)
            fila.setContentsMargins(0, 4, 0, 0)
            fila.addWidget(etiqueta("Estudio:", None, ajustar=False))
            fila.addWidget(estudio)
            if i < n - 1:
                descanso = SelectorMinutos(_opciones(MIN_DESCANSO, MAX_DESCANSO), MIN_DESCANSO, MAX_DESCANSO)
                descanso.setValue(max(MIN_DESCANSO, b.minutos_descanso))
                descanso.setAccessibleName(f"Minutos de descanso después del bloque {i + 1}")
                descanso.setMinimumWidth(130)
                descanso.currentTextChanged.connect(lambda _t, i=i, s=descanso: self._cambio(i, "descanso", s))
                fila.addSpacing(16)
                fila.addWidget(etiqueta("Descanso después:", None, ajustar=False))
                fila.addWidget(descanso)
            fila.addStretch()
            subir = boton("↑ Subir", None, lambda _=False, i=i: self._mover(i, -1))
            bajar = boton("↓ Bajar", None, lambda _=False, i=i: self._mover(i, 1))
            for b_ in (subir, bajar):
                b_.setMinimumWidth(110)
            subir.setEnabled(i > 0)
            bajar.setEnabled(i < n - 1)
            fila.addWidget(subir)
            fila.addWidget(bajar)
            self.capa_contenido.addWidget(tarjeta(nombre, fila, espacio=10, margen=18))
        self.total = etiqueta("", "etiqueta_campo")
        self.error_ajuste = etiqueta("", "error")
        self.capa_contenido.addWidget(self.total)
        self.capa_contenido.addWidget(self.error_ajuste)
        self.capa_contenido.addStretch()
        self.ajustar.setText("Guardar cambios")
        self.empezar.setEnabled(False)  # primero «Guardar cambios», para comprobar el plan
        self._recalcular()

    def _cambio(self, i: int, que: str, selector) -> None:
        if que == "estudio":
            self._borrador[i].minutos_estudio = selector.value()
        else:
            self._borrador[i].minutos_descanso = selector.value()
        self._recalcular()

    def _mover(self, i: int, paso: int) -> None:
        j = i + paso
        if not 0 <= j < len(self._borrador):
            return
        b = self._borrador
        # los descansos se quedan en su sitio (entre bloques); se mueve el contenido
        di, dj = b[i].minutos_descanso, b[j].minutos_descanso
        b[i], b[j] = b[j], b[i]
        b[i].minutos_descanso, b[j].minutos_descanso = di, dj
        self._editar()

    def _recalcular(self) -> None:
        perfil = self.ventana.perfil
        n = len(self._borrador)
        estudio = sum(b.minutos_estudio for b in self._borrador)
        descansos = sum(b.minutos_descanso for b in self._borrador[:n - 1])
        total = estudio + descansos
        cabe = total <= perfil.tiempo_disponible_min
        self.total.setText(f"Total: {total} de {perfil.tiempo_disponible_min} min  ·  {estudio} de estudio"
                           f" y {descansos} de descanso")
        self.error_ajuste.setText("" if cabe else
                                  f"Te pasas {total - perfil.tiempo_disponible_min} min de tu tiempo: "
                                  "quita minutos a algún bloque o descanso.")
        self.ajustar.setEnabled(cabe)

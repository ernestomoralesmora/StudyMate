"""Ventana principal de StudyMate: une las pantallas y lleva la sesión.

Recorrido:  acceso (usuario y contraseña) → la primera vez, crear el zoo →
            zoo → elegir el animal de la asignatura → cuestionario de esa asignatura →
            plan → preparación (30 s) → [estudio → test → descanso] × bloques →
            resumen → zoo   (y el historial desde el zoo).

Cada usuario tiene su carpeta de datos (data/usuarios/<usuario>/) y, dentro de su
zoo, cada asignatura guarda sus temas, sus sesiones y su avance por separado.

La cámara la lleva MotorDeteccion en su propio hilo; la ventana solo lee su
último resultado unas 20 veces por segundo (no espera nunca a la detección).
Las llamadas al asistente (plan y preguntas) van también en segundo plano.
"""

import time
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QStackedWidget

from studymate import usuarios as us
from studymate.gamificacion import calificacion as pc
from studymate.gamificacion import zoo as z
from studymate.llm.apuntes import limite_test, para_plan, para_test, seleccionar
from studymate.llm.cliente_groq import consultar_groq
from studymate.llm.cuestionario import PerfilSesion
from studymate.llm.plan import Plan, _mismo_plan, generar_plan, plan_basico, preguntas_por_test
from studymate.llm.preguntas import NUM_PREGUNTAS, generar_preguntas
from studymate.sesion.controlador import ControladorSesion, Fase
from studymate.sesion.historial import RegistroSesion, guardar_registro
from studymate.vision import config, modelos
from studymate.vision.estados import Estado
from studymate.vision.motor import MotorDeteccion
from studymate.vision.observacion import SitioMovil

from . import estilo
from .comun import Trabajo, minutos
from .mini_ventana import MiniVentana
from .visibilidad import tapada
from .pantallas.acceso import PantallaAcceso
from .pantallas.bienvenida import PantallaBienvenida
from .pantallas.cuestionario import PantallaCuestionario
from .pantallas.elegir import PantallaElegir
from .pantallas.descanso import PantallaDescanso
from .pantallas.historial import PantallaHistorial
from .pantallas.inicio import PantallaInicio
from .pantallas.plan import PantallaPlan
from .pantallas.preparar_test import PantallaPrepararTest
from .selector_apuntes import nombre_tema
from .pantallas.preparacion import PantallaPreparacion
from .pantallas.resumen import PantallaResumen
from .pantallas.sesion import PantallaSesion
from .pantallas.test import PantallaTest



def modelo_movil() -> str:
    """YOLO26s si está descargado (detecta mejor), si no el de config.py."""
    if (Path(modelos.CARPETA) / modelos.MODELOS["yolo_s"][0]).exists():
        return "yolo_s"
    return config.MODELO_OBJETOS


class VentanaPrincipal(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("StudyMate")
        self.usuario: us.Usuario | None = None
        self.carpeta = None           # carpeta de datos del usuario que ha entrado
        self.asignatura = ""          # asignatura de la sesión (la del animal elegido)
        self.perfil: PerfilSesion | None = None
        self.test_libre = False       # True: test directo, sin sesión de estudio
        self.cambios_tests: list[str] = []  # lo que han cambiado en el zoo los tests de la sesión
        self.apuntes = ""
        self.plan: Plan | None = None
        self.motor: MotorDeteccion | None = None
        self.controlador: ControladorSesion | None = None
        # (asignatura, resultado) de la última sesión, para el panel principal.
        self._preguntas: dict[int, tuple[str, object]] = {}
        self._trabajos: list[Trabajo] = []

        self.pila = QStackedWidget()
        self.setCentralWidget(self.pila)
        self.paginas = {
            "acceso": PantallaAcceso(self),
            "bienvenida": PantallaBienvenida(self),
            "elegir": PantallaElegir(self),
            "preparar_test": PantallaPrepararTest(self),
            "inicio": PantallaInicio(self),
            "cuestionario": PantallaCuestionario(self),
            "plan": PantallaPlan(self),
            "preparacion": PantallaPreparacion(self),
            "sesion": PantallaSesion(self),
            "test": PantallaTest(self),
            "descanso": PantallaDescanso(self),
            "resumen": PantallaResumen(self),
            "historial": PantallaHistorial(self),
        }
        for pagina in self.paginas.values():
            self.pila.addWidget(pagina)

        self.mini: MiniVentana | None = None  # ventana flotante al minimizar durante la sesión
        self.mostrar_camara = True  # interruptor «Mostrar mi cámara» (sesión y ventana flotante)
        self._oculta_desde: float | None = None  # desde cuándo no se ve StudyMate
        self._abierta_en = 0.0  # cuándo se volvió a abrir desde la ventana flotante
        self.reloj = QTimer(self)
        self.reloj.setInterval(50)
        self.reloj.timeout.connect(self._tick)
        self.ir("acceso")

    # --- Navegación -------------------------------------------------------------------
    def ir(self, nombre: str) -> None:
        actual = self.pila.currentWidget()
        if actual is not None:
            actual.al_ocultar()
        pagina = self.paginas[nombre]
        self.pila.setCurrentWidget(pagina)
        pagina.al_mostrar()

    # --- Usuario ------------------------------------------------------------------------
    def sesion_iniciada(self, usuario: us.Usuario) -> None:
        self.usuario = usuario
        self.carpeta = usuario.carpeta()
        self.setWindowTitle(f"StudyMate · {usuario.nombre}")
        # La primera vez (zoo sin asignaturas) se crea el zoo.
        self.ir("inicio" if z.cargar(self.carpeta).recintos else "bienvenida")

    def cerrar_sesion(self) -> None:
        self._parar_motor()
        self.usuario = self.carpeta = None
        self.asignatura = ""
        self.setWindowTitle("StudyMate")
        self.ir("acceso")

    def elegir_asignatura(self, asignatura: str) -> None:
        """Al elegir el animal de una asignatura se abre su cuestionario."""
        self.asignatura = asignatura
        self.test_libre = False
        self.ir("cuestionario")

    # --- Test directo (sin sesión de estudio) ---------------------------------------------
    def preparar_test_libre(self, asignatura: str) -> None:
        self.asignatura = asignatura
        self.ir("preparar_test")

    def empezar_test_libre(self, elegidos: list[tuple[str, str]], cuantas: int = NUM_PREGUNTAS,
                           *, verdadero_falso: bool = False) -> None:
        """Pide `cuantas` preguntas SOLO sobre los apuntes elegidos (uno por tema) y abre el test."""
        if not elegidos:  # la pantalla ya lo impide: sin temas no hay test
            return
        self.test_libre = True
        self.preguntas_libre = cuantas
        asignatura = self.asignatura
        temas = [nombre_tema(n) for n, _ in elegidos]
        # Cada tema elegido se reparte el espacio, para que haya preguntas de todos.
        maximo = max(1500, limite_test(cuantas) // len(elegidos))
        partes = [f"### Tema: {tema}\n{seleccionar(contenido, f'{tema} {asignatura}', maximo)}"
                  for tema, (_, contenido) in zip(temas, elegidos)]
        texto = (f"Asignatura: {asignatura}. Temas del test: {', '.join(temas)}. Reparte las "
                 "preguntas entre estos temas y pregunta solo por lo que está en estos apuntes.\n\n"
                 + "\n\n".join(partes))
        self._preguntas["libre"] = ("cargando", None)
        self._lanzar(lambda: generar_preguntas(texto, consultar_groq, cuantas,
                                              verdadero_falso=verdadero_falso), "libre",
                     self._preguntas_listas, self._preguntas_fallo)
        self.ir("test")

    def preguntas_pedidas(self) -> int:
        """Cuántas preguntas tiene el test que se está haciendo."""
        if self.test_libre:
            return getattr(self, "preguntas_libre", NUM_PREGUNTAS)
        return preguntas_por_test(self.perfil) if self.perfil else NUM_PREGUNTAS

    def titulo_test(self) -> str:
        if self.test_libre:
            return f"Test de {self.asignatura}"
        c = self.controlador
        return f"Test del bloque {c.indice + 1} · {c.bloque.tema}"

    # --- Cuestionario y plan -----------------------------------------------------------
    def cuestionario_listo(self, perfil: PerfilSesion, apuntes: str) -> None:
        self.perfil, self.apuntes = perfil, apuntes
        self.plan = None
        self.ir("plan")
        self.paginas["plan"].cargando()
        apuntes_plan = para_plan(apuntes, perfil.temas) if apuntes else None
        self._lanzar(lambda: generar_plan(perfil, apuntes=apuntes_plan), "plan",
                     self._plan_listo, self._plan_fallo)

    def rehacer_plan(self, peticion: str = "") -> None:
        """«Pedir otro plan»: el asistente propone otro, con lo que el estudiante quiere cambiar."""
        if self.perfil is None or self.plan is None:
            return
        anterior = self.plan
        self.paginas["plan"].cargando(otro=True)
        apuntes_plan = para_plan(self.apuntes, self.perfil.temas) if self.apuntes else None
        perfil = self.perfil
        self._lanzar(lambda: generar_plan(perfil, apuntes=apuntes_plan, peticion=peticion, anterior=anterior),
                     "plan", self._plan_listo, self._plan_fallo)

    def plan_ajustado(self, plan: Plan) -> None:
        """El plan cambiado a mano (ya comprobado en la pantalla)."""
        self.plan = plan
        self.paginas["plan"].mostrar(plan)

    def _plan_listo(self, _etiqueta, plan: Plan) -> None:
        self.plan = plan
        self.paginas["plan"].mostrar(plan)

    def _plan_fallo(self, _etiqueta, error: str) -> None:
        if self.plan is not None:  # al pedir otro plan: se queda el que había
            self._plan_listo(None, _mismo_plan(self.plan, f"No se ha podido pedir otro plan ({error})."))
            return
        self._plan_listo(None, plan_basico(self.perfil, f"No se ha podido crear el plan ({error})."))

    # --- Preparación y sesión ------------------------------------------------------------
    def empezar_preparacion(self) -> None:
        if self.plan is None:
            return
        self._parar_motor()
        self.motor = MotorDeteccion(
            clases_permitidas=self.perfil.clases_permitidas,
            indice_camara=config.INDICE_CAMARA,
            modelo_movil=modelo_movil(),
            movil_a_la_vista=self.perfil.movil_a_la_vista,
        )
        self.motor.start()
        self.controlador = None
        self._preguntas = {}
        self.cambios_tests = []
        self.reloj.start()
        self.ir("preparacion")

    def empezar_sesion(self) -> None:
        self.controlador = ControladorSesion(self.plan, con_test=self.perfil.con_test)
        self.motor.empezar_sesion()
        self._preparar_test(0)
        self.ir("sesion")

    def cancelar_sesion(self) -> None:
        self._parar_motor()
        self.ir("inicio")

    def responder_duda(self, estudiando: bool) -> None:
        if self.motor is not None:
            self.motor.confirmar_dudoso(estudiando)

    def _tick(self) -> None:
        motor = self.motor
        if motor is None:
            return
        if motor.error is not None:
            error = motor.error
            self._parar_motor()
            QMessageBox.warning(self, "Cámara", f"No se ha podido usar la cámara:\n{error}")
            self.ir("inicio")
            return
        inst = motor.ultima()
        pagina = self.pila.currentWidget()
        if hasattr(pagina, "con_instantanea"):
            pagina.con_instantanea(inst)
        c = self.controlador
        if c is not None and inst is not None and motor.en_sesion and c.fase == Fase.ESTUDIO:
            if c.actualizar(inst.estado, inst.estudiado_s, time.monotonic()):
                self._cambio_fase()
        self._actualizar_mini(inst)

    # --- Minimizar durante la sesión: ventana flotante ------------------------------------
    # Antes bastaba con que StudyMate perdiera el foco para que saliera la ventana
    # flotante, y salía aunque la ventana grande estuviera a la vista (por ejemplo,
    # al hacer clic en otra ventana o en la propia flotante). Ahora solo sale si
    # StudyMate está minimizada o si otras aplicaciones la tapan casi entera, y
    # cuando eso dura un momento (ESPERA_MINI_S), para que no parpadee.
    ESPERA_MINI_S = 0.4
    GRACIA_AL_ABRIR_S = 1.5  # tras «↗», no vuelve a salir aunque Windows tarde en dar el foco

    def _fuera_de_la_vista(self) -> bool:
        """StudyMate minimizada, escondida o tapada por otras aplicaciones."""
        if self.isMinimized() or not self.isVisible():
            return True
        if self.isActiveWindow():
            return False  # tiene el foco: se está viendo
        # Sin el foco puede seguir a la vista (clic en otra ventana de al lado o en la
        # flotante, que también es nuestra): se mira si otras aplicaciones la tapan.
        if time.monotonic() - self._abierta_en < self.GRACIA_AL_ABRIR_S:
            return False
        return tapada(self)

    def _ocultar_mini(self) -> None:
        self._oculta_desde = None
        if self.mini is not None and self.mini.isVisible():
            self.mini.hide()

    def changeEvent(self, evento):  # noqa: N802 (nombre de Qt)
        # Al minimizar o restaurar se actúa al momento, sin esperar al siguiente tic.
        if evento.type() == QEvent.WindowStateChange and not self.isMinimized():
            self._ocultar_mini()
        elif evento.type() == QEvent.ActivationChange and self.isActiveWindow():
            self._ocultar_mini()
        super().changeEvent(evento)

    def _actualizar_mini(self, inst) -> None:
        c = self.controlador
        # Siempre se puede minimizar (estudie con apuntes, tablet u ordenador).
        activa = (c is not None and inst is not None and c.fase in (Fase.ESTUDIO, Fase.DESCANSO)
                  and self._fuera_de_la_vista())
        if not activa:
            self._ocultar_mini()
            return
        ahora = time.monotonic()
        if self._oculta_desde is None:
            self._oculta_desde = ahora
        if (not self.isMinimized() and ahora - self._oculta_desde < self.ESPERA_MINI_S
                and (self.mini is None or not self.mini.isVisible())):
            return  # tapada hace muy poco: se espera un momento antes de sacarla
        if self.mini is None:
            self.mini = MiniVentana(self.abrir_ventana, self._responder_desde_mini, self._movil_guardado)
        self.mini.mostrar_camara(self.mostrar_camara)
        frame = inst.frame if self.mostrar_camara else None
        sitio = inst.sitio_movil
        fuera = sitio in (SitioMovil.POSIBLE_USO, SitioMovil.FUERA, SitioMovil.DESAPARECIDO)
        pregunta = None
        if inst.estado == Estado.DUDOSO and inst.esperando_confirmacion:
            pregunta = ("Tu móvil no está en su zona. ¿Sigues estudiando?"
                        if sitio in (SitioMovil.FUERA, SitioMovil.DESAPARECIDO)
                        else "No te veo bien. ¿Sigues estudiando?")
        if c.fase == Fase.DESCANSO:  # en el descanso no se vigila: solo la cuenta atrás
            self.mini.actualizar(self.asignatura, "ESTUDIANDO", minutos(c.estudiado_s),
                                 f"vuelves en {minutos(c.restante_descanso(time.monotonic()))}",
                                 nombre="Descanso", color=estilo.CIAN, frame=frame)
        else:
            self.mini.actualizar(self.asignatura, inst.estado.value, minutos(c.estudiado_s),
                                 f"quedan {minutos(c.restante_bloque_s)}",
                                 pregunta=pregunta, movil_fuera=fuera and not pregunta, frame=frame)
        if not self.mini.isVisible():
            self.mini.mostrar()

    def abrir_ventana(self) -> None:
        """Vuelve a poner StudyMate delante (desde la ventana flotante o al llegar el test)."""
        self._abierta_en = time.monotonic()
        self._ocultar_mini()
        # Se quita solo «minimizada»: si estaba maximizada, vuelve maximizada.
        self.setWindowState((self.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()

    def _responder_desde_mini(self, estudiando: bool) -> None:
        self.responder_duda(estudiando)

    def _movil_guardado(self) -> None:
        if self.motor:
            self.motor.movil_guardado()

    def _cambio_fase(self) -> None:
        c = self.controlador
        if c.fase == Fase.TEST:
            self.motor.pausar_sesion()
            self.ir("test")
            if self._fuera_de_la_vista():  # el test se hace en la ventana: se vuelve a abrir
                QApplication.beep()
                self.abrir_ventana()
        elif c.fase == Fase.DESCANSO:
            self.motor.pausar_sesion()
            c.empezar_descanso(time.monotonic())
            self.ir("descanso")
        elif c.fase == Fase.ESTUDIO:
            self.motor.reanudar_sesion()
            self._preparar_test(c.indice)
            self.ir("sesion")
        else:
            self._terminar()

    def aplicar_test(self, aciertos: int, total: int) -> list[str]:
        """Cada test (de un bloque o directo) cambia el recinto según la nota."""
        zoo = z.cargar(self.carpeta)
        cambios = z.aplicar_test(zoo, self.asignatura, aciertos, total)
        z.guardar(zoo, self.carpeta)
        if not self.test_libre:
            self.cambios_tests += cambios
        return cambios

    def test_terminado(self, aciertos: int, total: int) -> None:
        if self.test_libre:  # el test directo no es una sesión (el zoo ya cambió con la nota)
            self.test_libre = False
            self._preguntas.pop("libre", None)
            self.ir("inicio")
            return
        if self.controlador is not None and self.controlador.fase == Fase.TEST:
            self.controlador.terminar_test(aciertos, total)
            self._cambio_fase()

    def descanso_terminado(self) -> None:
        if self.controlador is not None and self.controlador.fase == Fase.DESCANSO:
            self.controlador.terminar_descanso()
            self._cambio_fase()

    def terminar_sesion(self) -> None:
        if self.controlador is not None:
            self.controlador.terminar_antes()
            self._terminar()

    def _terminar(self) -> None:
        if self._fuera_de_la_vista():  # el resumen se ve en la ventana
            self.abrir_ventana()
        c = self.controlador
        self._parar_motor()
        resumen = c.resumen()
        resultado = pc.calificar(resumen)
        asignatura = self.perfil.asignatura
        zoo = z.cargar(self.carpeta)
        cambios = z.aplicar_sesion(zoo, asignatura, resultado, minutos=resumen.estudiado_s / 60)
        # Los animales cambian con la nota de cada test (ya aplicada al acabar cada uno).
        cambios += self.cambios_tests or [
            f"Sin test, los animales no cambian. Con un {z.NOTA_BIEN} o más en un test llega otro."]
        z.guardar(zoo, self.carpeta)
        recinto = zoo.recinto(asignatura)
        registro = RegistroSesion(
            temas=[b.tema for b in self.plan.bloques],
            planificado_min=round(resumen.planificado_s / 60, 2),
            estudiado_min=round(resumen.estudiado_s / 60, 2),
            pausas_movil=c.pausas_movil,
            pausas_ausente=c.pausas_ausente,
            calificacion=resultado.calificacion.value if resultado.cuenta else "corta",
            puntuacion=resultado.puntuacion,
            bloques_completados=c.bloques_completados,
            bloques_totales=c.numero_bloques,
            test_aciertos=c.test_aciertos if c.test_total else None,
            test_total=c.test_total or None,
            origen_plan=self.plan.origen,
            asignatura=asignatura,
            tiempo_disponible_min=self.perfil.tiempo_disponible_min,
            descanso_min=sum(b.minutos_descanso for b in self.plan.bloques),
            con_test=self.perfil.con_test,
            perdido_min=round(resumen.pausado_s / 60, 2),
            tiempo_parado=True,
            descanso_quitado_min=c.descanso_quitado_total,
            descanso_ganado_min=c.descanso_ganado_total,
            terminada_antes=c.terminada_antes,
            desglose=resultado.desglose,
            bien=resultado.bien,
            mejorar=resultado.mejorar,
            cambios=cambios,
            especie=recinto.especie if recinto else "",
            animales=recinto.animales if recinto else None,
            racha=recinto.texto_racha() if recinto and recinto.racha_buenas else "",
        )
        guardar_registro(registro, self.carpeta)
        self.ir("resumen")
        self.paginas["resumen"].mostrar(registro, recinto, resultado.cuenta)

    def ver_sesion(self, registro: RegistroSesion) -> None:
        """Abre una sesión del historial con la misma pantalla del resumen."""
        self.ir("resumen")
        self.paginas["resumen"].mostrar_del_historial(registro)

    # --- Preguntas del test (se piden al empezar cada bloque) -----------------------------
    def _preparar_test(self, indice: int) -> None:
        if not self.perfil.con_test or indice in self._preguntas:
            return
        # Si se saltó un test mientras se generaba, espera su resultado para evitar duplicados.
        if any(self._preguntas.get(i, (None, None))[0] == "cargando" for i in range(indice)):
            self._preguntas[indice] = ("pendiente", None)
            return
        anteriores = tuple(
            pregunta
            for _, (estado, datos) in sorted(
                (i, resultado) for i, resultado in self._preguntas.items()
                if isinstance(i, int) and i < indice
            )
            if estado == "listo"
            for pregunta in datos
        )
        bloque = self.plan.bloques[indice]
        texto = (f"Tema del bloque: {bloque.tema}\nObjetivo del bloque: {bloque.objetivo}\n\n"
                 + (para_test(self.apuntes, bloque.tema, bloque.objetivo, preguntas_por_test(self.perfil))
                    if self.apuntes
                    else "No hay apuntes: pregunta por los conceptos básicos de este tema."))
        self._preguntas[indice] = ("cargando", None)
        cuantas = preguntas_por_test(self.perfil)
        verdadero_falso = self.perfil.verdadero_falso
        self._lanzar(lambda: generar_preguntas(texto, consultar_groq, cuantas,
                                              verdadero_falso=verdadero_falso,
                                              preguntas_anteriores=anteriores),
                     (indice, self._preguntas), self._preguntas_listas, self._preguntas_fallo)

    def _preguntas_listas(self, etiqueta, preguntas) -> None:
        self._guardar_preguntas(etiqueta, "listo", preguntas)

    def _preguntas_fallo(self, etiqueta, error: str) -> None:
        self._guardar_preguntas(etiqueta, "error", error)

    def _guardar_preguntas(self, etiqueta, estado, datos) -> None:
        if etiqueta == "libre":
            self._preguntas["libre"] = (estado, datos)
        else:
            indice, preguntas_sesion = etiqueta
            if preguntas_sesion is not self._preguntas:
                return
            preguntas_sesion[indice] = (estado, datos)
            actual = self.controlador.indice if self.controlador else None
            if preguntas_sesion.get(actual, (None, None))[0] == "pendiente":
                preguntas_sesion.pop(actual)
                self._preparar_test(actual)
        self._avisar_test()

    def _avisar_test(self) -> None:
        if self.pila.currentWidget() is self.paginas["test"]:
            self.paginas["test"].actualizar_preguntas()

    def preguntas_del_bloque(self) -> tuple[str, object]:
        if self.test_libre:
            return self._preguntas.get("libre", ("error", "No se pidieron preguntas."))
        indice = self.controlador.indice
        return self._preguntas.get(indice, ("error", "No se pidieron preguntas para este bloque."))

    # --- Utilidades -----------------------------------------------------------------------
    def _lanzar(self, funcion, etiqueta, al_terminar, al_fallar) -> None:
        # Se guardan las referencias para que Python no los borre mientras trabajan.
        self._trabajos = [t for t in self._trabajos if not t.isFinished()]
        trabajo = Trabajo(funcion, etiqueta, self)
        trabajo.listo.connect(al_terminar)
        trabajo.fallo.connect(al_fallar)
        self._trabajos.append(trabajo)
        trabajo.start()

    def _parar_motor(self) -> None:
        self.reloj.stop()
        if self.mini is not None:
            self.mini.hide()
        if self.motor is not None:
            self.motor.detener()
            self.motor.join(timeout=3)  # suelta la cámara antes de volver a abrirla
            self.motor = None

    def closeEvent(self, evento):
        self._parar_motor()
        for trabajo in list(self._trabajos):
            trabajo.wait(2000)
        super().closeEvent(evento)

"""Controlador de la sesión: qué toca en cada momento según el plan.

Sigue el plan bloque a bloque: ESTUDIO -> TEST (si lo quiere) -> DESCANSO
(menos tras el último bloque) -> siguiente bloque ... -> TERMINADA.

El reloj del bloque se PARA mientras el estudiante usa el móvil o no está (como
pidió el profesor): un bloque de 10 min son 10 min de estudio, aunque la sesión
dure más. El rato parado se guarda y baja la nota (ver calificacion.py).

También cuenta las veces que se coge el móvil o se ausenta. Si el estado parpadea
(sale y vuelve en pocos segundos), cuenta una vez. El descanso que viene después
depende de cómo ha ido el bloque: sin ninguna pausa, PREMIO_DESCANSO_MIN minuto más;
desde la segunda pausa, cada una quita REDUCCION_DESCANSO_MIN (sin bajar de
MIN_DESCANSO_TRAS_REDUCIR_MIN).

Es lógica pura: la interfaz le pasa el estado y el tiempo estudiado que da
MotorDeteccion y pregunta qué mostrar.
"""

from dataclasses import dataclass, field
from enum import Enum

# Una vuelta al mismo motivo de pausa (móvil o ausencia) en menos de esto es la misma
# vez: la detección puede pasar un momento por «Dudoso» o «Estudiando» y volver.
MISMA_PAUSA_S = 10.0
# Por reincidir: desde la 2.ª pausa (móvil o ausencia) de un bloque, cada una quita
# este tiempo del descanso que viene después, sin dejarlo por debajo del mínimo.
PAUSAS_SIN_CASTIGO = 1
REDUCCION_DESCANSO_MIN = 1
MIN_DESCANSO_TRAS_REDUCIR_MIN = 1
PREMIO_DESCANSO_MIN = 1          # bloque entero sin pausas: un minuto más de descanso
# Estados en los que se para el reloj del bloque.

from studymate.gamificacion.calificacion import ResumenSesion
from studymate.llm.plan import Bloque, Plan
from studymate.vision.estados import Estado

# Estados en los que se para el reloj del bloque.
ESTADOS_PAUSA = (Estado.USANDO_MOVIL, Estado.AUSENTE)


class Fase(str, Enum):
    ESTUDIO = "estudio"
    TEST = "test"
    DESCANSO = "descanso"
    TERMINADA = "terminada"


@dataclass
class ControladorSesion:
    plan: Plan
    con_test: bool = True
    # 60 en una sesión normal. En "modo prueba" cada minuto del plan dura menos
    # (p. ej., 10 s) para poder probar la aplicación entera en poco tiempo.
    segundos_por_minuto: float = 60.0

    fase: Fase = Fase.ESTUDIO
    indice: int = 0
    estudiado_s: float = 0.0
    pausas_movil: int = 0
    pausas_ausente: int = 0
    test_aciertos: int = 0
    test_total: int = 0
    terminada_antes: bool = False
    estudiado_por_bloque: list[float] = field(default_factory=list)
    bloques_terminados: int = 0     # bloques cuyo tiempo se ha cumplido
    pausado_s: float = 0.0          # rato total con el reloj parado (móvil o ausencia)
    pausas_bloque: int = 0          # pausas en el bloque actual (para el descanso)
    descanso_quitado_min: int = 0   # minutos quitados al próximo descanso por reincidir
    descanso_quitado_total: int = 0  # minutos quitados en toda la sesión
    descanso_ganado_total: int = 0   # minutos ganados (bloques sin pausas) en toda la sesión
    _inicio_bloque_s: float = 0.0
    _reloj_bloque: float | None = None   # cuándo empezó el bloque (reloj)
    _pausado_bloque_s: float = 0.0       # rato parado dentro del bloque actual
    _ahora: float = 0.0
    _fin_pausa: dict = field(default_factory=dict)  # estado -> cuándo se salió de él por última vez
    _estado_anterior: Estado | None = None
    _ha_estudiado: bool = False
    _inicio_descanso: float | None = None

    # --- Consultas ------------------------------------------------------------
    @property
    def bloque(self) -> Bloque:
        return self.plan.bloques[min(self.indice, len(self.plan.bloques) - 1)]

    @property
    def numero_bloques(self) -> int:
        return len(self.plan.bloques)

    @property
    def es_ultimo_bloque(self) -> bool:
        return self.indice >= len(self.plan.bloques) - 1

    @property
    def objetivo_bloque_s(self) -> float:
        return self.bloque.minutos_estudio * self.segundos_por_minuto

    @property
    def estudiado_bloque_s(self) -> float:
        return max(0.0, self.estudiado_s - self._inicio_bloque_s)

    @property
    def transcurrido_bloque_s(self) -> float:
        """Tiempo del bloque que ha corrido (sin contar el rato parado)."""
        if self._reloj_bloque is None:
            return 0.0
        return max(0.0, self._ahora - self._reloj_bloque - self._pausado_bloque_s)

    @property
    def ha_empezado(self) -> bool:
        """True cuando ya se le ha visto estudiar (antes, una ausencia no cuenta)."""
        return self._ha_estudiado

    @property
    def parado(self) -> bool:
        """True si el reloj del bloque está parado (móvil o ausencia)."""
        return self.fase == Fase.ESTUDIO and self._estado_anterior in ESTADOS_PAUSA

    @property
    def restante_bloque_s(self) -> float:
        return max(0.0, self.objetivo_bloque_s - self.transcurrido_bloque_s)

    @property
    def progreso_bloque(self) -> float:
        return min(1.0, self.transcurrido_bloque_s / self.objetivo_bloque_s) if self.objetivo_bloque_s else 1.0

    @property
    def planificado_s(self) -> float:
        return sum(b.minutos_estudio for b in self.plan.bloques) * self.segundos_por_minuto

    @property
    def toca_test(self) -> bool:
        return self.con_test  # el test va aparte del tiempo del plan

    @property
    def minutos_descanso(self) -> int:
        """Descanso que toca tras este bloque, ya con lo quitado por reincidir."""
        previsto = self.bloque.minutos_descanso
        if previsto <= 0:
            return 0
        if self.pausas_bloque == 0:
            return previsto + PREMIO_DESCANSO_MIN
        return max(min(previsto, MIN_DESCANSO_TRAS_REDUCIR_MIN), previsto - self.descanso_quitado_min)

    def duracion_descanso_s(self) -> float:
        return self.minutos_descanso * self.segundos_por_minuto

    def restante_descanso(self, ahora: float) -> float:
        if self._inicio_descanso is None:
            return self.duracion_descanso_s()
        return max(0.0, self.duracion_descanso_s() - (ahora - self._inicio_descanso))

    # --- Estudio ----------------------------------------------------------------
    def actualizar(self, estado: Estado, estudiado_total_s: float, ahora: float) -> bool:
        """Le llega el estado, el tiempo estudiado del motor y la hora (reloj, en s).
        True si cambia la fase."""
        if self.fase != Fase.ESTUDIO:
            return False
        anterior_ahora, self._ahora = self._ahora, ahora
        if self._reloj_bloque is None:
            self._reloj_bloque = ahora
            self._inicio_bloque_s = estudiado_total_s
        elif self._estado_anterior in ESTADOS_PAUSA:
            # Desde la última actualización el reloj ha estado parado.
            dt = max(0.0, ahora - anterior_ahora)
            self._pausado_bloque_s += dt
            if self._ha_estudiado:
                self.pausado_s += dt
        self._contar_pausa(estado)
        self.estudiado_s = estudiado_total_s
        if self.transcurrido_bloque_s >= self.objetivo_bloque_s:
            self._fin_estudio_bloque()
            return True
        return False

    def _contar_pausa(self, estado: Estado) -> None:
        anterior, self._estado_anterior = self._estado_anterior, estado
        if estado == Estado.ESTUDIANDO:
            self._ha_estudiado = True
        if anterior in (Estado.USANDO_MOVIL, Estado.AUSENTE) and estado != anterior:
            self._fin_pausa[anterior] = self._ahora
        if not self._ha_estudiado or estado == anterior:
            return  # al empezar todavía no se ha sentado: no cuenta como ausencia
        if estado in (Estado.USANDO_MOVIL, Estado.AUSENTE):
            fin = self._fin_pausa.get(estado)
            if fin is not None and self._ahora - fin < MISMA_PAUSA_S:
                return  # ha vuelto a lo mismo enseguida: es la misma vez
            if estado == Estado.USANDO_MOVIL:
                self.pausas_movil += 1
            else:
                self.pausas_ausente += 1
            self.pausas_bloque += 1
            if self.pausas_bloque > PAUSAS_SIN_CASTIGO and not self.es_ultimo_bloque:
                self.descanso_quitado_min += REDUCCION_DESCANSO_MIN

    def _fin_estudio_bloque(self) -> None:
        self.estudiado_por_bloque.append(self.estudiado_bloque_s)
        self.bloques_terminados += 1
        if self.toca_test:
            self.fase = Fase.TEST
        else:
            self._tras_test()

    # --- Test y descanso ----------------------------------------------------------
    def terminar_test(self, aciertos: int, total: int) -> None:
        """Resultado del test del bloque (0 de 0 si no se pudo hacer)."""
        if self.fase != Fase.TEST:
            return
        self.test_aciertos += aciertos
        self.test_total += total
        self._tras_test()

    def _tras_test(self) -> None:
        if self.es_ultimo_bloque:
            self.fase = Fase.TERMINADA
        elif self.minutos_descanso > 0:
            diferencia = self.minutos_descanso - self.bloque.minutos_descanso
            if diferencia > 0:
                self.descanso_ganado_total += diferencia
            else:
                self.descanso_quitado_total -= diferencia
            self.fase = Fase.DESCANSO
            self._inicio_descanso = None
        else:
            self._siguiente_bloque()

    def empezar_descanso(self, ahora: float) -> None:
        if self.fase == Fase.DESCANSO and self._inicio_descanso is None:
            self._inicio_descanso = ahora

    def terminar_descanso(self) -> None:
        if self.fase == Fase.DESCANSO:
            self._siguiente_bloque()

    def _siguiente_bloque(self) -> None:
        self.indice += 1
        self._inicio_bloque_s = self.estudiado_s
        self._reloj_bloque = None  # empieza a contar con la primera actualización
        self._pausado_bloque_s = 0.0
        self.pausas_bloque = 0
        self.descanso_quitado_min = 0
        self._inicio_descanso = None
        self.fase = Fase.ESTUDIO

    def terminar_antes(self) -> None:
        """El estudiante termina la sesión antes de acabar el plan."""
        if self.fase == Fase.ESTUDIO:
            self.estudiado_por_bloque.append(self.estudiado_bloque_s)
        self.terminada_antes = self.fase != Fase.TERMINADA
        self.fase = Fase.TERMINADA

    # --- Resultado -----------------------------------------------------------------
    @property
    def bloques_completados(self) -> int:
        return min(self.bloques_terminados, self.numero_bloques)

    @property
    def perdido_s(self) -> float:
        """Rato con el tiempo parado: con el móvil o fuera de la mesa."""
        return self.pausado_s

    def resumen(self) -> ResumenSesion:
        """Lo que hace falta para calificar la sesión (en segundos "reales"
        del plan: en modo prueba se escala para que la nota sea comparable)."""
        escala = 60.0 / self.segundos_por_minuto
        return ResumenSesion(
            planificado_s=self.planificado_s * escala,
            estudiado_s=self.estudiado_s * escala,
            pausado_s=self.pausado_s * escala,
            pausas_movil=self.pausas_movil,
            pausas_ausente=self.pausas_ausente,
            test_aciertos=self.test_aciertos if self.test_total else None,
            test_total=self.test_total or None,
        )


def que_repasar(preguntas: list[dict], respuestas: list[str]) -> list[str]:
    """Consejo de repaso tras un test: lo que se ha fallado, con su explicación."""
    consejos = []
    for pregunta, respuesta in zip(preguntas, respuestas):
        if respuesta != pregunta["correcta"]:
            consejos.append(f"{pregunta['enunciado']} → {pregunta['explicacion']}")
    return consejos

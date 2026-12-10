"""Calificar una sesión terminada: nota de 0 a 100, de dónde sale y autocrítica.

La nota es qué parte del tiempo de la sesión has estado estudiando de verdad. Sale
en el resumen de la sesión y en el historial. Los animales del zoo no cambian con
ella, sino con los tests (ver zoo.py). No depende de la interfaz.
"""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

CARPETA_DATOS = Path(__file__).resolve().parent.parent / "data"

# --- Ajustes de la calificación ----------------------------------------------
MIN_ESTUDIO_PARA_CONTAR_S = 5 * 60   # una sesión más corta no se califica
UMBRAL_MUY_BUENA = 80                # puntuación ≥ 80 → muy buena
UMBRAL_MALA = 50                     # puntuación < 50 → mala
# Puntuación (de 0 a 100): estudiado / (previsto + rato parado). Con el móvil o fuera,
# el tiempo se para y la sesión se alarga: si tenías 10 min y el tiempo estuvo parado
# 2 min, has estudiado 10 de 12, un 83. Si terminas antes, lo que no estudiaste
# también baja la nota. El test no influye (cambia el zoo).


class Calificacion(str, Enum):
    MUY_BUENA = "muy_buena"
    REGULAR = "regular"
    MALA = "mala"


@dataclass
class ResumenSesion:
    """Lo que hace falta saber de una sesión terminada para calificarla."""
    planificado_s: float           # tiempo de estudio previsto en el plan
    estudiado_s: float             # tiempo contado por el temporizador
    pausado_s: float = 0.0         # rato con el tiempo parado (móvil o ausencia)
    pausas_movil: int = 0          # veces que pasó a USANDO_MOVIL
    pausas_ausente: int = 0        # veces que pasó a AUSENTE
    test_aciertos: int | None = None
    test_total: int | None = None


@dataclass
class ResultadoCalificacion:
    calificacion: Calificacion
    puntuacion: int
    motivos: list[str]
    cuenta: bool = True            # False si la sesión fue demasiado corta
    desglose: list[str] = field(default_factory=list)  # de dónde sale la puntuación
    bien: list[str] = field(default_factory=list)      # autocrítica: qué ha ido bien
    mejorar: list[str] = field(default_factory=list)   # autocrítica: qué cambiar la próxima vez


def calificar(resumen: ResumenSesion) -> ResultadoCalificacion:
    """Califica una sesión como muy buena, regular o mala, explicando por qué."""
    if resumen.estudiado_s < MIN_ESTUDIO_PARA_CONTAR_S:
        return ResultadoCalificacion(
            Calificacion.REGULAR, 0,
            ["La sesión ha sido muy corta: no se califica."], cuenta=False,
        )
    previsto = max(resumen.planificado_s, resumen.estudiado_s, 1.0)
    pausado = max(0.0, resumen.pausado_s)
    total = previsto + pausado
    aprovechamiento = min(1.0, resumen.estudiado_s / total)
    pct = round(aprovechamiento * 100)
    puntos = pct
    if pausado >= 1:
        desglose = [f"Has estudiado {_min(resumen.estudiado_s)} de {_min(total)} "
                    f"({_min(previsto)} previstos + {_min(pausado)} con el tiempo parado): "
                    f"{pct} de 100",
                    "Con el móvil o fuera de la mesa el tiempo se para y la sesión se alarga: por eso baja."]
    else:
        desglose = [f"Has estudiado {_min(resumen.estudiado_s)} de los {_min(previsto)} previstos: "
                    f"{pct} de 100"]
    motivos = [f"Has aprovechado el {pct} % del tiempo de la sesión."]
    if resumen.test_total:
        motivos.append(f"Test: {resumen.test_aciertos}/{resumen.test_total} aciertos.")
    puntos = int(round(max(0, min(100, puntos))))
    bien, mejorar = _autocritica(resumen, aprovechamiento)
    if puntos >= UMBRAL_MUY_BUENA:
        cal = Calificacion.MUY_BUENA
    elif puntos < UMBRAL_MALA:
        cal = Calificacion.MALA
    else:
        cal = Calificacion.REGULAR
    return ResultadoCalificacion(cal, puntos, motivos, bien=bien, mejorar=mejorar, desglose=desglose)


def _min(segundos: float) -> str:
    """Minutos y segundos, como en el resto de la aplicación (8:30)."""
    s = int(round(segundos))
    return f"{s // 60}:{s % 60:02d} min"


def _veces(n: int) -> str:
    return "1 vez" if n == 1 else f"{n} veces"


def _autocritica(r: ResumenSesion, aprovechamiento: float) -> tuple[list[str], list[str]]:
    """Reflexión en primera persona sobre la sesión: qué ha ido bien y qué mejorar."""
    bien: list[str] = []
    mejorar: list[str] = []
    pct = round(aprovechamiento * 100)
    if aprovechamiento >= 0.995:
        bien.append("He aprovechado todo el tiempo de estudio.")
    elif aprovechamiento >= 0.9:
        bien.append(f"He aprovechado casi todo el tiempo ({pct} %).")
    elif aprovechamiento < 0.75:
        mejorar.append(f"Solo he aprovechado el {pct} % del tiempo de la sesión. "
                       "Quizá los bloques eran demasiado largos: probaré con bloques más cortos.")
    if r.pausas_movil == 0:
        bien.append("No he cogido el móvil en toda la sesión.")
    elif r.pausas_movil == 1:
        mejorar.append("He cogido el móvil 1 vez. La próxima, en silencio y boca abajo.")
    else:
        mejorar.append(f"He cogido el móvil {_veces(r.pausas_movil)}: es lo que más me ha distraído. "
                       "La próxima vez lo dejo en otra habitación.")
    if r.pausas_ausente >= 2:
        mejorar.append(f"Me he levantado {_veces(r.pausas_ausente)}. "
                       "Antes de empezar preparo agua y todo el material.")
    elif r.pausas_ausente == 0:
        bien.append("No me he levantado de la mesa.")
    if r.test_total:
        acierto = (r.test_aciertos or 0) / r.test_total
        if acierto >= 0.7:
            bien.append(f"En el test he acertado {r.test_aciertos} de {r.test_total}.")
        elif acierto < 0.5:
            mejorar.append(f"En el test solo he acertado {r.test_aciertos} de {r.test_total}: "
                           "tengo que repasar las preguntas falladas.")
    return bien, mejorar

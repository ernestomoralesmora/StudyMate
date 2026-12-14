"""Plan de bloques de estudio personalizado (RF7, RF8).

1. Se pide a Groq un plan en JSON a partir del cuestionario (y, si los hay, de los apuntes).
2. La aplicación valida que los tiempos cuadran: cada bloque cabe en la concentración
   del estudiante y el total cabe en el tiempo disponible.
3. Si no cuadra, primero se ARREGLA sin volver a preguntar (reparar_plan): se conservan
   los temas y objetivos del asistente y se ponen los tiempos que mejor aprovechan la
   sesión. El LLM a menudo acierta en el contenido y falla en la aritmética (o cambia
   un poco el nombre de un tema), y eso tiraba planes buenos.
4. Si no se puede arreglar, se le pide a Groq que lo corrija una vez, indicándole los errores.
5. Si sigue sin ser válido o no hay conexión, se usa un plan básico calculado sin LLM.

Las funciones reciben `consultar_modelo` (como en preguntas.py) para poder probarlas
sin conexión con respuestas inventadas.
"""

import re
import sys
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from studymate.llm.cuestionario import NIVELES_CANSANCIO, NIVELES_CONOCIMIENTO, PerfilSesion

# --- Reglas de tiempos -------------------------------------------------------
MIN_ESTUDIO = 5          # minutos mínimos de un bloque de estudio
# El test NO cuenta en el tiempo disponible: va aparte, al acabar el estudio de cada
# bloque, y dura lo que tarde el estudiante. Así todo el tiempo que da es de estudio
# (y descansos). En el plan, minutos_test es siempre 0.
MAX_SIN_USAR = 0         # minutos de estudio que el plan del LLM puede perder respecto al óptimo
PENALIZACION_BLOQUE = 1   # min de estudio que «cuesta» cada bloque más al elegir el reparto
# Descansos PROPORCIONALES al bloque, como en Pomodoro (25 min + 5: un 20 %) y Flowtime
# (el descanso depende de lo que se ha estudiado). Más cansado, algo más de descanso, pero
# nunca más largo que el bloque: como mucho un tercio. Y son pausas cortas: entre 2 y 10
# min (las «micro-pausas» de hasta 10 min reducen la fatiga, Albulescu et al., 2022).
MIN_DESCANSO = 2
MAX_DESCANSO = 10
PROPORCION_DESCANSO = {1: 0.20, 2: 0.20, 3: 0.25, 4: 0.33, 5: 0.33}
# Con cansancio alto se acortan los bloques respecto a la concentración declarada.
FACTOR_CANSANCIO = {1: 1.0, 2: 1.0, 3: 0.9, 4: 0.8, 5: 0.7}

ESQUEMA_PLAN = {
    "type": "object",
    "properties": {
        "bloques": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tema": {"type": "string"},
                    "objetivo": {"type": "string"},
                    "minutos_estudio": {"type": "integer"},
                    "minutos_test": {"type": "integer"},
                    "minutos_descanso": {"type": "integer"},
                },
                "required": ["tema", "objetivo", "minutos_estudio", "minutos_test",
                             "minutos_descanso"],
                "additionalProperties": False,
            },
        },
        "justificacion": {"type": "string"},
    },
    "required": ["bloques", "justificacion"],
    "additionalProperties": False,
}


@dataclass
class Bloque:
    tema: str
    objetivo: str
    minutos_estudio: int
    minutos_test: int
    minutos_descanso: int

    @property
    def total(self) -> int:
        return self.minutos_estudio + self.minutos_test + self.minutos_descanso


@dataclass
class Plan:
    bloques: list[Bloque]
    justificacion: str
    origen: str = "llm"  # "llm" o "basico"
    avisos: list[str] = field(default_factory=list)  # algo no ha ido como se pidió (⚠)
    notas: list[str] = field(default_factory=list)   # información, no es un problema (ℹ)

    @property
    def total(self) -> int:
        return sum(b.total for b in self.bloques)


def minutos_test(perfil: PerfilSesion) -> int:
    """Minutos del test dentro del plan: 0, porque el test va aparte (no cuenta en el tiempo)."""
    return 0


def preguntas_por_test(perfil: PerfilSesion) -> int:
    """Preguntas de cada test: las que eligió el estudiante (0 si no quiere test)."""
    return perfil.preguntas_test if perfil.con_test else 0


def descanso_para(minutos_estudio: int, cansancio: int) -> int:
    """Descanso tras un bloque: un 20-33 % de lo estudiado (más si está cansado), de 2 a 10 min.

    25 min → 5 (Pomodoro); 10 min → 2; 7 min muy cansado → 2; 30 min muy cansado → 10.
    """
    proporcion = PROPORCION_DESCANSO.get(cansancio, 0.25)
    return max(MIN_DESCANSO, min(MAX_DESCANSO, round(minutos_estudio * proporcion)))


def descanso_base(perfil: PerfilSesion) -> int:
    """Descanso de un bloque de la duración máxima (para calcular cuántos bloques caben)."""
    return descanso_para(duracion_maxima_bloque(perfil), perfil.cansancio)


def rellenar(plan: "Plan", perfil: PerfilSesion) -> None:
    """Usa TODOS los minutos que tiene el estudiante.

    Si sobra tiempo, primero alarga los bloques de estudio más cortos (sin pasar de lo que
    aguanta concentrado) y, si ya están al máximo, los descansos (sin pasar de 10 min ni de
    la mitad del bloque: el descanso nunca se come el estudio). Así el plan dura exactamente su tiempo disponible siempre que se pueda.
    """
    if not plan.bloques:
        return
    maximo = duracion_maxima_bloque(perfil)
    while plan.total < perfil.tiempo_disponible_min:
        cortos = [b for b in plan.bloques if b.minutos_estudio < maximo]
        if cortos:
            min(cortos, key=lambda b: b.minutos_estudio).minutos_estudio += 1
            continue
        descansos = [b for b in plan.bloques[:-1]
                     if b.minutos_descanso < max(MIN_DESCANSO, min(MAX_DESCANSO, b.minutos_estudio // 2))]
        if not descansos:
            break
        min(descansos, key=lambda b: b.minutos_descanso).minutos_descanso += 1


def fijar_descansos(plan: "Plan", perfil: PerfilSesion) -> None:
    """Pone a cada bloque el descanso que le toca según lo que se estudia en él."""
    for i, b in enumerate(plan.bloques):
        ultimo = i == len(plan.bloques) - 1
        b.minutos_descanso = 0 if ultimo else descanso_para(b.minutos_estudio, perfil.cansancio)


def _duracion(estudios: list[int], cansancio: int) -> int:
    """Minutos que ocupan esos bloques con sus descansos (tras el último no hay)."""
    return sum(estudios) + sum(descanso_para(e, cansancio) for e in estudios[:-1])


def _reparto(perfil: PerfilSesion, n: int) -> list[int] | None:
    """Minutos de estudio de n bloques que caben en el tiempo, lo más largos e iguales posible.

    Se empieza con bloques de MIN_ESTUDIO y se va sumando un minuto al bloque más corto
    mientras quepa (cada bloque, con el descanso que le toca). None si ni el mínimo cabe.
    """
    tiempo = perfil.tiempo_disponible_min - n * minutos_test(perfil)
    maximo = duracion_maxima_bloque(perfil)
    if n == 1:
        return [max(MIN_ESTUDIO, min(maximo, tiempo))]
    estudios = [MIN_ESTUDIO] * n
    if _duracion(estudios, perfil.cansancio) > tiempo:
        return None  # (los bloques van de más largo a más corto: así se comprueban)
    while True:
        for i in sorted(range(n), key=lambda k: (estudios[k], -k)):
            if estudios[i] >= maximo:
                continue
            estudios[i] += 1
            if _duracion(sorted(estudios, reverse=True), perfil.cansancio) <= tiempo:
                break
            estudios[i] -= 1
        else:
            return sorted(estudios, reverse=True)


def reparto_optimo(perfil: PerfilSesion) -> list[int]:
    """Minutos de estudio de cada bloque del mejor plan: el que más estudio deja en el
    tiempo disponible, pero cada bloque de más cuesta PENALIZACION_BLOQUE min. Así no se
    trocea la sesión en muchos bloques cortos para ganar un minuto (con 2 h y 25 min de
    concentración salían 10 bloques de 10 min en vez de 5 de 20). Con empate, el que menos
    minutos deja sin usar."""
    def puntos(reparto: list[int]) -> tuple[int, int]:
        return sum(reparto) - PENALIZACION_BLOQUE * len(reparto), _duracion(reparto, perfil.cansancio)

    mejor = _reparto(perfil, 1)
    n = 2
    while (reparto := _reparto(perfil, n)) is not None:
        if puntos(reparto) > puntos(mejor):
            mejor = reparto
        n += 1
    return mejor


def estudio_optimo(perfil: PerfilSesion) -> tuple[int, int]:
    """(número de bloques, minutos de estudio) del mejor plan (ver reparto_optimo)."""
    reparto = reparto_optimo(perfil)
    return len(reparto), sum(reparto)


def maximo_a_mano(perfil: PerfilSesion) -> int:
    """Al editar el plan a mano manda lo que el estudiante dijo que aguanta concentrado
    (sin acortarlo por el cansancio, como hace el plan automático)."""
    return max(1, perfil.concentracion_min)


def duracion_maxima_bloque(perfil: PerfilSesion) -> int:
    """Minutos máximos de estudio seguidos, según concentración y cansancio."""
    return max(MIN_ESTUDIO, int(perfil.concentracion_min * FACTOR_CANSANCIO[perfil.cansancio]))


def temas_repetidos(plan: Plan, perfil: PerfilSesion) -> list[str]:
    """Temas del estudiante que aparecen en más de un bloque."""
    vistos, repetidos = set(), []
    for b in plan.bloques:
        for t in set(_temas_del_bloque(b.tema, perfil.temas)):
            if t in vistos and t not in repetidos:
                repetidos.append(t)
            vistos.add(t)
    return repetidos


def quitar_repetidos(plan: Plan, perfil: PerfilSesion) -> None:
    """Deja cada tema solo en el primer bloque donde sale. Un bloque que se queda sin temas
    se quita (el plan dura menos, nunca más). Los textos que no son temas del estudiante
    no se tocan."""
    vistos = set()
    nuevos = []
    for b in plan.bloques:
        suyos = _temas_del_bloque(b.tema, perfil.temas)
        if not suyos:
            nuevos.append(b)
            continue
        libres = [t for t in suyos if t not in vistos]
        vistos.update(suyos)
        if not libres:
            continue  # bloque que solo repetía temas: fuera
        if len(libres) < len(suyos):
            b.tema = ", ".join(libres)
        nuevos.append(b)
    if nuevos and len(nuevos) < len(plan.bloques):
        # los minutos de estudio del bloque quitado pasan a los demás, sin pasar del máximo
        libres = sum(b.minutos_estudio for b in plan.bloques) - sum(b.minutos_estudio for b in nuevos)
        maximo = duracion_maxima_bloque(perfil)
        for b in nuevos:
            extra = min(libres, max(0, maximo - b.minutos_estudio))
            b.minutos_estudio += extra
            libres -= extra
        nuevos[-1].minutos_descanso = 0
    plan.bloques = nuevos


def quiere_repetir(peticion: str) -> bool:
    """¿Ha pedido el estudiante repasar o repetir algún tema?"""
    return bool(re.search(r"repet|repas|otra vez|dos veces|de nuevo|refuerz|reforz", peticion.lower()))


def validar_plan(plan: Plan, perfil: PerfilSesion, exigir_optimo: bool = True,
                 permitir_repetir: bool | None = None) -> list[str]:
    """Devuelve la lista de errores del plan (vacía si es válido).

    Con exigir_optimo=False no se exige aprovechar al máximo el tiempo de estudio: el
    estudiante ha pedido algo distinto (bloques más cortos, otro reparto…) o lo ha
    ajustado a mano, y eso manda.
    """
    errores = []
    maximo = duracion_maxima_bloque(perfil)
    if not plan.bloques:
        return ["El plan no tiene bloques."]
    for i, b in enumerate(plan.bloques, start=1):
        if not b.tema.strip():
            errores.append(f"Bloque {i}: falta el tema.")
        if not MIN_ESTUDIO <= b.minutos_estudio <= maximo:
            errores.append(
                f"Bloque {i}: {b.minutos_estudio} min de estudio; debe estar entre "
                f"{MIN_ESTUDIO} y {maximo}."
            )
        if b.minutos_test != minutos_test(perfil):
            errores.append(f"Bloque {i}: el test debe durar {minutos_test(perfil)} min.")
        ultimo = i == len(plan.bloques)
        minimo_descanso = 0 if ultimo else MIN_DESCANSO
        if not minimo_descanso <= b.minutos_descanso <= MAX_DESCANSO:
            errores.append(
                f"Bloque {i}: {b.minutos_descanso} min de descanso; debe estar entre "
                f"{minimo_descanso} y {MAX_DESCANSO}."
            )
    if plan.total > perfil.tiempo_disponible_min:
        errores.append(
            f"El plan dura {plan.total} min y solo hay {perfil.tiempo_disponible_min}."
        )
    sin_cubrir = [t for t in perfil.temas
                  if not any(t in _temas_del_bloque(b.tema, [t]) for b in plan.bloques)]
    if sin_cubrir:
        errores.append(f"Faltan temas por incluir: {', '.join(sin_cubrir)}.")
    if permitir_repetir is None:
        permitir_repetir = len(perfil.temas) < len(plan.bloques)
    if not permitir_repetir:
        repetidos = temas_repetidos(plan, perfil)
        if repetidos:
            errores.append(f"Cada tema va en un solo bloque, y estos salen en varios: {', '.join(repetidos)}. "
                           "No repitas temas: si sobra un bloque, quítalo.")
    _, optimo = estudio_optimo(perfil)
    estudio = sum(b.minutos_estudio for b in plan.bloques)
    if exigir_optimo and estudio < optimo - MAX_SIN_USAR:
        errores.append(
            f"Solo hay {estudio} min de estudio y se pueden conseguir {optimo}: usa menos "
            f"bloques y más largos (hasta {maximo} min cada uno)."
        )
    return errores


def _peticion(perfil: PerfilSesion, apuntes: str | None, errores: list[str] | None,
              peticion: str = "", anterior: Plan | None = None) -> str:
    maximo = duracion_maxima_bloque(perfil)
    texto = (
        "Eres StudyMate, un compañero de estudio que planifica sesiones personalizadas.\n"
        "Reparte la sesión en bloques. Cada bloque tiene: tema, objetivo (una frase "
        "concreta de qué aprender), minutos_estudio, minutos_test y minutos_descanso.\n\n"
        "REGLAS (obligatorias):\n"
        f"- minutos_estudio entre {MIN_ESTUDIO} y {maximo} en cada bloque.\n"
        "- minutos_test = 0 en todos los bloques: el test, si lo hay, va aparte y no cuenta "
        "en el tiempo.\n"
        + ("- Estudia con el ordenador (apuntes en pantalla, ejercicios o código): los "
           "objetivos pueden incluir tareas en el ordenador.\n" if perfil.con_ordenador else "") +
        f"- minutos_descanso = {round(100 * PROPORCION_DESCANSO.get(perfil.cansancio, 0.25))} % de "
        f"minutos_estudio de ese bloque, redondeado, entre {MIN_DESCANSO} y {MAX_DESCANSO} (como en "
        "Pomodoro: 25 de estudio, 5 de descanso). En el último bloque, 0. Nunca más descanso que estudio.\n"
        f"- La suma de todos los minutos no puede pasar de {perfil.tiempo_disponible_min}.\n"
        "- Usa exactamente los nombres de los temas que da el estudiante y que todos "
        "aparezcan. Si hay más temas que bloques, agrupa varios en un bloque "
        "separándolos por comas en 'tema'.\n"
        "- Cada tema va en UN SOLO bloque: no repitas ningún tema en otro bloque (salvo que "
        "haya menos temas que bloques, o que el estudiante pida repasar uno). Si no hay temas "
        "para llenar un bloque, usa menos bloques.\n"
        f"- Aprovecha TODO el tiempo: el mejor reparto es {len(reparto_optimo(perfil))} "
        f"bloque(s) de {', '.join(str(m) for m in reparto_optimo(perfil))} min de estudio "
        f"(en total {sum(reparto_optimo(perfil))} min de estudio). Usa ese número de bloques y "
        "esos minutos.\n"
        "- Si conoce poco el tema, dedica más bloques a los temas nuevos; si solo quiere "
        "repasar, bloques más cortos y variados.\n"
        "- En 'justificacion', explica en 2 o 3 frases, hablándole de tú, por qué el plan es así.\n\n"
        "ESTUDIANTE:\n"
        f"- Tiempo disponible: {perfil.tiempo_disponible_min} min\n"
        f"- Minutos seguidos que aguanta concentrado: {perfil.concentracion_min}\n"
        f"- Cansancio: {NIVELES_CANSANCIO[perfil.cansancio]}\n"
        f"- Conocimiento previo: {NIVELES_CONOCIMIENTO[perfil.conocimiento_previo]}\n"
        f"- Temas: {'; '.join(perfil.temas)}\n"
    )
    if perfil.asignatura:
        texto += f"- Asignatura: {perfil.asignatura}\n"
    if apuntes and apuntes.strip():
        texto += f"\nAPUNTES (para fijar los objetivos):\n\"\"\"\n{apuntes.strip()[:6000]}\n\"\"\"\n"
    if anterior is not None:
        texto += (
            "\nEl estudiante ya ha visto este plan y quiere OTRO distinto:\n"
            + describir_plan(anterior) + "\n"
        )
        if peticion.strip():
            texto += (
                f"Lo que pide cambiar: «{peticion.strip()[:400]}». Hazle caso aunque eso "
                "suponga menos tiempo de estudio o más bloques, pero respetando las demás "
                "reglas (los límites de minutos y el tiempo disponible). En 'justificacion' "
                "cuenta qué has cambiado.\n"
            )
        else:
            texto += "Propón un reparto o unos objetivos diferentes, cumpliendo las reglas.\n"
    if errores:
        texto += (
            "\nTu plan anterior no cumplía las reglas por estos motivos. Corrígelo:\n- "
            + "\n- ".join(errores) + "\n"
        )
    return texto


def _a_plan(datos: dict) -> Plan:
    bloques = [Bloque(**b) for b in datos["bloques"]]
    return Plan(bloques=bloques, justificacion=datos.get("justificacion", "").strip())


def _agrupar(temas: list[str], n: int) -> list[list[str]]:
    """Reparte los temas en n grupos seguidos y lo más parecidos posible."""
    grupos, inicio = [], 0
    for i in range(n):
        fin = round((i + 1) * len(temas) / n)
        grupos.append(temas[inicio:fin] or [temas[i % len(temas)]])
        inicio = fin
    return grupos


def plan_basico(perfil: PerfilSesion, aviso: str | None = None) -> Plan:
    """Plan sin LLM: usa todo el tiempo con bloques parecidos y reparte todos los temas."""
    maximo = duracion_maxima_bloque(perfil)
    test = minutos_test(perfil)
    estudios = reparto_optimo(perfil)
    n = len(estudios)
    descanso = descanso_para(estudios[0], perfil.cansancio)

    grupos = _agrupar(perfil.temas, n)
    bloques = []
    for i, (grupo, estudio) in enumerate(zip(grupos, estudios)):
        tema = ", ".join(grupo)
        bloques.append(Bloque(tema, f"Estudiar {tema}", estudio, test,
                              0 if i == n - 1 else descanso_para(estudio, perfil.cansancio)))
    avisos = [aviso] if aviso else []
    relleno = Plan(bloques, "")
    rellenar(relleno, perfil)
    estudios = [b.minutos_estudio for b in bloques]
    descanso = bloques[0].minutos_descanso if n > 1 else descanso
    notas = []
    if len(perfil.temas) > n:
        notas.append(nota_temas(len(perfil.temas), n))
    notas += notas_test(perfil)
    con_test = f", un test de {test} min" if test else ""
    return Plan(
        bloques=bloques,
        justificacion=(
            f"{n} bloque{'s' if n > 1 else ''} de unos {estudios[0]} min (según tu "
            f"concentración y cansancio){con_test} y {descanso} min de descanso entre bloques "
            "(un descanso corto, proporcional al bloque, como en Pomodoro)."
        ),
        origen="basico",
        avisos=avisos,
        notas=notas,
    )


def notas_test(perfil: PerfilSesion) -> list[str]:
    """Se recuerda que el test va aparte del tiempo de estudio."""
    if perfil.con_test:
        return [f"Al acabar cada bloque hay un test de {perfil.preguntas_test} preguntas. No cuenta en "
                "tu tiempo: lo haces a tu ritmo cuando termina el estudio."]
    return []


def nota_temas(temas: int, bloques: int) -> str:
    return (f"Hay {temas} temas y {bloques} bloque{'s' if bloques > 1 else ''} en el tiempo que "
            "tienes, así que en algún bloque se estudia más de un tema.")


# --- Arreglar el plan del asistente ------------------------------------------------
def _normal(texto: str) -> str:
    """Sin tildes, en minúsculas y solo letras y números (para comparar nombres de temas)."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^0-9a-z]+", " ", sin_tildes.casefold()).split())


def _temas_del_bloque(tema_bloque: str, temas: list[str]) -> list[str]:
    """Qué temas del estudiante aparecen en el 'tema' que ha escrito el asistente.

    Acepta pequeños cambios (tildes, guiones, mayúsculas, un número de más o de menos).
    """
    texto = _normal(tema_bloque)
    trozos = [_normal(t) for t in tema_bloque.split(",")] + [texto]
    encontrados = []
    for t in temas:
        n = _normal(t)
        palabra = re.search(rf"(?<![0-9a-z]){re.escape(n)}(?![0-9a-z])", texto) if n else None
        # Parecido (una letra cambiada…), pero con los mismos números: «Tema 1» no es «Tema 10».
        parecido = any(SequenceMatcher(None, n, trozo).ratio() >= 0.85
                       and re.findall(r"\d+", n) == re.findall(r"\d+", trozo) for trozo in trozos)
        if n and (palabra or parecido):
            encontrados.append(t)
    return encontrados


def reparar_plan(plan: Plan, perfil: PerfilSesion) -> Plan | None:
    """Conserva los temas y objetivos del asistente y pone los mejores tiempos.

    Devuelve None si el plan no se puede aprovechar (ningún bloque reconocible).
    """
    temas = perfil.temas
    unidades = []  # (temas del estudiante, objetivo) de cada bloque del asistente
    usados = set()
    for b in plan.bloques:
        suyos = [t for t in _temas_del_bloque(b.tema, temas) if t not in usados]  # sin repetir
        if suyos:
            usados.update(suyos)
            unidades.append((suyos, b.objetivo.strip() or f"Estudiar {', '.join(suyos)}"))
    if not unidades:
        return None
    cubiertos = {t for suyos, _ in unidades for t in suyos}
    for t in temas:  # los temas que se ha dejado, al bloque con menos temas
        if t not in cubiertos:
            i = min(range(len(unidades)), key=lambda k: len(unidades[k][0]))
            unidades[i] = (unidades[i][0] + [t], unidades[i][1])

    estudios = reparto_optimo(perfil)
    n = len(estudios)
    while len(unidades) > n:  # sobran bloques: se juntan los dos seguidos con menos temas
        i = min(range(len(unidades) - 1), key=lambda k: len(unidades[k][0]) + len(unidades[k + 1][0]))
        (a, oa), (b, ob) = unidades[i], unidades[i + 1]
        unidades[i:i + 2] = [(a + [t for t in b if t not in a], f"{oa} {ob}")]
    while len(unidades) < n:  # faltan: se parte el que tiene más temas, o se repasa uno
        i = max(range(len(unidades)), key=lambda k: len(unidades[k][0]))
        suyos, objetivo = unidades[i]
        if len(suyos) > 1:
            mitad = len(suyos) // 2
            unidades[i:i + 1] = [(suyos[:mitad], objetivo), (suyos[mitad:], objetivo)]
        else:
            unidades.insert(i + 1, (suyos, f"Repasar y practicar {suyos[0]}"))

    test, descanso = minutos_test(perfil), descanso_para(estudios[0], perfil.cansancio)
    bloques = [Bloque(", ".join(suyos), objetivo, estudio, test,
                      0 if i == n - 1 else descanso_para(estudio, perfil.cansancio))
               for i, ((suyos, objetivo), estudio) in enumerate(zip(unidades, estudios))]
    mismos_tiempos = [b.minutos_estudio for b in plan.bloques] == estudios
    justificacion = plan.justificacion if mismos_tiempos else (
        f"{n} bloque{'s' if n > 1 else ''} de unos {estudios[0]} min, según tu concentración y "
        f"cansancio{f', con un test de {test} min' if test else ''}"
        f"{f' y {descanso} min de descanso entre bloques' if n > 1 else ''}. Los temas y objetivos "
        "son los que ha propuesto el asistente.")
    arreglado = Plan(bloques, justificacion, origen="llm")
    rellenar(arreglado, perfil)
    if len(temas) > n:
        arreglado.notas.append(nota_temas(len(temas), n))
    arreglado.notas += notas_test(perfil)
    return arreglado if not validar_plan(arreglado, perfil) else None


def generar_plan(
    perfil: PerfilSesion,
    consultar_modelo: Callable[[str], dict] | None = None,
    apuntes: str | None = None,
    reintentos: int = 1,
    peticion: str = "",
    anterior: Plan | None = None,
) -> Plan:
    """Genera el plan con el LLM, lo valida y, si hace falta, usa el plan básico.

    `consultar_modelo(peticion) -> dict` devuelve el JSON del plan. Por defecto usa Groq.
    Con `anterior` se pide OTRO plan (botón «Pedir otro plan»), con la `peticion` del
    estudiante si ha escrito qué cambiar. Si no se consigue, se mantiene el anterior.
    """
    otro = anterior is not None
    from studymate.llm.cliente_groq import ErrorConexionLLM, consultar_json

    if consultar_modelo is None:
        def consultar_modelo(peticion: str) -> dict:
            return consultar_json(peticion, ESQUEMA_PLAN, "plan_studymate", temperatura=0.3)

    errores: list[str] | None = None
    for _ in range(reintentos + 1):
        try:
            plan = _a_plan(consultar_modelo(_peticion(perfil, apuntes, errores, peticion, anterior)))
        except ErrorConexionLLM as error:
            if otro:
                return _mismo_plan(anterior, f"No se ha podido pedir otro plan ({error}). Sigue el anterior.")
            return plan_basico(perfil, f"No se ha podido usar el asistente ({error}). Se usa un plan básico.")
        except (KeyError, TypeError, ValueError) as error:
            errores = [f"La respuesta no tenía el formato pedido ({error})."]
            continue
        if not quiere_repetir(peticion) and len(perfil.temas) >= len(plan.bloques):
            quitar_repetidos(plan, perfil)  # si el asistente repite un tema, se quita del bloque que sobra
        if not re.search(r"descans|pausa", peticion, re.IGNORECASE):
            fijar_descansos(plan, perfil)  # los descansos los pone la aplicación, con la regla de arriba
        errores = validar_plan(plan, perfil, exigir_optimo=not peticion.strip(),
                               permitir_repetir=True if quiere_repetir(peticion) else None)
        if not errores:
            for b in plan.bloques:  # los temas, con el nombre exacto del estudiante
                suyos = _temas_del_bloque(b.tema, perfil.temas)
                if suyos:
                    b.tema = ", ".join(suyos)
            if len(perfil.temas) > len(plan.bloques):
                plan.notas.append(nota_temas(len(perfil.temas), len(plan.bloques)))
            plan.notas += notas_test(perfil)
            if peticion.strip():
                plan.notas.insert(0, f"Hecho a partir de lo que pediste: «{peticion.strip()[:120]}».")
            else:
                rellenar(plan, perfil)  # sin peticiones, que no sobre ni un minuto
            return plan
        # Si ha pedido algo concreto, «reparar» pondría los tiempos de siempre y desharía
        # lo que pidió: se reintenta y, si no, se queda el plan anterior.
        arreglado = None if peticion.strip() else reparar_plan(plan, perfil)
        if arreglado is not None:
            return arreglado
        print("[plan] El plan del asistente no vale:", "; ".join(errores), file=sys.stderr)
    if otro:
        return _mismo_plan(anterior, "El asistente no ha dado un plan nuevo que cumpla las reglas. "
                                     "Sigue el anterior: puedes editarlo manualmente.")
    return plan_basico(
        perfil, "El asistente no ha dado un plan válido: se usa un plan básico."
    )


def _mismo_plan(anterior: Plan, aviso: str) -> Plan:
    """El plan anterior tal cual, con un aviso de por qué no ha cambiado."""
    return Plan([Bloque(**vars(b)) for b in anterior.bloques], anterior.justificacion,
                origen=anterior.origen, avisos=[aviso], notas=list(anterior.notas))


def ajustar_plan(plan: Plan, perfil: PerfilSesion) -> list[str]:
    """Comprueba un plan editado a mano. Solo hay dos límites: ningún bloque pasa de lo
    que aguantas concentrado y el total (estudio + descansos) cabe en tu tiempo.

    Los minutos los pone el estudiante como quiera (desde 1). Los bloques que deja en
    0 min de estudio se quitan, y tras el último bloque no hay descanso.
    """
    plan.bloques = [b for b in plan.bloques if b.minutos_estudio > 0]
    if not plan.bloques:
        return ["Pon minutos de estudio al menos en un bloque."]
    plan.bloques[-1].minutos_descanso = 0
    errores = []
    maximo = maximo_a_mano(perfil)
    for i, b in enumerate(plan.bloques, start=1):
        if b.minutos_estudio > maximo:
            errores.append(f"Bloque {i}: {b.minutos_estudio} min de estudio; como mucho {maximo} "
                           "(lo que aguantas concentrado).")
        if b.minutos_descanso < 0:
            errores.append(f"Bloque {i}: el descanso no puede ser negativo.")
    if plan.total > perfil.tiempo_disponible_min:
        errores.append(f"El plan dura {plan.total} min y tienes {perfil.tiempo_disponible_min}.")
    return errores


def describir_plan(plan: Plan) -> str:
    """Texto del plan para mostrarlo en consola (y revisarlo antes de empezar, RF9)."""
    lineas = []
    for aviso in plan.avisos:
        lineas.append(f"⚠ {aviso}")
    for i, b in enumerate(plan.bloques, start=1):
        test = f" + {b.minutos_test} min test" if b.minutos_test else ""
        descanso = f" + {b.minutos_descanso} min descanso" if b.minutos_descanso else ""
        lineas.append(
            f"{i}. {b.tema}: {b.minutos_estudio} min estudio{test}{descanso}"
            f"\n   Objetivo: {b.objetivo}"
        )
    lineas.append(f"Total: {plan.total} min")
    if plan.justificacion:
        lineas.append(f"\n{plan.justificacion}")
    return "\n".join(lineas)

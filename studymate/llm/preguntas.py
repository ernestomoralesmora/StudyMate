"""Preguntas tipo test con el LLM (RF de los tests: opciones A, B y C).

El número de preguntas lo elige el estudiante (5, 10, 15… o el que escriba,
entre MIN_PREGUNTAS y MAX_PREGUNTAS; por defecto NUM_PREGUNTAS). Para que el
modelo no se pierda con tests largos, se piden de POR_PETICION en POR_PETICION.

El modelo a veces devuelve alguna pregunta mal formada (dos opciones iguales,
cuatro opciones, sin explicación…). En vez de tirar el test entero:

La respuesta correcta se pide como TEXTO, junto con su explicación y antes que las dos
incorrectas. Antes se pedía la letra, y a veces el modelo marcaba una letra que no
era la de la explicación. Las letras las pone la aplicación (repartir_correctas).

1. Se arreglan los fallos sin importancia (espacios, opciones que empiezan por «A.»).
2. Las preguntas que siguen mal se descartan.
3. Si faltan preguntas, se piden solo las que faltan (como mucho MAX_INTENTOS veces).

Solo si tras esos intentos no hay las preguntas pedidas, se avisa del error.
"""

import json
import random
import re
from collections.abc import Callable

NUM_PREGUNTAS = 10  # preguntas del test si no se elige otra cosa
MIN_PREGUNTAS = 5
MAX_PREGUNTAS = 50
OPCIONES_PREGUNTAS = (5, 10, 15, 20, 25, 30)  # las que salen en la lista (se puede escribir otra)
POR_PETICION = 10   # preguntas como mucho en cada petición al modelo
MAX_INTENTOS = 3    # peticiones de sobra para reponer las que salgan mal
LETRAS = ("A", "B", "C")

_PREFIJO = re.compile(r"^\s*[\(\[]?[ABCabc][\)\]\.:\-]\s+")  # «A. », «b) », «(C) »…


def _texto(valor) -> str:
    return " ".join(valor.split()) if isinstance(valor, str) else ""


def normalizar(pregunta) -> dict | None:
    """Devuelve la pregunta arreglada o None si no se puede usar."""
    if not isinstance(pregunta, dict):
        return None
    enunciado, explicacion = _texto(pregunta.get("enunciado")), _texto(pregunta.get("explicacion"))
    if "respuesta_correcta" in pregunta:  # formato actual: la buena como texto y dos incorrectas
        incorrectas = pregunta.get("incorrectas")
        if not isinstance(incorrectas, list):
            return None
        opciones = [pregunta.get("respuesta_correcta"), *incorrectas]
        correcta = "A"  # de momento la primera; repartir_correctas la cambia de sitio
    else:  # formato antiguo: tres opciones y la letra de la correcta
        opciones = pregunta.get("opciones")
        correcta = _texto(pregunta.get("correcta")).upper()[:1]
    if not enunciado or not explicacion or correcta not in LETRAS:
        return None
    if not isinstance(opciones, list) or len(opciones) != 3:
        return None
    opciones = [_PREFIJO.sub("", _texto(o)) for o in opciones]
    if not all(opciones) or len({o.casefold() for o in opciones}) != 3:
        return None  # dos opciones iguales: no se sabría cuál es la buena
    if enunciado.casefold() in {o.casefold() for o in opciones}:
        return None
    return {"enunciado": enunciado, "opciones": opciones, "correcta": correcta,
            "explicacion": explicacion}


def repartir_correctas(preguntas: list[dict], azar: random.Random | None = None) -> list[dict]:
    """Coloca la respuesta correcta en A, B o C de forma repartida.

    Los modelos suelen poner casi siempre la correcta en la A. Aquí se decide antes
    cuántas veces toca cada letra (lo más parecido posible: con 10 preguntas, 4-3-3),
    se barajan esas letras y se mueve la opción correcta a la que le toca. Las otras
    dos opciones también se barajan.
    """
    azar = azar or random.Random()
    letras = [LETRAS[i % len(LETRAS)] for i in range(len(preguntas))]
    azar.shuffle(letras)
    repartidas = []
    for pregunta, letra in zip(preguntas, letras):
        opciones = pregunta["opciones"]
        buena = opciones[LETRAS.index(pregunta["correcta"])]
        otras = [o for i, o in enumerate(opciones) if LETRAS[i] != pregunta["correcta"]]
        azar.shuffle(otras)
        otras.insert(LETRAS.index(letra), buena)
        repartidas.append({**pregunta, "opciones": otras, "correcta": letra})
    return repartidas


def _peticion(apuntes: str, cuantas: int, ya_hechas: list[dict]) -> str:
    peticion = (
        f"Genera {cuantas} preguntas tipo test basadas únicamente en los apuntes. "
        'Devuelve un objeto JSON con una clave "preguntas" que contiene el array, sin Markdown. '
        "Cada pregunta debe tener, en este orden: 'enunciado'; 'respuesta_correcta' (el TEXTO "
        "de la única respuesta correcta según los apuntes); 'explicacion' (por qué esa respuesta "
        "es la correcta, con el contenido de los apuntes, sin mencionar letras); e 'incorrectas' "
        "(EXACTAMENTE dos textos falsos pero creíbles, distintos entre sí y de la correcta). "
        "No pongas letras delante de las respuestas.\n\n"
        "La respuesta correcta y su explicación deben coincidir exactamente, y ninguna "
        "incorrecta puede ser también verdadera según los apuntes. "
        "Respeta distinciones como antes, durante y después. "
        "Reparte las preguntas entre distintos conceptos de los apuntes.\n\n"
    )
    if ya_hechas:
        peticion += ("No repitas estas preguntas, que ya están hechas:\n"
                     + "\n".join(f"- {p['enunciado']}" for p in ya_hechas) + "\n\n")
    return peticion + f"APUNTES:\n{apuntes}"


def generar_preguntas(
    apuntes: str,
    consultar_modelo: Callable[[str], str],
    cuantas: int = NUM_PREGUNTAS,
) -> list[dict]:
    """Genera y valida `cuantas` preguntas sobre unos apuntes."""
    apuntes = apuntes.strip()
    if not apuntes:
        raise ValueError("El bloque de apuntes está vacío.")
    cuantas = max(MIN_PREGUNTAS, min(MAX_PREGUNTAS, int(cuantas)))

    validas: list[dict] = []
    ultimo_fallo = ""
    # Una petición por cada tanda de POR_PETICION y MAX_INTENTOS - 1 de sobra para reponer.
    peticiones = -(-cuantas // POR_PETICION) + MAX_INTENTOS - 1
    for _ in range(peticiones):
        faltan = min(POR_PETICION, cuantas - len(validas))
        try:
            recibidas = json.loads(consultar_modelo(_peticion(apuntes, faltan, validas)))
        except json.JSONDecodeError:
            ultimo_fallo = "el modelo no devolvió un JSON válido"
            continue
        if not isinstance(recibidas, list):
            ultimo_fallo = "el modelo no devolvió una lista de preguntas"
            continue
        vistas = {p["enunciado"].casefold() for p in validas}
        for pregunta in recibidas:
            buena = normalizar(pregunta)
            if buena is None:
                ultimo_fallo = "alguna pregunta venía mal formada"
            elif buena["enunciado"].casefold() not in vistas:
                validas.append(buena)
                vistas.add(buena["enunciado"].casefold())
        if len(validas) >= cuantas:
            return repartir_correctas(validas[:cuantas])

    raise ValueError(f"El asistente solo ha preparado bien {len(validas)} de {cuantas} "
                     f"preguntas ({ultimo_fallo or 'faltaban preguntas'}).")

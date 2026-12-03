"""Prueba de las preguntas tipo test sin conexión (el modelo es una función falsa).

    python -m studymate.llm.pruebas.prueba_preguntas
"""

import json

from studymate.llm.preguntas import NUM_PREGUNTAS, generar_preguntas, normalizar


def ok(condicion, texto):
    assert condicion, texto
    print(f"  ✓ {texto}")


def pregunta(i, opciones=None, correcta="A"):
    return {"enunciado": f"¿Pregunta {i}?", "opciones": opciones or [f"Sí {i}", f"No {i}", f"Quizá {i}"],
            "correcta": correcta, "explicacion": "Porque lo dicen los apuntes."}


def modelo(respuestas):
    """Devuelve las respuestas en orden y guarda las peticiones."""
    pedidas = []

    def consultar(peticion):
        pedidas.append(peticion)
        return json.dumps(respuestas[len(pedidas) - 1])
    return consultar, pedidas


def main():
    print("Arreglar o descartar preguntas")
    ok(normalizar(pregunta(1, ["A. Uno", "B) Dos", "(C) Tres"]))["opciones"] == ["Uno", "Dos", "Tres"],
       "se quita la letra que el modelo pone delante")
    ok(normalizar(pregunta(1, ["Uno", "uno ", "Dos"])) is None, "dos opciones iguales: se descarta")
    ok(normalizar(pregunta(1, ["Uno", "Dos", "Tres", "Cuatro"])) is None, "cuatro opciones: se descarta")
    ok(normalizar(pregunta(1, correcta="D")) is None, "la correcta tiene que ser A, B o C")
    ok(normalizar(pregunta(1, correcta=" b"))["correcta"] == "B", "«b» vale como B")

    print("\nPedir solo las que faltan")
    primera = [pregunta(i) for i in range(8)] + [pregunta(8, ["X", "X", "Y"]), pregunta(9, ["X", "Y"])]
    segunda = [pregunta(20), pregunta(21)]
    consultar, pedidas = modelo([primera, segunda])
    preguntas = generar_preguntas("Apuntes de física.", consultar)
    ok(len(preguntas) == NUM_PREGUNTAS and len(pedidas) == 2, "2 mal: se piden otras 2 y sale el test")
    ok("Genera 2 preguntas" in pedidas[1] and "¿Pregunta 0?" in pedidas[1], "y sin repetir las que ya hay")

    consultar, pedidas = modelo([[pregunta(i) for i in range(12)]])
    ok(len(generar_preguntas("Apuntes.", consultar)) == NUM_PREGUNTAS, "si sobran, se usan 10")

    malas = [pregunta(i, ["X", "X", "Y"]) for i in range(10)]
    consultar, pedidas = modelo([malas, malas, malas])
    try:
        generar_preguntas("Apuntes.", consultar)
        raise AssertionError("debería fallar")
    except ValueError as error:
        ok("0 de 10" in str(error) and len(pedidas) == 3, "si siempre vienen mal, avisa tras 3 intentos")

    print("\nTests del tamaño que elija el estudiante")
    consultar, pedidas = modelo([[pregunta(i) for i in range(10)]])
    ok(len(generar_preguntas("Apuntes.", consultar, 5)) == 5 and "Genera 5 preguntas" in pedidas[0],
       "de 5: se piden 5")
    tandas = [[pregunta(i) for i in range(k, k + 10)] for k in (0, 10, 20)]
    consultar, pedidas = modelo(tandas)
    preguntas = generar_preguntas("Apuntes.", consultar, 25)
    ok(len(preguntas) == 25 and len(pedidas) == 3, "de 25: en tres peticiones (10 + 10 + 5)")
    ok("Genera 5 preguntas" in pedidas[2] and "¿Pregunta 19?" in pedidas[2], "la última pide solo 5, sin repetir")
    ok(len({p["enunciado"] for p in preguntas}) == 25, "todas distintas")
    consultar, _ = modelo([[pregunta(i) for i in range(10)]])
    ok(len(generar_preguntas("Apuntes.", consultar, 1)) == 5, "por debajo del mínimo se hacen 5")
    print("\nFormato actual: la correcta como texto (no como letra)")
    nueva = normalizar({"enunciado": "¿Capital de Francia?", "respuesta_correcta": "París",
                        "explicacion": "Lo dicen los apuntes.", "incorrectas": ["Roma", "Lyon"]})
    ok(nueva["opciones"][0] == "París" and nueva["correcta"] == "A", "la correcta es la respuesta_correcta")
    ok(normalizar({"enunciado": "¿X?", "respuesta_correcta": "Sí", "explicacion": "e",
                   "incorrectas": ["Sí", "No"]}) is None, "una incorrecta igual a la correcta se descarta")
    ok(normalizar({"enunciado": "¿X?", "respuesta_correcta": "Sí", "explicacion": "e",
                   "incorrectas": ["No"]}) is None, "hacen falta dos incorrectas")
    consultar, _ = modelo([[{"enunciado": f"¿P{i}?", "respuesta_correcta": f"bien{i}", "explicacion": "e",
                             "incorrectas": [f"mal{i}", f"peor{i}"]} for i in range(10)]])
    hechas = generar_preguntas("Apuntes.", consultar, 10)
    ok(all(p["opciones"]["ABC".index(p["correcta"])] == f"bien{i}" for i, p in enumerate(hechas)),
       "tras repartir las letras, la correcta sigue siendo la buena")

    print("\nLa correcta se reparte entre A, B y C")
    from collections import Counter
    import random
    from studymate.llm.preguntas import repartir_correctas
    todas_a = [{"enunciado": f"P{i}", "opciones": [f"bien{i}", f"mal{i}", f"peor{i}"], "correcta": "A",
                "explicacion": "x"} for i in range(10)]
    repartidas = repartir_correctas(todas_a, random.Random(1))
    cuenta = Counter(p["correcta"] for p in repartidas)
    ok(sorted(cuenta.values()) == [3, 3, 4], f"con 10 preguntas, 4-3-3 ({dict(cuenta)})")
    ok(all(p["opciones"]["ABC".index(p["correcta"])] == f"bien{i}" for i, p in enumerate(repartidas)),
       "la correcta sigue siendo la misma opción, solo cambia de letra")
    ok(all(sorted(p["opciones"]) == sorted(q["opciones"]) for p, q in zip(repartidas, todas_a)),
       "no se pierde ninguna opción")
    print("\nTodas las pruebas pasan.")


if __name__ == "__main__":
    main()

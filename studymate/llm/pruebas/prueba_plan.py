"""Pruebas del cuestionario y del plan SIN conexión (respuestas de Groq inventadas).

Uso:  python -m studymate.llm.pruebas.prueba_plan
"""

from studymate.llm.cliente_groq import ErrorConexionLLM
from studymate.llm.cuestionario import PerfilSesion
from studymate.llm.plan import (
    descanso_para,
    _a_plan,
    preguntas_por_test,
    temas_repetidos,
    estudio_optimo,
    describir_plan,
    duracion_maxima_bloque,
    _temas_del_bloque,
    generar_plan,
    plan_basico,
    validar_plan,
)


MINUTOS_TEST = 0  # el test va aparte del tiempo del plan


def perfil(**cambios) -> PerfilSesion:
    datos = dict(
        tiempo_disponible_min=45,
        concentracion_min=20,
        cansancio=2,
        temas=["Tema 1", "Tema 2"],
        con_test=True,
    )
    datos.update(cambios)
    return PerfilSesion(**datos)


def bloque(tema, estudio, descanso=5, test=MINUTOS_TEST):
    return {"tema": tema, "objetivo": f"Entender {tema}", "minutos_estudio": estudio,
            "minutos_test": test, "minutos_descanso": descanso}


def comprobar(condicion: bool, mensaje: str) -> None:
    assert condicion, mensaje
    print(f"  ✓ {mensaje}")


def main() -> None:
    print("Cuestionario")
    try:
        perfil(tiempo_disponible_min=5)
        comprobar(False, "rechaza un tiempo disponible de 5 min")
    except ValueError:
        comprobar(True, "rechaza un tiempo disponible de 5 min")
    try:
        perfil(temas=["  ", ""])
        comprobar(False, "rechaza una sesión sin temas")
    except ValueError:
        comprobar(True, "rechaza una sesión sin temas")
    comprobar(perfil(dispositivos_permitidos=["tablet"]).clases_permitidas == {"cell phone"},
              "la tablet permitida se traduce a la clase COCO de la detección")
    comprobar(duracion_maxima_bloque(perfil(cansancio=5)) == 14,
              "muy cansado: bloques de 14 min en vez de 20")

    print("\nPlan válido del LLM")
    p = perfil()
    valido = {"bloques": [bloque("Tema 1", 20), bloque("Tema 2", 20, 0)],
              "justificacion": "Dos bloques de 20 min."}
    plan = generar_plan(p, lambda _: valido)
    comprobar(plan.origen == "llm" and plan.total == 43
              and [(b.minutos_estudio, b.minutos_descanso) for b in plan.bloques] == [(20, 3), (20, 0)],
              "se acepta con cifras redondas: 20 + 3 de descanso + 20")

    print("\nTiempos mal: se arreglan sin volver a preguntar (se quedan sus temas y objetivos)")
    peticiones = []
    mal_sumado = {"bloques": [{**bloque("Tema 1", 45), "objetivo": "Entender el tema 1"},
                              bloque("Tema 2", 30, 0)], "justificacion": "x"}
    plan = generar_plan(p, lambda pet: (peticiones.append(pet), mal_sumado)[1])
    comprobar(plan.origen == "llm" and not plan.avisos and len(peticiones) == 1,
              "plan del asistente, sin aviso y con una sola petición")
    comprobar([b.minutos_estudio for b in plan.bloques] == [20, 20] and plan.bloques[0].objetivo
              == "Entender el tema 1" and not validar_plan(plan, p), "tiempos óptimos y su objetivo")

    print("\nNombres de temas algo cambiados (tildes, guiones, mayúsculas)")
    pt = perfil(temas=["T1 DSSII Introducción26-27", "T2 Nuevas tendencias"])
    cambiados = {"bloques": [bloque("t1 dssii introduccion 26-27", 20), bloque("T2: nuevas tendencias", 20, 0)],
                 "justificacion": "x"}
    plan = generar_plan(pt, lambda _: cambiados)
    comprobar(plan.origen == "llm" and plan.bloques[0].tema == "T1 DSSII Introducción26-27",
              "se reconocen y se escriben con su nombre exacto")

    print("\nSobran bloques o se olvida un tema")
    p3 = perfil(temas=["A", "B", "C"])
    muchos = {"bloques": [bloque("A", 10), bloque("B", 10), bloque("C", 10, 0)], "justificacion": "x"}
    plan = generar_plan(p3, lambda _: muchos)
    comprobar(len(plan.bloques) == 2 and not validar_plan(plan, p3) and plan.notas,
              "3 temas en 2 bloques: se juntan y sale una nota (no un aviso)")
    olvido = {"bloques": [bloque("A", 20), bloque("B", 20, 0)], "justificacion": "x"}
    plan = generar_plan(p3, lambda _: olvido)
    comprobar("C" in ", ".join(b.tema for b in plan.bloques) and not validar_plan(plan, p3),
              "el tema olvidado se añade a un bloque")

    print("\nTemas irreconocibles: se le pide que lo corrija y, si no, plan básico")
    respuestas = iter([{"bloques": [bloque("Otra cosa", 20, 0)], "justificacion": "x"}, valido])
    peticiones = []
    plan = generar_plan(p, lambda pet: (peticiones.append(pet), next(respuestas))[1])
    comprobar(plan.origen == "llm" and "Corrígelo" in peticiones[1],
              "la segunda petición incluye los errores y se acepta el plan corregido")
    malo = {"bloques": [bloque("Otra cosa", 90, 0)], "justificacion": "x"}
    plan = generar_plan(p, lambda _: malo)
    comprobar(plan.origen == "basico" and plan.avisos, "se usa el plan básico con un aviso")

    print("\nSin conexión")
    def sin_red(_):
        raise ErrorConexionLLM("sin red")
    plan = generar_plan(p, sin_red)
    comprobar(plan.origen == "basico" and "sin red" in plan.avisos[0],
              "se usa el plan básico y el aviso explica el motivo")

    print("\nPlan básico en varios casos (con y sin test)")
    for t, c, k in [(60, 20, 2), (25, 25, 1), (120, 45, 4), (10, 5, 3), (480, 120, 5),
                    (37, 13, 3), (20, 10, 1), (100, 20, 1)]:
        for con_test in (True, False):
            pf = perfil(tiempo_disponible_min=t, concentracion_min=c, cansancio=k,
                        con_test=con_test)
            pb = plan_basico(pf)
            errores = validar_plan(pb, pf)
            comprobar(not errores and pb.total <= t,
                      f"{t} min, concentración {c}, cansancio {k}, "
                      f"{'con' if con_test else 'sin'} test: {len(pb.bloques)} bloques, "
                      f"{pb.total} min, válido {errores or ''}")

    print("\nDescansos cortos: 2 min hasta 19 de estudio y 1 más cada 10 min")
    comprobar(descanso_para(6) == 2 and descanso_para(15) == 2 and descanso_para(19) == 2, "hasta 19 min → 2")
    comprobar(descanso_para(20) == 3 and descanso_para(25) == 3 and descanso_para(30) == 4
              and descanso_para(45) == 5, "20-29 → 3, 30-39 → 4, 40-49 → 5")
    comprobar(descanso_para(200) == 10, "nunca más de 10")
    for k in range(1, 6):
        for estudio in range(5, 121):
            assert descanso_para(estudio, k) <= estudio, (estudio, k)
    comprobar(True, "nunca más descanso que estudio")
    cansado = perfil(tiempo_disponible_min=45, concentracion_min=10, cansancio=5,
                     temas=["T1", "T2", "T3", "T4"])
    caso = {"bloques": [bloque("T1, T2", 6, 10), bloque("T3", 6, 10), bloque("T4", 6, 0)],
            "justificacion": "x"}
    plan = generar_plan(cansado, lambda _: caso)
    comprobar(all(b.minutos_descanso <= b.minutos_estudio for b in plan.bloques),
              f"el caso de la captura (6 de estudio y 10 de descanso) ya no sale: "
              f"{[(b.minutos_estudio, b.minutos_descanso) for b in plan.bloques]}")

    print("\nSe aprovechan todos los minutos")
    p30 = perfil(tiempo_disponible_min=30, concentracion_min=10, cansancio=5,
                 temas=["T1", "T2", "T3", "T4"])
    corto = {"bloques": [bloque("T1, T2", 7, 2), bloque("T3", 7, 2), bloque("T4", 7, 0)],
             "justificacion": "x"}
    plan = generar_plan(p30, lambda _: corto)
    comprobar([(b.minutos_estudio, b.minutos_descanso) for b in plan.bloques] == [(6, 2)] * 3 + [(6, 0)]
              and plan.total == 30 and [b.tema for b in plan.bloques] == ["T1", "T2", "T3", "T4"],
              "captura del 10/12: 3 bloques de 7 (25 min) → 4 de 6, un tema en cada uno (30 justos)")
    dos_horas = plan_basico(perfil(tiempo_disponible_min=120, concentracion_min=25, cansancio=3,
                                   temas=["T1", "T2", "T3"]))
    comprobar([(b.minutos_estudio, b.minutos_descanso) for b in dos_horas.bloques] == [(20, 3)] * 4 + [(20, 0)],
              "2 h y 25 min de concentración: 5 bloques de 20 (antes salían 10 de 10)")
    cansado = plan_basico(perfil(tiempo_disponible_min=120, concentracion_min=25, cansancio=5,
                                 temas=["T1", "T2", "T3"]))
    comprobar([(b.minutos_estudio, b.minutos_descanso) for b in cansado.bloques] == [(15, 2)] * 6 + [(15, 0)],
              "captura del 14/12 (2 h, 25 de concentración, muy cansado): 7 bloques de 15 con "
              "descansos de 2 (antes 16 y 15 min)")
    p15 = perfil(tiempo_disponible_min=15, concentracion_min=15, cansancio=5, temas=["T1", "T2", "T3", "T4"])
    dos = {"bloques": [bloque("T1, T2", 8, 2), bloque("T3, T4", 5, 0)], "justificacion": "x"}
    plan = generar_plan(p15, lambda _: dos)
    comprobar([(b.minutos_estudio, b.minutos_descanso) for b in plan.bloques] == [(7, 2), (6, 0)],
              "vídeo del 17/12: el asistente hace 2 bloques de 8 y 5 min → 7 y 6 (lo más iguales posible)")
    justos = sobran = redondos = 0
    for t in range(10, 181):
        for c in (10, 15, 20, 25, 30, 45, 60):
            for k in (1, 3, 5):
                if c > t:
                    continue
                q = perfil(tiempo_disponible_min=t, concentracion_min=c, cansancio=k)
                b = plan_basico(q)
                assert not validar_plan(b, q), (t, c, k)
                assert all(x.minutos_descanso in (0, descanso_para(x.minutos_estudio)) for x in b.bloques), (t, c, k)
                assert all(x.minutos_descanso <= x.minutos_estudio for x in b.bloques), (t, c, k)
                assert t - b.total <= 20, (t, c, k)
                justos += t - b.total <= 10
                sobran += t - b.total > 10
                redondos += all(x.minutos_estudio < 10 or x.minutos_estudio % 5 == 0 for x in b.bloques)
    total = justos + sobran
    comprobar(justos / total > 0.85 and redondos / total > 0.9,
              f"de {total} combinaciones, {redondos} tienen bloques redondos y {justos} dejan "
              "10 min o menos sin planificar (nunca más de 20)")

    print("\nCaso de Pablo: 20 min, 10 de concentración, sin test")
    p20 = perfil(tiempo_disponible_min=20, concentracion_min=10, cansancio=1,
                 temas=["1", "2"], con_test=False)
    pb = plan_basico(p20)
    comprobar(sum(b.minutos_estudio for b in pb.bloques) == 18, "18 min de estudio en 20 (9 + 2 de descanso + 9)")

    print("\n70 min y 20 de concentración, con test: 2 bloques de 20 mejor que 3 de 12")
    pb = plan_basico(perfil())
    comprobar([b.minutos_estudio for b in pb.bloques] == [20, 20], "2 bloques de 20 min (40 de estudio)")
    print(describir_plan(pb))

    print("\nPedir otro plan y ajustarlo a mano")
    from studymate.llm.plan import ajustar_plan
    p = perfil()
    anterior = plan_basico(p)
    pedidas = []

    def modelo_corto(peticion):
        pedidas.append(peticion)
        return {"bloques": [{"tema": t, "objetivo": "o", "minutos_estudio": 10, "minutos_test": 0,
                             "minutos_descanso": 3} for t in p.temas], "justificacion": "Bloques cortos."}
    otro = generar_plan(p, modelo_corto, peticion="bloques más cortos", anterior=anterior)
    comprobar("bloques más cortos" in pedidas[0] and "OTRO distinto" in pedidas[0],
              "la petición y el plan anterior llegan al asistente")
    comprobar([b.minutos_estudio for b in otro.bloques] == [10] * len(p.temas) and not otro.avisos,
              "se respeta lo pedido aunque haya menos estudio que el máximo posible")

    def modelo_roto(_peticion):
        return {"bloques": [{"tema": "X", "objetivo": "o", "minutos_estudio": 99, "minutos_test": 0,
                             "minutos_descanso": 3}], "justificacion": ""}
    igual = generar_plan(p, modelo_roto, peticion="otro", anterior=anterior)
    comprobar([b.minutos_estudio for b in igual.bloques] == [b.minutos_estudio for b in anterior.bloques]
              and igual.avisos, "si el asistente no da uno válido, se queda el anterior con un aviso")
    a_mano = plan_basico(p)
    a_mano.bloques[0].minutos_estudio = 2
    a_mano.bloques[0].minutos_descanso = 1
    comprobar(not ajustar_plan(a_mano, p), "a mano se pone el tiempo que se quiera (2 min y 1 de descanso)")
    a_mano.bloques[0].minutos_estudio = 60
    comprobar(any("lo que aguantas concentrado" in e for e in ajustar_plan(a_mano, p)),
              "pero no pasar de lo que aguanta concentrado")
    a_mano.bloques[0].minutos_estudio = 10
    a_mano.bloques[0].minutos_descanso = p.tiempo_disponible_min
    comprobar(any("tienes" in e for e in ajustar_plan(a_mano, p)), "ni del tiempo que tiene")
    cansado = perfil(concentracion_min=10, cansancio=5)
    a_mano_cansado = plan_basico(cansado)
    for b in a_mano_cansado.bloques:
        b.minutos_estudio = 0
    a_mano_cansado.bloques[0].minutos_estudio = 10
    comprobar(not ajustar_plan(a_mano_cansado, cansado),
              "a mano manda la concentración que dijo (10 min), aunque esté cansado")
    vacio = plan_basico(p)
    n = len(vacio.bloques)
    for b in vacio.bloques:
        b.minutos_estudio = b.minutos_descanso = 0
    vacio.bloques[0].minutos_estudio = 8
    vacio.bloques[0].minutos_descanso = 4
    comprobar(not ajustar_plan(vacio, p) and len(vacio.bloques) == 1 and vacio.bloques[0].minutos_descanso == 0,
              f"los bloques que se dejan en 0 min se quitan ({n} → 1) y el último no tiene descanso")
    todo_cero = plan_basico(p)
    for b in todo_cero.bloques:
        b.minutos_estudio = 0
    comprobar(ajustar_plan(todo_cero, p) == ["Pon minutos de estudio al menos en un bloque."],
              "con todo en 0, pide minutos")

    print("\nNo se repiten temas")
    p4 = perfil(tiempo_disponible_min=45, concentracion_min=10,
                temas=["T1 DSSII Introducción", "T2 Nuevas tendencias", "T3 Metodologías", "T4 Evaluación"])

    def modelo_repite(_peticion):
        return {"bloques": [
            {"tema": "T1 DSSII Introducción, T2 Nuevas tendencias", "objetivo": "a", "minutos_estudio": 7,
             "minutos_test": 0, "minutos_descanso": 10},
            {"tema": "T3 Metodologías, T4 Evaluación", "objetivo": "b", "minutos_estudio": 7,
             "minutos_test": 0, "minutos_descanso": 5},
            {"tema": "T1 DSSII Introducción", "objetivo": "c", "minutos_estudio": 5,
             "minutos_test": 0, "minutos_descanso": 0}], "justificacion": "j"}
    sin = generar_plan(p4, modelo_repite, peticion="descansos más largos", anterior=plan_basico(p4))
    comprobar(len(sin.bloques) == 2 and not temas_repetidos(sin, p4),
              "el bloque que solo repetía el tema 1 se quita (caso de Pablo)")
    con = generar_plan(p4, modelo_repite, peticion="repasa otra vez el tema 1", anterior=plan_basico(p4))
    comprobar(len(con.bloques) == 3, "si pide repasar un tema, sí se puede repetir")
    comprobar(any("salen en varios" in e for e in validar_plan(_a_plan(modelo_repite("")), p4)),
              "la validación avisa de los temas repetidos")

    print("\nEl test va aparte: no cuenta en el tiempo disponible")
    pc = perfil(tiempo_disponible_min=15, concentracion_min=10, temas=["Tema 1"])
    pb = plan_basico(pc)
    comprobar([(b.minutos_estudio, b.minutos_test) for b in pb.bloques] == [(10, 0)],
              "15 min y 10 de concentración: un bloque redondo de 10 y el test aparte")
    corto = perfil(tiempo_disponible_min=10, concentracion_min=10, temas=["Tema 1"])
    pb = plan_basico(corto)
    comprobar(pb.bloques[0].minutos_estudio == 10 and not pb.avisos,
              "10 min y 10 de concentración: los 10 son de estudio")
    p30 = perfil(preguntas_test=30)
    comprobar(preguntas_por_test(p30) == 30 and any("30 preguntas" in n for n in plan_basico(p30).notas),
              "se hacen todas las preguntas elegidas y el plan lo recuerda")
    comprobar(preguntas_por_test(perfil(con_test=False)) == 0, "sin test, 0 preguntas")
    try:
        perfil(preguntas_test=80)
        raise AssertionError("debería fallar")
    except ValueError:
        comprobar(True, "más de 50 preguntas no se admite")

    print("\nCaso de Pablo: 100 min, 20 de concentración, 8 temas, con test")
    p8 = perfil(tiempo_disponible_min=100, concentracion_min=20, cansancio=1,
                temas=[str(i) for i in range(1, 9)])
    pb = plan_basico(p8)
    comprobar(not validar_plan(pb, p8), "el plan es válido")
    cubiertos = {t.strip() for b in pb.bloques for t in b.tema.split(",")}
    comprobar(cubiertos == set(p8.temas), "están los 8 temas")
    estudio = sum(b.minutos_estudio for b in pb.bloques)
    comprobar(estudio == estudio_optimo(p8)[1], f"máximo tiempo de estudio posible: {estudio} min de 100")
    print(describir_plan(pb))

    print("\nPlan del LLM que desaprovecha tiempo de estudio")
    corto = {"bloques": [bloque("1, 2", 10, 0, test=0)], "justificacion": "x"}
    comprobar(bool(validar_plan(_a_plan(corto), p20)), "se rechaza (10 min de estudio cuando se pueden 17)")
    muchos = {"bloques": [bloque("Tema 1", 12), bloque("Tema 2", 12), bloque("Tema 2", 11, 0)],
              "justificacion": "x"}
    comprobar(bool(validar_plan(_a_plan(muchos), perfil())),
              "se rechazan 3 bloques de 12 min cuando caben 2 de 20")
    agrupado_mal = {"bloques": [bloque("1 y 2", 9, 3, test=0), bloque("1 y 2", 8, 0, test=0)],
                    "justificacion": "x"}
    comprobar(not any("Faltan temas" in e for e in validar_plan(_a_plan(agrupado_mal), p20)),
              "«1 y 2» cuenta como los temas 1 y 2 (se reconocen por palabras)")
    comprobar(_temas_del_bloque("Tema 10", ["1"]) == [] and _temas_del_bloque("T1, T2", ["T1"]) == ["T1"]
              and _temas_del_bloque("Tema 10", ["Tema 1"]) == [] and _temas_del_bloque("Grafo", ["Grafos"]) == ["Grafos"],
              "pero «1» no se confunde con «10»")

    print("\nCuestionario por consola: dispositivos")
    import builtins
    from studymate.llm import cuestionario
    respuestas = iter(["q", "movil,patata", "Móvil, tablet"])
    original = builtins.input
    builtins.input = lambda _="": next(respuestas)
    try:
        comprobar(cuestionario._pedir_dispositivos() == ["movil", "tablet"],
                  "rechaza «q» y «movil,patata» y acepta «Móvil, tablet»")
    finally:
        builtins.input = original

    print("\nEjemplo de plan básico (45 min, 20 min de concentración):\n")
    print(describir_plan(plan_basico(p)))
    print("\nTodas las pruebas pasan.")


if __name__ == "__main__":
    main()

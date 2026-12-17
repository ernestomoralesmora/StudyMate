"""Prueba sin cámara de la clasificación, la máquina de estados y el temporizador.

Usa tiempos simulados, así que tarda menos de un segundo.
Uso:  python -m studymate.vision.pruebas.prueba_estados
"""

from ..estados import Estado, MaquinaEstados
from ..observacion import Dispositivo, Observacion, SitioMovil, clasificar, marcar_cercania
from ..temporizador import Temporizador

E, A, M, D = Estado.ESTUDIANDO, Estado.AUSENTE, Estado.USANDO_MOVIL, Estado.DUDOSO
FPS = 10


def simular(maquina, temporizador, candidato, segundos, t0):
    """Envía `candidato` durante `segundos` a FPS fotogramas por segundo."""
    t = t0
    for _ in range(int(segundos * FPS)):
        t += 1 / FPS
        maquina.actualizar(candidato, t)
        temporizador.actualizar(maquina.estado, t)
    return t


def prueba_clasificacion():
    cara = (100, 100, 200, 200)
    mano = (300, 300, 380, 380)
    movil_mano = Dispositivo("cell phone", 0.8, (360, 320, 420, 400))
    movil_mesa = Dispositivo("cell phone", 0.8, (550, 400, 620, 470))

    assert clasificar(Observacion()) == A
    assert clasificar(Observacion(caras=[cara])) == E
    assert clasificar(Observacion(manos=[mano])) == D  # manos sin cara

    obs = Observacion(caras=[cara], manos=[mano], dispositivos=[movil_mano])
    marcar_cercania(obs)
    assert movil_mano.cerca_de_mano
    assert clasificar(obs) == M
    assert clasificar(obs, frozenset({"cell phone"})) == E  # dispositivo permitido

    obs = Observacion(caras=[cara], manos=[mano], dispositivos=[movil_mesa])
    marcar_cercania(obs)
    assert not movil_mesa.cerca_de_mano
    assert clasificar(obs) == E  # móvil sobre la mesa, lejos de la mano

    dudoso = Dispositivo("cell phone", 0.3, movil_mano.recuadro)
    obs = Observacion(caras=[cara], manos=[mano], dispositivos=[dudoso])
    marcar_cercania(obs)
    assert clasificar(obs) == D

    # Recuadro pequeño metido dentro de la mano (dedo, bolígrafo, gesto con la
    # mano vacía): no es un móvil aunque la puntuación sea alta.
    falso = Dispositivo("cell phone", 0.8, (320, 320, 350, 350))
    obs = Observacion(caras=[cara], manos=[mano], dispositivos=[falso])
    marcar_cercania(obs)
    assert falso.descartado == "pequeño" and not falso.cerca_de_mano
    assert clasificar(obs) == E

    # Boli cogido en pinza (pulgar e índice juntos): el recuadro de mano + boli
    # es grande, pero la postura delata que no es un móvil.
    boli = Dispositivo("cell phone", 0.65, (310, 260, 370, 370))
    obs = Observacion(caras=[cara], manos=[mano], pinza_manos=[0.15], dispositivos=[boli])
    marcar_cercania(obs)
    assert boli.descartado == "pinza" and clasificar(obs) == E

    # Un móvil del tamaño de la mano, con la mano rodeándolo, sí cuenta.
    real = Dispositivo("cell phone", 0.8, (310, 260, 370, 370))
    obs = Observacion(caras=[cara], manos=[mano], pinza_manos=[0.7], dispositivos=[real])
    marcar_cercania(obs)
    assert not real.descartado and real.cerca_de_mano
    assert clasificar(obs) == M
    print("OK  clasificación")


def prueba_movil_en_zona():
    """Utilidades de la zona del móvil, clasificación y preguntas con el móvil fuera.

    El VigilanteZona (buscar, vigilar, mano cerca, esperar) se prueba en prueba_zona.py.
    """
    import cv2
    import numpy as np

    from ..zona_movil import cambio, color_zona, cuadros_imagen_completa

    assert cuadros_imagen_completa(640, 480, 480) == [(0, 0, 480, 480), (160, 0, 640, 480)]
    cuadros = cuadros_imagen_completa(640, 480, 320)
    assert len(cuadros) == 6 and cuadros[-1] == (320, 160, 640, 480)

    # Móvil oscuro sobre mesa oscura (vídeo del 26/11): casi el mismo gris, pero
    # distinto tono. En gris no se notaría al quitarlo; en color, sí.
    rng = np.random.default_rng(1)
    mesa = np.full((480, 640, 3), (70, 62, 58), np.uint8)
    mesa = np.clip(mesa.astype(int) + rng.integers(-4, 5, mesa.shape), 0, 255).astype(np.uint8)
    con_movil = mesa.copy()
    con_movil[385:460, 45:145] = (40, 74, 72)  # verdoso, con un gris parecido al de la mesa
    gris = lambda im: cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)[385:460, 45:145].astype(int).mean()
    assert abs(gris(con_movil) - gris(mesa)) < 8, "el gris apenas cambia"
    zona = (31, 375, 158, 472)
    referencia = color_zona(con_movil, zona)
    assert cambio(con_movil, referencia, zona) < 0.05, "con el móvil, la zona no cambia"
    assert cambio(mesa, referencia, zona) > 0.15, "sin el móvil, la zona cambia"
    luz = np.clip(con_movil.astype(int) + 30, 0, 255).astype(np.uint8)
    assert cambio(luz, referencia, zona) < 0.05, "un cambio de luz general no cuenta"

    # Clasificación con el móvil en su zona.
    cara, mano = (100, 100, 200, 200), (300, 300, 380, 380)
    tipex = Dispositivo("cell phone", 0.9, (310, 260, 370, 370))
    obs = Observacion(caras=[cara], manos=[mano], pinza_manos=[0.7], dispositivos=[tipex],
                      sitio_movil=SitioMovil.EN_SU_SITIO)
    marcar_cercania(obs)
    assert clasificar(obs) == E, "el móvil está en la mesa: lo de la mano es otra cosa"
    obs.sitio_movil = SitioMovil.FUERA
    assert clasificar(obs) == M, "fuera de su sitio y en la mano: usando el móvil"
    # Fuera de su sitio aunque no se vea en la mano (26/11: YOLO solo lo ve a ratos):
    # usando el móvil.
    assert clasificar(Observacion(caras=[cara], sitio_movil=SitioMovil.FUERA)) == M
    assert clasificar(Observacion(manos=[mano], sitio_movil=SitioMovil.FUERA)) == M
    assert clasificar(Observacion(sitio_movil=SitioMovil.FUERA)) == A
    assert clasificar(Observacion(sitio_movil=SitioMovil.EN_SU_SITIO)) == A

    # Máquina: con el móvil fuera se pregunta a los 4 s (no a los 15) y aunque
    # se haya preguntado hace poco.
    m, t = MaquinaEstados(margen_ausente_s=None, margen_s=1.5, estado_inicial=E), Temporizador()
    m.confirmar(E, 0.0)  # se respondió a otra duda hace nada...
    t_ = simular(m, t, E, 3, 0.0)  # ...y luego todo normal
    for _ in range(45):
        t_ += 0.1
        m.actualizar(D, t_, margen_dudoso_s=4.0, insistir=True)
    assert m.estado == D, m.estado
    # Sin insistir, esa misma duda no preguntaría (pausa de 10 min entre preguntas).
    m2 = MaquinaEstados(margen_ausente_s=None, margen_s=1.5, estado_inicial=E)
    m2.confirmar(E, 0.0)
    t_ = simular(m2, Temporizador(), E, 3, 0.0)
    simular(m2, Temporizador(), D, 20, t_)
    assert m2.estado == E
    print("OK  móvil en su zona (comparar en color, clasificar, preguntar)")


def prueba_preparacion():
    from ..preparacion import Preparacion

    p = Preparacion(inicio=100.0, duracion_s=30)
    assert p.restante(110) == 20 and not p.debe_empezar(110)
    assert not p.marcar_movil(50, 50, 55, 52), "un clic sin arrastrar no marca nada"
    assert p.marcar_movil(120, 300, 40, 380) and p.movil_marcado == (40, 300, 120, 380)
    assert "Enter" in p.mensaje(110, True)
    assert p.debe_empezar(130.1), "a los 30 s empieza sola"
    p.empezar()
    assert not p.debe_empezar(140), "y solo una vez"
    q = Preparacion(inicio=100.0, duracion_s=None)
    assert q.restante(10_000) is None and not q.debe_empezar(10_000), "sin cuenta atrás no empieza sola"
    assert "Enter" in q.mensaje(200, False)
    print("OK  preparación (sin cuenta atrás o con 30 s, marcar el móvil, empezar antes)")


def prueba_reglas_mano():
    """Las reglas de tamaño y pinza descartan lo que no es un móvil en la mano."""
    cara, mano = (100, 100, 200, 200), (300, 300, 380, 380)

    def ver(pinza=0.7, recuadro=(310, 260, 370, 370), usar_reglas=True):
        d = Dispositivo("cell phone", 0.8, recuadro)
        obs = Observacion(caras=[cara], manos=[mano], pinza_manos=[pinza], dispositivos=[d])
        marcar_cercania(obs, usar_reglas=usar_reglas)
        return d, clasificar(obs)

    assert ver()[1] == M                                  # móvil cogido con la mano abierta
    d, estado = ver(pinza=0.1)                            # mano en pinza: es un boli
    assert d.descartado == "pinza" and estado == E
    d, estado = ver(recuadro=(320, 320, 350, 350))        # demasiado pequeño para ser un móvil
    assert d.descartado == "pequeño" and estado == E
    d, estado = ver(pinza=0.1, usar_reglas=False)         # sin reglas, cuenta
    assert estado == M and d.descarte_reglas == "pinza" and d.toca_mano
    print("OK  reglas de la mano (tamaño y pinza)")


def prueba_margen():
    m, t = MaquinaEstados(margen_ausente_s=None, margen_s=3.0, estado_inicial=E), Temporizador()
    t_ = simular(m, t, E, 5, 0)
    t_ = simular(m, t, A, 2.5, t_)
    assert m.estado == E, "no debe cambiar antes de 3 s"
    t_ = simular(m, t, A, 1.0, t_)
    assert m.estado == A, "debe cambiar a los 3 s"

    # Fallos sueltos (1 de cada 5 fotogramas) no impiden el cambio.
    m = MaquinaEstados(margen_ausente_s=None, margen_s=3.0, estado_inicial=E)
    tt = 0.0
    for i in range(40):
        tt += 1 / FPS
        m.actualizar(E if i % 5 == 0 else M, tt)
    assert m.estado == M
    print("OK  margen de 3 s")


def prueba_temporizador():
    m, t = MaquinaEstados(margen_ausente_s=None, margen_s=3.0, estado_inicial=E), Temporizador()
    t_ = simular(m, t, E, 10, 0)
    t_ = simular(m, t, A, 20, t_)
    t_ = simular(m, t, E, 10, t_)
    # 10 s + ~3 s de margen al irse - ~3 s de margen al volver = ~20 s
    assert 19 <= t.estudiado_s <= 21, t.estudiado_s

    # DUDOSO: el tiempo queda pendiente y se suma si el usuario confirma.
    m, t = MaquinaEstados(margen_ausente_s=None, margen_s=3.0, estado_inicial=D), Temporizador()
    simular(m, t, D, 10, 0)
    assert t.estudiado_s == 0 and t.pendiente_s > 9 and t.esperando_confirmacion
    t.confirmar_dudoso(True)
    assert t.estudiado_s > 9 and t.pendiente_s == 0

    # Si dice que no, el pendiente se descarta.
    m, t = MaquinaEstados(margen_ausente_s=None, margen_s=3.0, estado_inicial=D), Temporizador()
    simular(m, t, D, 10, 0)
    t.confirmar_dudoso(False)
    assert t.estudiado_s == 0
    print("OK  temporizador")


def responder(m, t, estaba_estudiando, ahora):
    """Lo mismo que hace MotorDeteccion.confirmar_dudoso al pulsar S o N."""
    descuento = m.duda_previa_s if m.estado_antes_de_duda == E else 0.0
    t.confirmar_dudoso(estaba_estudiando, descuento)
    m.confirmar(E if estaba_estudiando else A, ahora)


def prueba_preguntas():
    m, t = MaquinaEstados(margen_ausente_s=None, margen_s=3.0, estado_inicial=E), Temporizador()
    t_ = simular(m, t, E, 5, 0)

    # Taparse la cara un rato no pregunta: hace falta duda durante 15 s.
    t_ = simular(m, t, D, 10, t_)
    assert m.estado == E, "con 10 s de duda todavía no pregunta"
    t_ = simular(m, t, D, 6, t_)
    assert m.estado == D and t.esperando_confirmacion

    # N -> AUSENTE, y se descuentan los 15 s de duda que se habían contado.
    responder(m, t, False, t_)
    assert m.estado == A
    assert 4 <= t.estudiado_s <= 6, t.estudiado_s
    t_ = simular(m, t, D, 30, t_)
    assert m.estado == A, "la misma duda no vuelve a preguntar"
    assert t.estudiado_s <= 6

    # Se destapa la cara: vuelve a ESTUDIANDO por lo que se ve.
    t_ = simular(m, t, E, 4, t_)
    assert m.estado == E
    # Otra duda antes de 10 min: no pregunta y no pausa (no usa el "no" de antes).
    antes = t.estudiado_s
    t_ = simular(m, t, D, 30, t_)
    assert m.estado == E and t.estudiado_s > antes + 25

    # Pasados 10 min desde la respuesta, una duda larga vuelve a preguntar.
    t_ = simular(m, t, E, 600, t_)
    t_ = simular(m, t, D, 16, t_)
    assert m.estado == D

    # S -> ESTUDIANDO, y sigue así aunque la duda continúe.
    responder(m, t, True, t_)
    assert m.estado == E
    antes = t.estudiado_s
    simular(m, t, D, 30, t_)
    assert m.estado == E and t.estudiado_s > antes + 25
    print("OK  preguntas (S -> ESTUDIANDO, N -> AUSENTE, pocas preguntas)")


def prueba_ausente_y_empezar():
    # Con los valores de config: el móvil cambia a los 1,5 s; AUSENTE espera 3,5 s
    # (la cara se pierde a ratos con la cabeza agachada: vídeo del 17/12).
    m, t = MaquinaEstados(estado_inicial=E), Temporizador()
    t_ = simular(m, t, E, 5, 0)
    t_ = simular(m, t, A, 2.8, t_)
    assert m.estado == E, "una «ausencia» de 2,8 s (cabeza agachada) no pausa"
    t_ = simular(m, t, E, 2, t_)
    t_ = simular(m, t, A, 4, t_)
    assert m.estado == A, "levantarse de verdad sí pausa"
    t_ = simular(m, t, E, 2, t_)
    t_ = simular(m, t, M, 2, t_)
    assert m.estado == M, "el móvil sigue cambiando a los 1,5 s"
    # Al empezar la sesión, el estado es lo que se ve (no empieza en «Ausente»).
    m = MaquinaEstados()
    assert m.estado == A
    m.empezar_con(E)
    assert m.estado == E
    m.empezar_con(D)
    assert m.estado == E, "una duda al empezar no cambia nada"
    print("OK  ausencias cortas, móvil rápido y estado al empezar")

    # Sin preguntar «¿Sigues estudiando?» (17/12): las dudas se resuelven solas.
    from studymate.vision.observacion import sin_preguntar
    assert sin_preguntar(D, Observacion(manos=[(0, 0, 10, 10)])) == E, "en la duda, a favor"
    assert sin_preguntar(D, Observacion(sitio_movil=SitioMovil.DESAPARECIDO)) == M, \
        "móvil desaparecido de su zona: se para el tiempo"
    assert sin_preguntar(A, Observacion()) == A and sin_preguntar(M, Observacion()) == M
    print("OK  sin preguntar: las dudas se resuelven solas")


if __name__ == "__main__":
    prueba_clasificacion()
    prueba_reglas_mano()
    prueba_movil_en_zona()
    prueba_preparacion()
    prueba_margen()
    prueba_temporizador()
    prueba_preguntas()
    prueba_ausente_y_empezar()
    print("Todas las pruebas pasan.")

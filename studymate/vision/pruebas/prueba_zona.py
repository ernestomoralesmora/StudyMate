"""Prueba de la zona del móvil (vision/zona_movil.py, receta de Ramón Hervás y Laura Villa).

    python -m studymate.vision.pruebas.prueba_zona                       # pruebas sin cámara
    python -m studymate.vision.pruebas.prueba_zona --camara              # en directo con YOLO
    python -m studymate.vision.pruebas.prueba_zona --camara --comparar   # todos los YOLO a la vez

Con --camara: deja el móvil en su zona (mejor de pie en un soporte, de cara a la
cámara). Se busca solo; si tarda, arrastra con el ratón un recuadro alrededor.
Arriba salen el estado, la puntuación de YOLO y el cambio de la imagen.
(Las manos no se miran aquí: la parte de «mano cerca» se prueba en la aplicación.)
R para volver a buscar, Q o Esc para salir.

Con --comparar se pasan TODOS los YOLO descargados por el mismo recorte de la
zona y se guarda en registros/comparar_zona_*.csv (solo números).
"""

import argparse
import time

import cv2
import numpy as np

from .. import config
from ..observacion import Estado, Observacion, SitioMovil, clasificar
from ..zona_movil import VigilanteZona

ZONA = (260, 300, 380, 420)
MANO_CERCA = (230, 330, 300, 400)   # toca la zona
MANO_LEJOS = (10, 10, 60, 60)


def mesa(con_movil: bool) -> np.ndarray:
    img = np.full((480, 640, 3), (120, 100, 80), np.uint8)
    if con_movil:
        img[320:400, 290:350] = (30, 30, 35)
    return img


def ok(condicion, texto):
    assert condicion, texto
    print(f"  ✓ {texto}")


def vigilante(yolo: dict) -> VigilanteZona:
    def detectar(recorte):
        return [("cell phone", yolo["p"], (0, 0, recorte.shape[1], recorte.shape[0]))] if yolo["p"] else []
    v = VigilanteZona(detectar, activo=True)
    v.marcar_a_mano(mesa(True), ZONA)
    return v


def pasar(v, segundos: float, inicio: float, con_movil: bool, manos=(), paso=config.PERIODO_ZONA_S):
    t = inicio
    while t < inicio + segundos - 1e-9:
        v.ver_manos(list(manos), t)
        v.comprobar(mesa(con_movil), t)
        t += paso
    return t


def pruebas() -> None:
    yolo = {"p": 0.0}  # YOLO no ve el móvil (como tumbado): manda la comparación de la imagen
    print("1. Zona fija: si desaparece, solo «posible uso»")
    v = vigilante(yolo)
    t = pasar(v, 2, 0, True)
    ok(v.estado == SitioMovil.EN_SU_SITIO, "móvil en su zona")
    t = pasar(v, 0.8, t, False)
    ok(v.estado == SitioMovil.POSIBLE_USO, "desaparece: posible uso (aún sin aviso)")
    t = pasar(v, 0.8, t, True)
    ok(v.estado == SitioMovil.EN_SU_SITIO, "vuelve enseguida (se ha movido, un fallo): nada")

    print("\n2. Mano cerca al salir")
    v = vigilante(yolo)
    t = pasar(v, 1, 0, True)
    t = pasar(v, 0.4, t, True, manos=[MANO_CERCA])      # la mano va a por él
    t = pasar(v, 0.8, t, False, manos=[MANO_CERCA])
    ok(v.estado == SitioMovil.POSIBLE_USO and v.mano_al_salir, "sale con una mano cerca")
    t = pasar(v, config.SEGUNDOS_FUERA_AVISO, t, False)
    ok(v.estado == SitioMovil.FUERA, f"y sigue fuera {config.SEGUNDOS_FUERA_AVISO} s: lo ha cogido")
    cara = (250, 80, 390, 230)
    ok(clasificar(Observacion(caras=[cara], sitio_movil=v.estado)) == Estado.USANDO_MOVIL, "-> USANDO_MOVIL")
    t = pasar(v, 0.8, t, True)
    ok(v.estado == SitioMovil.EN_SU_SITIO, "al dejarlo: en su zona")

    print("\n3. Sin mano: no se avisa (sombra, fallo); si dura mucho, se pregunta")
    v = vigilante(yolo)
    t = pasar(v, 1, 0, True, manos=[MANO_LEJOS])
    t = pasar(v, 3, t, False, manos=[MANO_LEJOS])
    ok(v.estado == SitioMovil.POSIBLE_USO and not v.mano_al_salir, "3 s fuera sin mano: sin aviso")
    ok(clasificar(Observacion(caras=[cara], sitio_movil=v.estado)) == Estado.ESTUDIANDO,
       "posible uso no para el tiempo")
    t = pasar(v, config.SEGUNDOS_SIN_MANO_PREGUNTAR, t, False)
    ok(v.estado == SitioMovil.DESAPARECIDO, f"{config.SEGUNDOS_SIN_MANO_PREGUNTAR:.0f} s fuera: desaparecido")
    ok(clasificar(Observacion(caras=[cara], sitio_movil=v.estado)) == Estado.DUDOSO, "-> se pregunta")

    print("\nOtros")
    v = vigilante(yolo)
    t = pasar(v, 1, 0, True)
    t = pasar(v, 0.8, t, False)
    t = pasar(v, 0.4, t, False, manos=[MANO_CERCA])     # la mano llega justo después
    ok(v.mano_al_salir, "una mano que llega justo después de salir también cuenta")
    yolo["p"] = 0.8
    v = vigilante(yolo)
    t = pasar(v, 1, 0, False)                            # la imagen cambia (luz), pero YOLO lo ve
    ok(v.estado == SitioMovil.EN_SU_SITIO, "de pie en el soporte: si YOLO lo ve, está")
    yolo["p"] = 0.0
    v = vigilante(yolo)
    t = pasar(v, 1, 0, True)
    t = pasar(v, 0.4, t, True, manos=[MANO_CERCA])
    t = pasar(v, 3, t, False, manos=[MANO_CERCA])
    ok(v.estado == SitioMovil.FUERA, "fuera")
    v.al_empezar_sesion()
    ok(v.estado == SitioMovil.EN_SU_SITIO, "lo de la preparación no cuenta al empezar la sesión")
    v.desactivar()
    ok(v.estado == SitioMovil.SIN_USAR, "«He guardado el móvil»: deja de vigilarse")
    print("\nTodas las pruebas pasan.")


def modelos_yolo_descargados() -> list[str]:
    from pathlib import Path
    from .. import modelos
    return [n for n, (archivo, _) in modelos.MODELOS.items()
            if n.startswith("yolo") and (Path(modelos.CARPETA) / archivo).exists()]


def en_directo(nombre_modelo: str, comparar: bool) -> None:
    import csv
    from datetime import datetime
    from pathlib import Path
    from ..zona_movil import _recorte_cuadrado
    from ..camara import Camara
    from ..detectores import _MovilYolo
    disponibles = modelos_yolo_descargados()
    if nombre_modelo not in disponibles:
        print(f"{nombre_modelo} no está descargado; disponibles: {', '.join(disponibles)}")
        nombre_modelo = disponibles[-1]
    motor = _MovilYolo(nombre_modelo)
    otros = {n: _MovilYolo(n) for n in disponibles if n != nombre_modelo} if comparar else {}
    todos = {nombre_modelo: motor, **otros}
    print("Zona con", nombre_modelo, "| comparando:", ", ".join(otros) or "no")
    escritor = archivo = None
    if comparar:
        carpeta = Path(__file__).resolve().parents[3] / "registros"
        carpeta.mkdir(exist_ok=True)
        archivo = open(carpeta / f"comparar_zona_{datetime.now():%Y%m%d_%H%M%S}.csv", "w",
                       newline="", encoding="utf-8")
        escritor = csv.writer(archivo)
        escritor.writerow(["t", "estado", "cambio", *[f"{n}_puntuacion" for n in todos],
                           *[f"{n}_ms" for n in todos]])
    resumen = ""
    v = VigilanteZona(motor.detectar, activo=True)
    arrastre = {"inicio": None, "fin": None, "frame": None}

    def raton(evento, x, y, *_):
        if evento == cv2.EVENT_LBUTTONDOWN:
            arrastre["inicio"], arrastre["fin"] = (x, y), (x, y)
        elif evento == cv2.EVENT_MOUSEMOVE and arrastre["inicio"]:
            arrastre["fin"] = (x, y)
        elif evento == cv2.EVENT_LBUTTONUP and arrastre["inicio"]:
            (x1, y1), (x2, y2) = arrastre["inicio"], (x, y)
            if abs(x2 - x1) > 15 and abs(y2 - y1) > 15 and arrastre["frame"] is not None:
                v.marcar_a_mano(arrastre["frame"], (x1, y1, x2, y2))
            arrastre["inicio"] = None

    cv2.namedWindow("StudyMate - zona del movil")
    cv2.setMouseCallback("StudyMate - zona del movil", raton)
    with Camara() as camara:
        ultima = 0.0
        while True:
            frame = camara.leer()
            if frame is None:
                continue
            ahora = time.monotonic()
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            arrastre["frame"] = rgb
            if v.estado == SitioMovil.BUSCANDO and ahora - ultima >= config.PERIODO_BUSQUEDA_ZONA_S:
                v.buscar(rgb)
                ultima = ahora
            elif v.vigilando and ahora - ultima >= config.PERIODO_ZONA_S:
                v.comprobar(rgb, ahora)
                ultima = ahora
                if comparar and v.recuadro:
                    alto, ancho = rgb.shape[:2]
                    rx1, ry1, rx2, ry2 = _recorte_cuadrado(v.recuadro, ancho, alto, 0.15)
                    recorte = np.ascontiguousarray(rgb[ry1:ry2, rx1:rx2])
                    puntos, tiempos = [], []
                    for m in todos.values():
                        t0 = time.perf_counter()
                        puntos.append(max((s for c, s, _ in m.detectar(recorte)
                                           if c in config.CLASES_DISPOSITIVO), default=0.0))
                        tiempos.append((time.perf_counter() - t0) * 1000)
                    escritor.writerow([f"{ahora:.1f}", v.estado.value, f"{v.ultimo_cambio:.2f}",
                                       *[f"{p:.2f}" for p in puntos], *[f"{t:.0f}" for t in tiempos]])
                    resumen = "  ".join(f"{n}:{p:.2f}/{t:.0f}ms" for n, p, t in zip(todos, puntos, tiempos))
            color = {SitioMovil.EN_SU_SITIO: (136, 255, 57), SitioMovil.POSIBLE_USO: (77, 201, 255)}.get(
                v.estado, (80, 140, 255) if v.vigilando else (200, 200, 200))
            if v.recuadro:
                x1, y1, x2, y2 = (int(c) for c in v.recuadro)
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            if arrastre["inicio"]:
                cv2.rectangle(frame, arrastre["inicio"], arrastre["fin"], (255, 255, 255), 1)
            cv2.putText(frame, f"{v.estado.value}  {nombre_modelo} {v.ultima_yolo:.2f}  cambio {v.ultimo_cambio:.2f}",
                        (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2)
            if resumen:
                cv2.putText(frame, resumen, (12, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            cv2.imshow("StudyMate - zona del movil", frame)
            tecla = cv2.waitKey(10) & 0xFF
            if tecla in (ord("q"), 27):
                break
            if tecla == ord("r"):
                v = VigilanteZona(motor.detectar, activo=True)
    cv2.destroyAllWindows()
    for m in todos.values():
        m.cerrar()
    if archivo:
        archivo.close()
        print("Comparación guardada en", archivo.name)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--camara", action="store_true", help="probar en directo con la webcam")
    p.add_argument("--modelo", default=config.MODELO_ZONA, help="YOLO para la zona (yolo, yolo_s, yolo_m…)")
    p.add_argument("--comparar", action="store_true", help="pasar todos los YOLO descargados a la vez")
    a = p.parse_args()
    en_directo(a.modelo, a.comparar) if a.camara else pruebas()

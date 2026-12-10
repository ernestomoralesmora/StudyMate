"""Pruebas de la calificación de una sesión (sin interfaz).

Uso:  python -m studymate.gamificacion.pruebas.prueba_calificacion
"""

from studymate.gamificacion import calificacion as pc


def comprobar(condicion: bool, texto: str) -> None:
    assert condicion, texto
    print(f"  ✓ {texto}")


def main() -> None:
    print("Calificación de sesiones")
    buena = pc.calificar(pc.ResumenSesion(3600, 3420, pausas_movil=0, pausas_ausente=1))
    comprobar(buena.calificacion == pc.Calificacion.MUY_BUENA, f"95 % estudiado y 1 ausencia → muy buena ({buena.puntuacion})")
    regular = pc.calificar(pc.ResumenSesion(3600, 2700, pausas_movil=1, pausas_ausente=1))
    comprobar(regular.calificacion == pc.Calificacion.REGULAR, f"75 % y una vez el móvil → regular ({regular.puntuacion})")
    mala = pc.calificar(pc.ResumenSesion(3600, 1500, pausas_movil=4, pausas_ausente=2))
    comprobar(mala.calificacion == pc.Calificacion.MALA, f"42 % y el móvil 4 veces → mala ({mala.puntuacion})")
    movil = pc.calificar(pc.ResumenSesion(3600, 3600, pausas_movil=3))
    comprobar(movil.puntuacion == 100, "la nota es solo el tiempo: el móvil baja la nota por el rato perdido")
    ocho = pc.calificar(pc.ResumenSesion(600, 480, pausas_movil=2))
    comprobar(ocho.puntuacion == 80 and "8:00 min de los 10:00 min" in ocho.desglose[0],
              f"10 min previstos y 8 estudiados: un 80 ({ocho.desglose[0]})")
    parado = pc.calificar(pc.ResumenSesion(600, 600, pausado_s=120, pausas_movil=1))
    comprobar(parado.puntuacion == 83 and "2:00 min con el tiempo parado" in parado.desglose[0],
              f"10 min de estudio y 2 parado (móvil): 10 de 12, un 83 ({parado.desglose[0]})")
    corta = pc.calificar(pc.ResumenSesion(1800, 120))
    comprobar(not corta.cuenta, "una sesión de 2 minutos no se califica")
    con_test = pc.calificar(pc.ResumenSesion(3600, 2800, test_aciertos=5, test_total=5))
    sin_test = pc.calificar(pc.ResumenSesion(3600, 2800))
    comprobar(con_test.puntuacion == sin_test.puntuacion, "el test no cambia la nota de la sesión (cambia el zoo)")
    comprobar(buena.bien and not mala.bien, "autocrítica: la sesión buena tiene puntos fuertes")
    comprobar(any("móvil" in x for x in mala.mejorar), "autocrítica: la mala señala el móvil como lo que mejorar")
    print("\nTodas las pruebas pasan.")


if __name__ == "__main__":
    main()

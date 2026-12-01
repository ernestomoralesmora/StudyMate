"""¿Se ve la ventana de StudyMate? (para decidir si sale la ventana flotante).

Que la aplicación no tenga el foco no significa que no se vea: puedes haber
hecho clic en otra ventana que está al lado, o en la propia ventana flotante.
Por eso, además de mirar si está minimizada, en Windows se comprueba si otras
aplicaciones la tapan: se miran cinco puntos de la ventana (el centro y cerca
de las esquinas) y se pregunta a Windows qué ventana hay encima de cada uno.
Si al menos 4 son de otros programas, se considera tapada.

En otros sistemas solo cuenta si está minimizada.
"""

import ctypes
import os
import sys

PUNTOS = ((0.5, 0.5), (0.2, 0.2), (0.8, 0.2), (0.2, 0.8), (0.8, 0.8))
MINIMO_TAPADOS = 4


def tapada(ventana) -> bool:
    """True si otras aplicaciones tapan casi toda la ventana (solo Windows)."""
    if sys.platform != "win32":
        return False
    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.WindowFromPoint.argtypes = [wintypes.POINT]
        user32.WindowFromPoint.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

        r = wintypes.RECT()
        if not user32.GetWindowRect(wintypes.HWND(int(ventana.winId())), ctypes.byref(r)):
            return False
        ancho, alto = r.right - r.left, r.bottom - r.top
        if ancho <= 0 or alto <= 0:
            return False
        propio = os.getpid()
        tapados = 0
        for fx, fy in PUNTOS:
            punto = wintypes.POINT(int(r.left + ancho * fx), int(r.top + alto * fy))
            encima = user32.WindowFromPoint(punto)
            if not encima:  # fuera de la pantalla: no se ve
                tapados += 1
                continue
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(encima, ctypes.byref(pid))
            if pid.value != propio:  # la ventana flotante y los diálogos son nuestros
                tapados += 1
        return tapados >= MINIMO_TAPADOS
    except Exception:  # noqa: BLE001 (si Windows no responde, no se molesta)
        return False

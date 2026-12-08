"""Zona del móvil: se fija dónde deja el estudiante el móvil y se vigila.

Receta de Ramón Hervás y Laura Villa (30/11), en tres pasos:

1. ZONA FIJA del escritorio, con o sin soporte. Se comprueba si el móvil está
   dentro. Si desaparece, NO se avisa: es solo un «posible uso».
2. MANO CERCA al salir: se mira si había una mano junto a la zona justo cuando el
   móvil desapareció. Así se distingue «alguien lo ha cogido» de «se ha movido un
   poco» o «YOLO ha fallado una imagen».
3. ESPERAR antes de avisar: solo cuando lleva fuera SEGUNDOS_FUERA_AVISO con una
   mano al salir, o cuando YOLO lo ve en la mano varias imágenes seguidas (eso lo
   decide observacion.clasificar con el margen normal de la máquina de estados).

Estados de la zona (SitioMovil):
    BUSCANDO      aún no se sabe dónde está la zona
    EN_SU_SITIO   el móvil está en la zona
    POSIBLE_USO   ha desaparecido hace poco: aún no se decide nada
    FUERA         lo ha cogido: desapareció con una mano cerca y sigue fuera -> USANDO_MOVIL
    DESAPARECIDO  lleva mucho fuera sin que se viera una mano -> se pregunta (DUDOSO)

¿Está el móvil en la zona? Vale cualquiera de estas dos pruebas:
- YOLO lo ve dentro (sobre todo de pie en un soporte, de cara a la cámara), o
- la zona se ve igual que cuando estaba (comparación en color, ver cambio()),
  que sirve también para el móvil tumbado, que YOLO casi no reconoce.

Dónde está la zona: se busca el móvil en toda la imagen al empezar (visto dos
veces en el mismo sitio) o se marca con el ratón.

Prueba: python -m studymate.vision.pruebas.prueba_zona [--camara [--comparar]]
"""

import time
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import config
from .observacion import Recuadro, SitioMovil, ampliar, area, se_tocan


# --- Utilidades de imagen ------------------------------------------------------


def cuadros_imagen_completa(ancho: int, alto: int, lado: int | None = None) -> list[tuple[int, int, int, int]]:
    """Cuadrados que cubren toda la imagen, solapados (YOLO trabaja con entradas cuadradas).

    Con lado=320 y 640x480 salen 6 cuadros a tamaño real: así el móvil sobre la
    mesa, que se ve pequeño y en un borde, no se encoge al pasarlo a YOLO.
    """
    lado = min(lado or config.LADO_BUSQUEDA_ZONA, ancho, alto)

    def posiciones(total: int) -> list[int]:
        if total <= lado:
            return [0]
        n = -(-(total - lado) // (lado // 2)) + 1  # paso de medio cuadro
        return sorted({round(i * (total - lado) / (n - 1)) for i in range(n)})

    return [(x, y, x + lado, y + lado) for y in posiciones(alto) for x in posiciones(ancho)]


def iou(a: Recuadro, b: Recuadro) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = area((x1, y1, x2, y2))
    union = area(a) + area(b) - inter
    return inter / union if union > 0 else 0.0


def color_zona(frame_rgb: np.ndarray, recuadro: Recuadro) -> np.ndarray:
    """La zona del recuadro en color Lab, suavizada (para comparar sin contar el ruido)."""
    x1, y1, x2, y2 = (int(round(v)) for v in recuadro)
    zona = frame_rgb[y1:y2, x1:x2]
    if zona.size == 0:
        return np.zeros((0, 0, 3), np.float32)
    return cv2.GaussianBlur(cv2.cvtColor(np.ascontiguousarray(zona), cv2.COLOR_RGB2LAB), (7, 7), 0).astype(np.float32)


def cambio(frame_rgb: np.ndarray, referencia: np.ndarray, recuadro: Recuadro) -> float:
    """Fracción (0-1) de la zona marcada que ha cambiado respecto a la referencia.

    El parecido (similitud) se queda alto si el recuadro es grande o si el móvil
    y la mesa son oscuros (26/11: 0,83 con el móvil ya en la mano). Esto mira
    píxel a píxel y en COLOR: un móvil negro sobre una mesa oscura apenas cambia
    el gris, pero sí el tono. Se descuenta el cambio de brillo general (la webcam
    se ajusta sola) y se suaviza para no contar el ruido.
    """
    actual = color_zona(frame_rgb, recuadro)
    if actual.shape != referencia.shape or actual.size == 0:
        return 1.0
    d = actual - referencia
    d[:, :, 0] -= np.median(d[:, :, 0])  # brillo general
    distancia = np.sqrt((d ** 2).sum(axis=2))
    return float((distancia > config.DIFERENCIA_PIXEL).mean())


def _recorte_cuadrado(recuadro: Recuadro, ancho: int, alto: int, margen: float) -> tuple[int, int, int, int]:
    x1, y1, x2, y2 = recuadro
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    lado = int(min(max(max(x2 - x1, y2 - y1) * (1 + 2 * margen), config.LADO_MIN_RECORTE), ancho, alto))
    rx = int(min(max(cx - lado / 2, 0), ancho - lado))
    ry = int(min(max(cy - lado / 2, 0), alto - lado))
    return rx, ry, rx + lado, ry + lado


AUSENTES = (SitioMovil.POSIBLE_USO, SitioMovil.FUERA, SitioMovil.DESAPARECIDO)


@dataclass
class VigilanteZona:
    detectar: object  # función recorte_rgb -> [(clase, puntuación, recuadro)]
    activo: bool = True  # False si el estudiante tiene el móvil guardado
    estado: SitioMovil = SitioMovil.SIN_USAR
    recuadro: Recuadro | None = None  # la zona del móvil
    referencia: np.ndarray | None = None  # cómo se ve la zona con el móvil (color)
    salida: float | None = None        # cuándo desapareció
    mano_al_salir: bool = False        # había una mano cerca al desaparecer
    ultima_mano_cerca: float = -1e9
    _vistos: list = field(default_factory=list)
    _presentes: int = 0
    _ausentes: int = 0
    _primera_ausencia: float | None = None
    # Para el diagnóstico (mismos nombres que antes).
    ultima_yolo: float = 0.0
    ultima_similitud: float = 0.0
    ultimo_cambio: float = 0.0
    _quietas: int = 0
    vacio: object = None

    def __post_init__(self):
        self.estado = SitioMovil.BUSCANDO if self.activo else SitioMovil.SIN_USAR

    @property
    def vigilando(self) -> bool:
        return self.estado in (SitioMovil.EN_SU_SITIO, *AUSENTES)

    def segundos_fuera(self, ahora: float | None = None) -> float:
        if self.salida is None:
            return 0.0
        return (time.monotonic() if ahora is None else ahora) - self.salida

    # --- 1. La zona -------------------------------------------------------------------------
    def fijar_zona(self, frame_rgb, recuadro: Recuadro) -> None:
        x1, y1, x2, y2 = recuadro
        self.recuadro = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
        self.referencia = color_zona(frame_rgb, self.recuadro) if frame_rgb is not None else None
        self._presentes = self._ausentes = 0
        self.salida, self.mano_al_salir = None, False
        self.estado = SitioMovil.EN_SU_SITIO

    def marcar_a_mano(self, frame_rgb, recuadro: Recuadro) -> None:
        """El estudiante rodea la zona (o el soporte) con el ratón, con el móvil puesto."""
        self.fijar_zona(frame_rgb, recuadro)

    def buscar(self, frame_rgb: np.ndarray) -> None:
        """Busca el móvil en toda la imagen mientras no se sabe dónde está la zona."""
        if self.estado != SitioMovil.BUSCANDO:
            return
        alto, ancho = frame_rgb.shape[:2]
        mejor, puntuacion = None, 0.0
        for cx1, cy1, cx2, cy2 in cuadros_imagen_completa(ancho, alto):
            recorte = np.ascontiguousarray(frame_rgb[cy1:cy2, cx1:cx2])
            for clase, p, (x1, y1, x2, y2) in self.detectar(recorte):
                if clase in config.CLASES_DISPOSITIVO and p > puntuacion:
                    mejor, puntuacion = (x1 + cx1, y1 + cy1, x2 + cx1, y2 + cy1), p
        self.ultima_yolo = puntuacion
        if mejor is None or puntuacion < config.UMBRAL_ZONA_BUSCAR:
            return
        self._vistos = [r for r in self._vistos if iou(r, mejor) > 0.4] + [mejor]
        if len(self._vistos) >= config.VECES_ZONA_BUSCAR:
            medio = tuple(float(np.median([r[i] for r in self._vistos])) for i in range(4))
            alto_img, ancho_img = frame_rgb.shape[:2]
            x1, y1, x2, y2 = ampliar(medio, config.MARGEN_ZONA)
            self.fijar_zona(frame_rgb, (max(0, x1), max(0, y1), min(ancho_img, x2), min(alto_img, y2)))

    # --- 2. La mano cerca ----------------------------------------------------------------
    def ver_manos(self, manos: list[Recuadro], ahora: float) -> None:
        """Cada fotograma (hilo de la cámara): ¿hay una mano junto a la zona?"""
        if self.recuadro is None or not manos:
            return
        alrededor = ampliar(self.recuadro, config.MARGEN_MANO_ZONA)
        if any(se_tocan(m, alrededor) for m in manos):
            self.ultima_mano_cerca = ahora
            # Una mano que llega justo después de desaparecer también cuenta.
            if self.salida is not None and ahora - self.salida <= config.VENTANA_MANO_S:
                self.mano_al_salir = True

    # --- ¿Está en la zona? -------------------------------------------------------------------
    def comprobar(self, frame_rgb: np.ndarray, ahora: float | None = None) -> None:
        if not self.vigilando or self.recuadro is None:
            return
        ahora = time.monotonic() if ahora is None else ahora
        alto, ancho = frame_rgb.shape[:2]
        rx1, ry1, rx2, ry2 = _recorte_cuadrado(self.recuadro, ancho, alto, 0.15)
        recorte = np.ascontiguousarray(frame_rgb[ry1:ry2, rx1:rx2])
        zx1, zy1, zx2, zy2 = self.recuadro
        p = 0.0
        for clase, puntuacion, (x1, y1, x2, y2) in self.detectar(recorte):
            cx, cy = (x1 + x2) / 2 + rx1, (y1 + y2) / 2 + ry1
            if clase in config.CLASES_DISPOSITIVO and zx1 <= cx <= zx2 and zy1 <= cy <= zy2:
                p = max(p, puntuacion)
        self.ultima_yolo = p
        self.ultimo_cambio = (cambio(frame_rgb, self.referencia, self.recuadro)
                              if self.referencia is not None else 1.0)
        visto = p >= config.UMBRAL_ZONA
        parecido = self.ultimo_cambio <= config.CAMBIO_MAXIMO_ZONA
        if visto and p >= config.UMBRAL_ZONA_REFERENCIA:
            self.referencia = color_zona(frame_rgb, self.recuadro)  # la luz cambia: se renueva
        self.registrar(visto or parecido, ahora)

    def registrar(self, presente: bool, ahora: float) -> None:
        if not self.vigilando:
            return
        if presente:
            self._presentes += 1
            self._ausentes, self._primera_ausencia = 0, None
            if self._presentes >= config.VECES_ZONA_PRESENTE:
                self.estado = SitioMovil.EN_SU_SITIO
                self.salida, self.mano_al_salir = None, False
            return
        self._presentes = 0
        self._ausentes += 1
        if self._primera_ausencia is None:
            self._primera_ausencia = ahora
        if self.estado == SitioMovil.EN_SU_SITIO and self._ausentes >= config.VECES_ZONA_AUSENTE:
            # Ha desaparecido: «posible uso». ¿Había una mano cerca justo antes?
            self.salida = self._primera_ausencia
            self.mano_al_salir = self.salida - self.ultima_mano_cerca <= config.VENTANA_MANO_S
            self.estado = SitioMovil.POSIBLE_USO
        if self.estado in AUSENTES:
            fuera = ahora - self.salida
            if self.mano_al_salir and fuera >= config.SEGUNDOS_FUERA_AVISO:
                self.estado = SitioMovil.FUERA          # lo ha cogido
            elif not self.mano_al_salir and fuera >= config.SEGUNDOS_SIN_MANO_PREGUNTAR:
                self.estado = SitioMovil.DESAPARECIDO   # no se sabe: se pregunta

    def al_empezar_sesion(self) -> None:
        """Lo que pasó mientras se colocaba (preparación) no cuenta: se vuelve a mirar."""
        if self.estado in AUSENTES:
            self.estado = SitioMovil.EN_SU_SITIO
            self.salida, self.mano_al_salir = None, False
            self._presentes = self._ausentes = 0
            self._primera_ausencia = None

    def desactivar(self) -> None:
        """«He guardado el móvil» (o «sí, sigo estudiando»): solo se vigila la mano."""
        self.estado = SitioMovil.SIN_USAR

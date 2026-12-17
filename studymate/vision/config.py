"""Parámetros configurables de la detección.

Todos los umbrales están aquí para poder ajustarlos sin tocar la lógica.
"""

# --- Máquina de estados ---------------------------------------------------
# Segundos que debe mantenerse una situación antes de cambiar de estado.
# Antes 3 s: se notaba lento al coger el móvil o al irse. 1,5 s responde antes;
# si aparecen pausas falsas por detecciones sueltas, subirlo un poco (2 s).
MARGEN_CAMBIO_S = 1.5
# AUSENTE necesita más: con la cabeza agachada sobre el papel la cara se pierde a
# ratos. En el vídeo de prueba del 17/12 hubo 6 «ausencias» falsas de 1,3 a 2,8 s
# estando sentado; las de verdad (levantarse) duraron 9 s o más.
MARGEN_AUSENTE_S = 3.5

# Diagnóstico: durante la preparación y la sesión se apuntan cada 0,5 s solo
# NÚMEROS (estado, móvil, parecido, cambio…) en registros/diagnostico_*.csv,
# para ver después por qué no cambió de estado. Nunca se guardan imágenes.
REGISTRAR_DIAGNOSTICO = True
PERIODO_DIAGNOSTICO_S = 0.5
# Durante esos segundos se toleran fallos sueltos de detección de hasta esta
# duración sin reiniciar la cuenta (p. ej., la cara se pierde 2 fotogramas).
TOLERANCIA_FALLOS_S = 0.5

# Entrar en DUDOSO implica preguntar al usuario, y eso distrae. Por eso:
# la duda tiene que durar más que el resto de cambios antes de preguntar...
MARGEN_DUDOSO_S = 15.0
# 17/12: ya no se pregunta «¿Sigues estudiando?» (el aviso ocupaba mucho y no se veía
# bien). Las dudas se resuelven solas: si el móvil ha desaparecido de su zona, se
# para el tiempo (el panel lo dice y tiene «He guardado el móvil»); en el resto
# (cara tapada, algo dudoso en la mano) se sigue contando como estudio.
PREGUNTAR_SI_DUDOSO = False
# ...y, tras responder, no se vuelve a preguntar en este tiempo (las dudas
# nuevas se resuelven solas con la última respuesta).
PAUSA_ENTRE_PREGUNTAS_S = 10 * 60

# --- Cámara ----------------------------------------------------------------
INDICE_CAMARA = 0
ANCHO_CAMARA = 640
ALTO_CAMARA = 480

# --- Detectores ------------------------------------------------------------
# Medido: una cara real da 0,89-0,97; el respaldo de una silla vacía llegaba a
# 0,50-0,75 y hacía que AUSENTE y ESTUDIANDO se alternaran. Con 0,80 no pasa
# ninguna detección de la silla y no se pierde ningún fotograma de la cara real.
CONFIANZA_CARA = 0.8
CONFIANZA_MANO = 0.5
MAX_MANOS = 2

# Clases COCO que cuentan como dispositivo que no es de estudio.
# Nota: COCO no distingue tablet de móvil; una tablet suele salir como "cell phone".
CLASES_DISPOSITIVO = ("cell phone",)
# Por encima de este valor, el móvil se considera detectado con seguridad.
UMBRAL_MOVIL = 0.45
# Entre este valor y UMBRAL_MOVIL, la detección se considera dudosa.
UMBRAL_MOVIL_DUDOSO = 0.25

# El recuadro de la mano se amplía esta fracción de su tamaño por cada lado
# antes de comprobar si toca el recuadro del móvil.
MARGEN_MANO = 0.5

# Una detección junto a la mano no cuenta como móvil si (medido con YOLO26s):
# - es pequeña respecto a la mano: un dedo, el hueco de la mano o el boli
#   (falsos positivos al dibujar, escribir o hacer el gesto del teléfono);
# - la mano está en pinza (puntas del pulgar y el índice juntas): así se coge
#   un boli; un móvil se coge con la mano rodeando algo ancho.
MIN_TAMANO_RESPECTO_MANO = 0.40  # área del móvil / área de la mano
MIN_PINZA = 0.25                 # distancia pulgar-índice / tamaño de la palma

# --- Preparación de la sesión (ver preparacion.py) ---------------------------
# Segundos para colocar el sitio de estudio y marcar el móvil antes de empezar.
# None: sin cuenta atrás, la sesión empieza cuando el estudiante pulsa «Empezar».
# Durante la preparación el tiempo no cuenta.
PREPARACION_S = None

# --- Zona del móvil (receta de Ramón Hervás y Laura Villa, ver zona_movil.py) --
# Zona fija con o sin soporte + mano cerca al salir + esperar unos segundos antes
# de avisar. Al empezar, la zona se busca sola en toda la imagen o se marca con el ratón.
PERIODO_BUSQUEDA_ZONA_S = 1.5   # cada cuánto se busca el móvil en toda la imagen
LADO_BUSQUEDA_ZONA = 320        # al buscarlo, la imagen se recorre en cuadros de este lado

# Zona del móvil. Para mirarla se usa el YOLO más preciso descargado (YOLO26m:
# YOLO26 es la última versión de Ultralytics, 27/11). Solo analiza un recorte
# pequeño cada PERIODO_ZONA_S, así que no frena la cámara. Si no está, el de las manos.
MODELO_ZONA = "yolo_m"
UMBRAL_ZONA_BUSCAR = 0.40       # puntuación para dar por encontrado el móvil al buscar la zona
VECES_ZONA_BUSCAR = 2           # veces que se tiene que ver en el mismo sitio al buscarla
MARGEN_ZONA = 0.35              # la zona es el móvil encontrado con este margen
UMBRAL_ZONA = 0.30              # YOLO: el móvil está en la zona
UMBRAL_ZONA_REFERENCIA = 0.50   # YOLO muy seguro: se renueva la imagen de referencia
PERIODO_ZONA_S = 0.4            # cada cuánto se mira la zona
VECES_ZONA_AUSENTE = 2          # comprobaciones seguidas sin el móvil: «posible uso» (~0,8 s)
VECES_ZONA_PRESENTE = 2         # ...y con él: vuelve a estar en su sitio
MARGEN_MANO_ZONA = 0.50         # una mano «cerca» de la zona: tocando la zona ampliada un 50 %
VENTANA_MANO_S = 1.5            # la mano cuenta si estaba cerca hasta 1,5 s antes (o después) de salir
SEGUNDOS_FUERA_AVISO = 1.5      # con mano al salir: «lo ha cogido» tras este tiempo fuera
                                # (+ el margen de 1,5 s de la máquina: aviso a los ~3 s)
SEGUNDOS_SIN_MANO_PREGUNTAR = 6.0  # sin mano: si sigue fuera este tiempo, se pregunta


# Además de YOLO, se mira qué parte de la zona ha cambiado respecto a cómo se veía
# con el móvil. Se compara en COLOR (espacio Lab), no en gris: un móvil oscuro sobre
# una mesa oscura apenas cambia el gris al quitarlo, pero sí el tono. Medido el 26/11
# con el vídeo de Pablo (móvil negro en mesa oscura): con el móvil en su sitio cambia
# un 0-5 %; sin él, un 32-35 %.
DIFERENCIA_PIXEL = 15           # distancia de color (Lab) para contar un píxel como cambiado
# Antes 0,15. Vídeo del 17/12: con el móvil en la zona el cambio es 0,00-0,05
# (YOLO lo ve), pero con la zona VACÍA (móvil negro sobre mesa oscura) daba
# 0,11-0,16, así que a veces se creía que seguía allí y no se paraba el tiempo.
CAMBIO_MAXIMO_ZONA = 0.08
# Si el móvil ha desaparecido de su zona sin que se viera una mano, se pregunta
# tras estos segundos (además de SEGUNDOS_SIN_MANO_PREGUNTAR, que ya se esperaron).
MARGEN_MOVIL_FUERA_S = 1.0

# Modelo para el móvil (va en su propio hilo, no baja los fps de la cámara):
#   "yolo"            YOLO26n con onnxruntime, ~20 ms. Menos falsos positivos.
#   "objetos_preciso" EfficientDet-Lite2 de MediaPipe, ~175 ms.
#   "objetos"         EfficientDet-Lite0 de MediaPipe, ~60 ms. El que peor detecta.
# Los de MediaPipe confundían con un móvil cosas rectangulares cerca de la mano
# (p. ej., dibujar cuadrados), por eso se usa YOLO (plan B del proyecto).
MODELO_OBJETOS = "yolo"
# Hilos de CPU para YOLO; el resto queda para la cara y las manos.
HILOS_YOLO = 2

# El móvil se busca en un recorte alrededor de cada mano (en vez de en la imagen
# entera reducida), para que salga grande. El recorte es la mano ampliada esta
# fracción de su tamaño por cada lado, con un lado mínimo en píxeles.
MARGEN_RECORTE = 1.0
LADO_MIN_RECORTE = 200

# El resultado del último análisis del móvil sigue siendo válido estos segundos
# (el hilo del móvil puede ir algo por detrás de la cámara). Los cortes más
# largos ya los tolera la máquina de estados.
MEMORIA_MOVIL_S = 0.5

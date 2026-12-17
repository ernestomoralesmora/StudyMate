# StudyMate

Proyecto de Diseño de Sistemas Interactivos (UCLM, curso 26/27).
Autores: Pablo Santillana Fernández y Ernesto Morales Mora.

StudyMate es un compañero de estudio virtual. Usa la cámara para saber si estás
estudiando y pausa el tiempo cuando no lo haces, y planifica las sesiones con un LLM.

**Estado actual: las tres fases montadas (cámara, LLM e interfaz PySide6). Queda afinar
la detección del móvil con pruebas.**

## Requisitos

- Windows 10/11 (probado en un MSI Bravo 15 con la webcam integrada).
- Python 3.11 o superior (desarrollado con 3.14).
- Conexión a internet la primera vez, para descargar los modelos de MediaPipe (unos 12 MB).

## Instalación

Desde la carpeta del repositorio, en PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Si PowerShell no deja activar el entorno, ejecuta antes
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

> No instales `opencv-python` además de `opencv-contrib-python` (MediaPipe ya instala
> este último). Los dos comparten la carpeta `cv2` y se rompen entre sí.

## Ejecutar la aplicación

```powershell
python -m studymate.main
```

Recorrido:
1. **Acceso:** entrar con usuario y contraseña o crear una cuenta. Cada usuario tiene su zoo y
   sus datos en `studymate/data/usuarios/<usuario>/`. La contraseña no se guarda: solo su
   huella (PBKDF2-SHA256 con sal). La primera cuenta se queda con los datos de antes.
2. **La primera vez, crear el zoo:** su nombre (se puede cambiar luego) y las asignaturas,
   cada una con su animal (uno distinto por asignatura) y, si se quiere, sus temas.
3. **Zoo:** un recinto pequeño por asignatura con su avance.
4. **Nueva sesión:** se elige el animal de la asignatura → **cuestionario de esa asignatura**
   (sus temas, que se pueden ampliar; se proponen las respuestas de su última sesión) →
   **plan** (si no convence: «Pedir otro plan», diciendo qué cambiar, o «Editar manualmente»:
   los minutos empiezan en 0 y se escriben los de cada bloque y descanso, sin pasar de lo que
   aguantas concentrado ni de tu tiempo; también se cambia el orden) → **preparación** sin cuenta atrás (dejar el móvil en el soporte y pulsar «Empezar la sesión») → **sesión** por bloques (estudio →
   test → descanso) → **resumen** (nota, autocrítica y su recinto) → vuelta al zoo.

5. **Hacer un test** (botón de cada asignatura): se eligen sus apuntes y el número de preguntas
   (5, 10, 15, 20, 25, 30 o el que se escriba, de 5 a 50) y el asistente las prepara solo sobre esos temas (hay que marcar al menos uno), sin sesión ni cámara. Su nota cambia el zoo
   igual que la de cualquier test.

Cada asignatura es independiente: sus temas, sus sesiones, su avance y sus animales solo
cambian con sus propias sesiones. El **historial** se puede ver por asignatura, y con doble clic
(o Enter) en una sesión se abre entera, con la misma pantalla del resumen del final.

- En la sesión, el tiempo del bloque **se para** mientras usas el móvil o no estás, y suena un
  **pitido** al detectarlo (agudo con el móvil, más grave al irte). Desde la 2.ª vez en un mismo
  bloque, cada pausa **quita 1 min del descanso** siguiente (mínimo 1 min); un bloque entero sin
  pausas **suma 1 min**. Si hay una duda,
  aparece una pregunta abajo: botones o teclas **S** / **N**.
- **Modo presentación** (interruptor en el panel del zoo): cada recinto muestra botones «+» y
  «−» para añadir o quitar animales sin hacer tests, para enseñar cómo cambia el zoo.
- El test se responde con el ratón o con **A**, **B** y **C**; **Enter** pasa a la siguiente.
- **Minimizar durante la sesión:** StudyMate se puede minimizar o dejar detrás de otras ventanas
  (se estudie con apuntes, tablet u ordenador) y sigue contando con las mismas reglas (móvil,
  ausencia…). Mientras tanto aparece abajo a la derecha una **ventana pequeña flotante**,
  estilo Discord (`ui/mini_ventana.py`): el compañero, tu cámara en pequeño, la asignatura, el estado con su color,
  el tiempo estudiado y lo que queda. Si hay una duda, se responde ahí mismo (Sí / No); si el
  móvil no está en su zona, aparece «Lo he guardado». Se puede arrastrar y con «↗» o doble
  clic se vuelve a StudyMate. Al llegar el test o el final, StudyMate se abre sola.
  La ventana flotante solo sale si StudyMate está minimizada o tapada casi entera por otras
  aplicaciones (`ui/visibilidad.py`); hacer clic en otra ventana con StudyMate a la vista no la saca.
- **Mostrar mi cámara:** interruptor en la sesión. Apagado, no te ves (ni en la sesión ni en la
  ventana flotante, que sale más estrecha), pero la detección sigue igual.
- Sin `GROQ_API_KEY` funciona igual, con el plan básico y sin test.
- **Apuntes:** en el cuestionario de cada asignatura se pueden subir PDF, Word (.docx) o
  texto. Se quedan guardados en esa asignatura (solo su texto, en
  `data/usuarios/<usuario>/apuntes/`) y en cada sesión se marcan los que se van a usar. Un PDF
  escaneado, que es solo imagen, no sirve. Para el plan y para el test de cada
  bloque se manda al asistente solo la parte de los apuntes más relacionada con ese tema
  (`llm/apuntes.py`), porque un temario entero no cabe en una consulta.
- Usuarios, zoo e historial se guardan en `studymate/data/` (no se suben al repositorio).

Pruebas sin cámara ni ventana de la lógica de la sesión y el historial:

```powershell
python -m studymate.sesion.pruebas.prueba_sesion
python -m studymate.llm.pruebas.prueba_preguntas
python -m studymate.pruebas.prueba_usuarios
```

## Ejecutar la prueba de la cámara

Con el entorno activado y desde la raíz del repositorio:

```powershell
python -m studymate.vision.pruebas.prueba_camara
```

Se abre una ventana con la imagen de la cámara, el estado detectado y el tiempo estudiado.
La primera vez descarga los modelos en `studymate/vision/modelos/`.

| Tecla   | Acción                                                          |
|---------|-----------------------------------------------------------------|
| `S`     | Responder "sí" a *¿Sigues estudiando?* (estado DUDOSO)          |
| `N`     | Responder "no" (el tiempo pendiente se descarta)                |
| `Q`/Esc | Salir; en la consola se muestra el tiempo total estudiado       |

Opciones:

- `--camara 1`: usar otra cámara (por defecto, la 0, que es la integrada).
- `--permitir-movil`: el móvil o la tablet en la mano no pausan el tiempo
  (dispositivo permitido).

La consola muestra varias líneas `INFO:` de MediaPipe al arrancar. Son normales.

### Otras pruebas

```powershell
# Lógica de estados y temporizador con tiempos simulados (no usa la cámara)
python -m studymate.vision.pruebas.prueba_estados

# Detecciones en bruto (cara, manos, móvil y puntuaciones), para ajustar umbrales
python -m studymate.vision.pruebas.prueba_detectores
```

## Cómo funciona la detección

En cada fotograma se detectan la cara y las manos con MediaPipe. El móvil (clase COCO
`cell phone`) se busca con **YOLO26n** en un hilo aparte, en un recorte alrededor de
cada mano para que salga grande. Con eso, el fotograma sugiere un estado:

| Situación en el fotograma                                    | Estado sugerido |
|--------------------------------------------------------------|-----------------|
| Móvil cerca de una mano con puntuación ≥ 0,45                | USANDO_MOVIL    |
| Móvil cerca de una mano con puntuación entre 0,25 y 0,45     | DUDOSO          |
| Se ve la cara                                                | ESTUDIANDO      |
| No se ve la cara, pero sí las manos                          | DUDOSO          |
| No se ve nada                                                | AUSENTE         |

Un móvil sobre la mesa, lejos de las manos, no cuenta.

El estado solo cambia cuando la nueva situación se mantiene **1,5 segundos** (AUSENTE,
**3,5 s**: con la cabeza agachada la cara se pierde a ratos). Los cortes de menos de 0,5 s
(fallos sueltos del detector) no reinician la cuenta. Al empezar o seguir la sesión, el
estado es lo que se ve en ese momento (no empieza en «Ausente»).

El temporizador solo suma en ESTUDIANDO.

**En la aplicación ya no se pregunta** (17/12: el aviso ocupaba mucho y no se veía bien;
`PREGUNTAR_SI_DUDOSO = False` en `config.py`). Las dudas se resuelven solas: si el móvil
ha desaparecido de su zona, se para el tiempo como con «Usando el móvil» (el panel lo dice
y tiene el botón «He guardado el móvil»); en el resto se sigue contando como estudio.

Con `PREGUNTAR_SI_DUDOSO = True` (y en la prueba por consola), DUDOSO pregunta
*¿Sigues estudiando?*. Como la pregunta distrae, sale poco:

- Solo se pregunta si la duda dura **15 s** seguidos. Mientras tanto, el estado sigue
  como estaba.
- Tras responder, no se vuelve a preguntar en **10 minutos**. Una duda nueva en ese
  tiempo no cambia el estado.

Qué pasa al responder:

- `S`: pasa a **ESTUDIANDO** y se suma el tiempo pendiente. La respuesta vale mientras
  siga la misma duda, así que no vuelve a preguntar.
- `N`: pasa a **AUSENTE**, se pausa y se descuenta el tiempo de duda que ya se había
  contado. En cuanto vuelva a verte, regresa a ESTUDIANDO.
- Si no respondes y la detección vuelve a ESTUDIANDO, el pendiente se suma. Si pasa a
  otro estado, se descarta.

Todos los umbrales están en [`studymate/vision/config.py`](studymate/vision/config.py).

La detección se ejecuta en un hilo aparte de la interfaz. En el MSI va a unos 16 fps.

### Por qué YOLO para el móvil

Primero se usó el detector de objetos de MediaPipe (EfficientDet-Lite), pero confundía
con un móvil cosas rectangulares cerca de la mano, por ejemplo al dibujar cuadrados.
Por eso se pasó a YOLO, que era el plan B del proyecto:

- El modelo va exportado a ONNX y se ejecuta con `onnxruntime`. No hace falta instalar
  Ultralytics ni PyTorch.
- Tarda unos 20 ms por análisis, frente a los ~175 ms de EfficientDet-Lite2.
- El modelo (`studymate/vision/modelos/yolo26n_320.onnx`, ~10 MB) va incluido en el
  repositorio. Cómo se generó: [`herramientas/exportar_yolo.py`](herramientas/exportar_yolo.py).
- Los modelos YOLO de Ultralytics tienen licencia AGPL-3.0.

Para comparar con los detectores de MediaPipe, los dos scripts de prueba admiten
`--modelo objetos_preciso` (Lite2) o `--modelo objetos` (Lite0).

**Privacidad:** los fotogramas se procesan en memoria. No se guardan ni se envían a
internet.

### Zona del móvil (receta de Ramón Hervás y Laura Villa, 30/11)

El estudiante deja el móvil en una **zona fija** de la mesa: mejor **de pie en un soporte, de
cara a la cámara** (YOLO lo reconoce mucho mejor), o tumbado si no hay soporte
(`vision/zona_movil.py`):

1. **Zona fija.** En la preparación se busca el móvil solo (o se rodea con el ratón). Está en
   la zona si YOLO lo ve dentro o si la zona se ve igual que al empezar (comparación en color).
   Si desaparece, solo es un **«posible uso»**: no se avisa.
2. **Mano cerca al salir.** Si había una mano junto a la zona justo cuando desapareció, es que
   **lo han cogido**; si no, puede ser que se haya movido un poco o un fallo de YOLO.
3. **Esperar antes de avisar.** Con mano: «Usando el móvil» y aviso cuando lleva fuera 1,5 s
   (+1,5 s de margen: unos 3 s). Sin mano: si sigue fuera 6 s, también se para el tiempo
   (antes se preguntaba «¿Sigues estudiando?»). Si YOLO ve el móvil en la mano varias imágenes seguidas, también cuenta.

Para mirar la zona se usa el YOLO más preciso descargado (`MODELO_ZONA = "yolo_m"`, YOLO26m).

| Prueba | Orden |
|---|---|
| Sin cámara | `python -m studymate.vision.pruebas.prueba_zona` |
| En directo | `python -m studymate.vision.pruebas.prueba_zona --camara` |
| Comparar YOLO n/s/m | `python -m studymate.vision.pruebas.prueba_zona --camara --comparar` |

### Lo que probamos antes

Antes de la zona probamos otras ideas que descartamos y ya no están en el código: reglas de
tamaño y pinza solas (siguen como apoyo, en `observacion.py`), un verificador con CLIP, un
recuadro marcado sobre el móvil tumbado (comparando la imagen) y una tarjeta con código
ArUco. Lo que medimos en cada una está en el portfolio (apartado 4.5, «Evolución de la
detección del móvil»).

## Fase 2: cuestionario y plan con el LLM

Antes de cada sesión, un cuestionario pregunta el tiempo disponible, cuántos minutos
seguidos aguantas concentrado, el cansancio, los temas, lo que ya sabes y si necesitas el
móvil o la tablet para estudiar, y si quieres test al final de cada bloque (por defecto,
sí) y de cuántas preguntas (por defecto 10). El test va aparte: no se descuenta del tiempo disponible, que es todo para estudiar y descansar. Con eso,
Groq propone un plan de bloques (estudio + descanso; el test va aparte) que
**maximiza el tiempo de estudio**: como cada bloque añade un test y un descanso, usa los
menos bloques posibles, cada uno lo más cerca de lo que aguantas concentrado, **con cifras
redondas** (bloques de 10, 15, 20, 25… min, todos iguales siempre que se pueda) y **descansos
cortos**: la aplicación calcula el mejor reparto (`tiempos_optimos`), se lo pasa al asistente
y, si su plan no lo sigue, conserva sus temas y objetivos con esos tiempos. Por redondear
pueden sobrar unos minutos sin planificar (normalmente 10 o menos); solo en sesiones muy
justas, si redondear haría perder mucho estudio, se usan minutos exactos (p. ej., 9 + 2 + 9
en 20 min).

**Los descansos los calcula la aplicación** (`descanso_para` en `llm/plan.py`) y son cortos:
2 min tras un bloque de hasta 19 min, 3 tras uno de 20 a 29, 4 de 30 a 39, 5 de 40 a 49… y
nunca más de 10 (las pausas cortas reducen la fatiga: Albulescu et al., *PLoS ONE*, 2022). El
cansancio no alarga el descanso: acorta los bloques. Ejemplos con 2 h y 25 min de
concentración: descansado, 4 bloques de 25 con descansos de 3; cansancio medio, 5 de 20 con
descansos de 3; muy cansado, 7 de 15 con descansos de 2. Si en
«Pedir otro plan» pides otros descansos, se respetan. Luego, en la sesión, el descanso cambia
según cómo vaya el bloque: **+1 min** si no has parado ni una vez; desde la 2.ª pausa, **−1 min**
por cada una (mínimo 1).

La aplicación **no se fía del plan**: comprueba que cada bloque cabe en tu concentración
(más corto si estás cansado), que los descansos son razonables y que el total cabe en el
tiempo disponible. Si no cumple, le pide a Groq que lo corrija una vez. Si sigue mal o no
hay conexión, usa un **plan básico** calculado sin LLM y avisa.

### Clave de Groq

Crea una clave en <https://console.groq.com/keys> y guárdala como variable de entorno
(no la pongas en el código ni la subas al repositorio):

```powershell
setx GROQ_API_KEY "tu_clave"
```

Cierra y vuelve a abrir la terminal (o VS Code) para que se aplique.

### Probarlo

```powershell
# Sin conexión: lógica del cuestionario, validación y plan básico con respuestas inventadas
python -m studymate.llm.pruebas.prueba_plan

# Con Groq: rellenas el cuestionario en la consola y ves el plan propuesto
python -m studymate.llm.pruebas.prueba_plan_groq
python -m studymate.llm.pruebas.prueba_plan_groq --apuntes mis_apuntes.txt
```

El último cuestionario se guarda en `studymate/data/perfil.json` (no se sube) y se propone
por defecto la siguiente vez.

> COCO no distingue el móvil de la tablet. Si marcas cualquiera de los dos como permitido,
> ninguno de los dos pausará el tiempo en esa sesión.

## Gamificación: el zoo (un recinto por asignatura)

La pecera ha evolucionado a un **zoo**: cada asignatura del curso tiene su recinto con un
animal que elige el estudiante entre **10** (pez, pingüino, león, jirafa, loro, mono,
tortuga, rana, búho y zorro), uno distinto por asignatura. Cada animal tiene su recinto
(acuario, polo, sabana, selva, playa, estanque, bosque…). En el panel principal se ve el
recinto de cada asignatura con su salud (%) y el **avance**: las últimas sesiones
(color = nota, alto = minutos) y las horas totales.

La **salud es 10 % por animal**: cada recinto empieza con **un animal (10 %)** y llega al
100 % con 10. Los animales cambian con la **nota de cada test** de esa asignatura, tanto el
del final de un bloque como el que se hace con «Hacer un test» (nota sobre 10):

| Nota del test | Qué pasa en el recinto |
|---|---|
| De 8 a 10 (bien) | llega otro animal: +10 % |
| De 5 a 7 (normal) | se queda igual |
| Menos de 5 (suspenso) | se va un animal: −10 % (con 0 %, el recinto se queda vacío y gris) |

La nota y el cambio se ven al acabar el test. Las sesiones no cambian los animales, pero
se califican y se guardan en el avance de cada asignatura. Con el móvil o fuera de la mesa, el
tiempo del bloque se para y la sesión se alarga. La nota de la sesión (de 0 a 100) es
**estudiado / (previsto + tiempo parado)**: si tenías 10 min y el tiempo estuvo parado 2, has
estudiado 10 de 12, un 83. Si terminas antes, lo que no estudiaste también la baja; el test
no influye en esta nota (cambia el zoo).

Muy buena desde 80 y mala por debajo de 50. Las sesiones de menos de 5 minutos no cuentan.
Al acabar, el resumen muestra el estudio previsto, el estudiado de verdad, el tiempo parado
en pausas, de dónde sale la nota y una **autocrítica** en primera persona.

Al acabar el estudio de cada bloque sale una pantalla de paso («¡Se acabó el tiempo de
estudio!») y el test empieza cuando pulsas «Empezar el test» o Enter.

- Reglas: `studymate/gamificacion/zoo.py` (la nota y la autocrítica, en `calificacion.py`).
- Dibujo: `studymate/gamificacion/escena_zoo.py` (Python puro; se pinta con QPainter y se
  puede pasar a SVG).
- Se guarda en `studymate/data/zoo.json`. Si ya había una pecera, la primera vez pasa a ser
  el acuario de una asignatura «General».

```powershell
# Pruebas sin interfaz (y vista previa de los 10 recintos en SVG)
python -m studymate.gamificacion.pruebas.prueba_zoo --svg recintos_svg
```

## Estructura

```
herramientas/
└── exportar_yolo.py     # cómo se exportó YOLO a ONNX (hace falta PyTorch; no se usa al ejecutar)
studymate/
├── main.py              # arranca la interfaz
├── usuarios.py          # registro e inicio de sesión (contraseña con PBKDF2), datos por usuario
├── vision/              # la cámara (prioridad 1)
│   ├── config.py        # umbrales y constantes (margen de 1,5 s, modelos, zona del móvil…)
│   ├── camara.py        # captura de la webcam con OpenCV
│   ├── modelos.py       # rutas de los modelos de MediaPipe y YOLO (y descarga la primera vez)
│   ├── detectores.py    # cara y manos con MediaPipe; móvil con YOLO en un hilo aparte
│   ├── observacion.py   # qué se ve en un fotograma y qué estado sugiere (reglas de la mano)
│   ├── zona_movil.py    # la zona del móvil: está, posible uso, lo ha cogido, desaparecido
│   ├── estados.py       # máquina de estados con el margen de 1,5 s
│   ├── temporizador.py  # cuenta solo en ESTUDIANDO y espera la respuesta a «¿Sigues estudiando?»
│   ├── preparacion.py   # la preparación antes de la sesión (marcar el móvil)
│   ├── motor.py         # hilo de detección que une todo lo anterior
│   └── pruebas/         # scripts de prueba de cada parte (con y sin cámara)
├── llm/                 # el asistente (Groq)
│   ├── cliente_groq.py  # llamadas a Groq con respuesta JSON por esquema
│   ├── apuntes.py       # leer los PDF/Word y elegir qué parte se manda al asistente
│   ├── cuestionario.py  # cuestionario de cada sesión y perfil (RF6)
│   ├── plan.py          # plan de bloques, validación, plan básico, pedir otro y editar (RF7-RF9)
│   ├── preguntas.py     # preguntas tipo test con la correcta repartida entre A, B y C (RF16)
│   └── pruebas/         # pruebas con y sin conexión
├── sesion/
│   ├── controlador.py   # bloques y fases (estudio, test, descanso), pausas, resumen
│   ├── historial.py     # historial de sesiones y estadísticas
│   └── pruebas/
├── gamificacion/
│   ├── calificacion.py  # nota de la sesión (estudiado / previsto + parado) y autocrítica
│   ├── zoo.py           # un recinto por asignatura con su animal (10 a elegir) (RF17)
│   ├── escena_zoo.py    # qué se dibuja en los recintos (Python puro, también a SVG)
│   └── pruebas/
├── ui/                  # interfaz PySide6
│   ├── app.py           # QApplication, estilo y textos de Qt en español
│   ├── ventana.py       # une las pantallas y lleva la sesión
│   ├── estilo.py        # colores y hoja de estilo
│   ├── comun.py         # piezas comunes: tarjetas, selectores de minutos, interruptor, Sí/No
│   ├── companero.py     # la cara del logo con expresiones
│   ├── camara_widget.py # imagen de la cámara y marcar el móvil con el ratón
│   ├── mini_ventana.py  # ventana pequeña flotante al minimizar
│   ├── visibilidad.py   # saber si la ventana está tapada por otra (Windows)
│   ├── zoo_widget.py    # un recinto del zoo animado y el icono de cada animal
│   ├── pintar.py        # pinta con QPainter las figuras de escena_zoo.py
│   ├── dialogo_asignatura.py  # añadir una asignatura y elegir su animal
│   ├── dialogo_guia.py  # guía de uso: botón «Guía» arriba a la derecha del zoo o F1
│   ├── selector_apuntes.py    # subir y marcar los apuntes de cada asignatura
│   └── pantallas/       # acceso, bienvenida (crear el zoo), zoo, elegir, cuestionario,
│                        # plan, preparación, sesión, test, descanso, resumen e historial
└── data/                # usuarios, zoo e historial (JSON, no se suben)
```

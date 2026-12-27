# 04 · Cómo funciona cada módulo

## `simulation/entrypoint.sh`

- **Entra:** variables del compose (`PX4_SIM_MODEL`, `PX4_GZ_WORLD`, `HEADLESS`).
- **Sale:** PX4 y Gazebo en marcha.
- **Por qué existe:** el arranque original de la imagen, en Docker Desktop, envía todo MAVLink a Windows.
  Este desvía solo el enlace de QGroundControl y deja el de control dentro de Docker.

## `control/interface.py`

- **Qué es:** el contrato. `Drone` define las órdenes; `DroneState`, la última telemetría.
- **Por qué:** las misiones no dependen de MAVSDK.
- **Detalle:** los campos empiezan en `None` ("aún no lo sé"). Un `0` sería un dato falso.

## `control/mavsdk_drone.py`

- **Entra:** órdenes (`takeoff`, `hold`, `land`) y telemetría MAVLink.
- **Sale:** el dron se mueve y `state` se mantiene al día.

Ideas importantes:

- **Una tarea por flujo.** MAVSDK entrega posición, batería, etc. por separado. Cada tarea copia lo suyo en
  `state`, y el resto del código lee de un solo sitio.
- **Esperar por condición.** `_wait_for` comprueba el estado hasta que se cumple algo o vence un plazo.
  Ninguna espera es infinita.
- **Vigilar el enlace.** Tras 3 s sin posición, lanza `DroneError`. Sin esto, el programa seguiría
  confiando en la última posición conocida.
- **Proteger `mavsdk_server` de `Ctrl+C`.** La terminal envía esa señal a todos los procesos. En las pruebas
  moría el auxiliar y el dron se quedaba en el aire. Ahora nace con la señal bloqueada.

### Límites y ruta

- **`apply_limits`** escribe los límites en PX4 y **los relee**. Creer que hay geovalla y que no la haya es
  peor que saber que no la hay.
- **`upload_route`** se llama en tierra. Si PX4 rechaza la ruta, el dron ni se arma.
- **`wait_route_end`** distingue "completada" de "PX4 la cortó".
- **`go_to`** pausa la ruta, va a un punto y se queda mirando hacia un rumbo. No llegar a tiempo no es un error: se
  devuelve `False` y la misión sigue.
- **`resume_route`** continúa hacia el punto que tocaba.
- **`track`** manda una consigna de seguimiento y **`stop_tracking`** termina, quieto en el sitio.
- **`in_control`** dice si el modo de vuelo permite dar órdenes. Las dos anteriores no hacen nada si es falso.
- **`return_home`** no manda nada si PX4 ya está bajando: con batería de emergencia, pedirle volver sería
  peor.

## `missions/*.toml` y `control/route.py`

- **Entra:** un archivo con puntos, altura, velocidad y límites.
- **Sale:** un `Route` validado, o la lista de motivos por los que no es seguro.
- **Por qué revisa tramos y no solo puntos:** con una geovalla en forma de U, dos puntos pueden estar dentro
  y la recta entre ellos fuera. También revisa el regreso directo a casa desde cada punto.

## `control/geo.py`

Convierte entre metros `[norte, este]` y latitud/longitud, y calcula si un punto está dentro de un polígono.
Un grado de longitud mide menos cuanto más lejos del ecuador, de ahí el coseno.

## `control/patrol.py`

La misión del hito 2, ampliada en el 5.

- **Entra:** `--route`, `--laps`, `--csv`, `--react`.
- **Sale:** el vuelo, el CSV y un código: 0 completa, 1 fallo, 2 cortada por PX4, 130 cancelada. Un `--route`
  inválido también da 2, sin llegar a volar.

## `control/check_patrol.py` y `tests/breach.py`

`breach.py` empuja al dron contra un límite sin parar. `check_patrol.py` juzga cada vuelo con su CSV. En las
pruebas de límites exige que el límite **se haya rebasado**: si no, no demostrarían nada.

## `simulation/watch_failsafe.sh`

Observa a PX4 tras matar el programa de control. Lo hace desde dentro del simulador porque conectarse con
MAVSDK restauraría el enlace y falsearía la prueba.

## `control/telemetry_log.py`

- **Entra:** `DroneState` y la fase de la misión.
- **Sale:** CSV con 10 filas por segundo.
- **Por qué ritmo fijo:** cada flujo llega a su propia frecuencia; muestrear el estado común da filas
  comparables. `TelemetryTrack` lo relee e interpola entre filas para saber la posición en un instante dado. Escribe a disco en cada fila para no perder los datos si algo se cuelga.

## `control/hover.py`

La misión del hito 1: conectar, esperar, despegar, mantenerse, aterrizar.

- **Entra:** `--altitude` (2-50 m), `--hover` (segundos), `--csv`.
- **Sale:** el vuelo, el CSV y un código: 0 correcto, 1 fallo, 130 cancelado.
- **Lo esencial:** el aterrizaje está en un `finally`, así que se intenta también si algo falla.

## `control/check_flight.py`

- **Entra:** el CSV de un vuelo y lo que se esperaba.
- **Sale:** `[OK]` o `[FALLO]` por criterio.
- **Por qué va aparte:** el código que vuela no debe ponerse su propia nota. Los tests comprueban que
  **suspende** vuelos malos.

## `perception/camera.py`

- **Entra:** el topic de la cámara de Gazebo.
- **Sale:** la imagen más reciente, en BGR, con su hora.
- **Por qué no hay cola:** si YOLO se retrasa, es mejor saltarse imágenes que ver el pasado. Un test lo comprueba
  con un detector lento.

## `perception/detector.py`

- **Entra:** una imagen.
- **Sale:** lista de `Detection`: etiqueta, clase original, confianza y recuadro.
- **Lo esencial:** de las 80 clases de COCO usa cinco, agrupadas en `persona` y `vehiculo`. Descarta las de poca
  confianza y une las repetidas: YOLO puede dar el mismo vehículo como "car" y "truck" a la vez.

## `perception/watch.py`

El programa que une cámara y detector.

- **Entra:** `--out`, `--weights`, `--image-size`, `--seconds`.
- **Sale:** una carpeta con `detections.jsonl`, `frames/` (como mucho uno por segundo) y `metrics.json`.
- **Cierre:** al recibir `Ctrl+C` o `docker stop` termina la imagen en curso y guarda las métricas.

## `perception/check_vision.py`

- **Entra:** esa carpeta y el CSV del mismo vuelo.
- **Sale:** `[OK]` o `[FALLO]` por criterio.
- **Lo esencial:** solo cuenta lo detectado durante la patrulla, y exige que en un mundo vacío casi no detecte nada.
  Un detector que viera personas en todas partes aprobaría sin ese control.

## `simulation/worlds/` y `simulation/models/`

`seguimiento.sdf` tiene una persona que camina en círculo, sin colisión ni gravedad, y dos objetos quietos. `patrulla.sdf` coloca tres personas y cuatro vehículos junto a la ruta. `x500_mono_cam` es el dron de PX4 con
nuestra cámara: 1280x720, 15 Hz e inclinada 40° hacia abajo. Docker lo monta encima del original.

## `scripts/fetch-assets.ps1`

Descarga modelos 3D y pesos con versión fija, y rechaza cualquier archivo cuyo SHA-256 no coincida.

## `events/geolocate.py`

- **Entra:** un recuadro, y la posición y orientación del dron en ese instante.
- **Sale:** `[norte, este]` en metros, o nada si no es fiable: recuadro cortado, dron a menos de 5 m de altura u objeto
  a más de 60 m.
- **Lo esencial:** proyecta el centro del recuadro a media altura del objeto. Usar el borde inferior situaría los coches
  en su lado más cercano, no en su centro.

## `events/tracker.py`

- **Entra:** lo situado en cada imagen.
- **Sale:** eventos con al menos 5 observaciones.
- **Cómo agrupa:** misma etiqueta y a menos de 4 m de donde se vio por última vez. Dos eventos vecinos que casi nunca
  aparecen en la misma imagen se unen.
- **Posición final:** mediana de la cuarta parte de observaciones más cercanas.

## `events/finder.py`

`EventFinder` une una imagen con la posición del dron en ese instante y alimenta el agrupador. Lo usan el parte, en tierra,
y la reacción, en vuelo: así ambos entienden lo mismo por "evento".

## `events/mission.py` y `events/store.py`

`mission.py` lee la carpeta del vuelo y junta telemetría y detecciones. `store.py` guarda dos tablas, `missions` y
`events`. Repetir una misión la sustituye, no la duplica.

## `events/report.py`

- **Entra:** la carpeta de la misión, `--route`, `--laps` y `--db`.
- **Sale:** `report.md`, `report.html` y la base de datos.
- **Lo esencial:** solo dice "Completada" si la telemetría demuestra que recorrió todos los puntos y acabó en tierra.

## `events/check_events.py`

Compara los eventos guardados con la posición real de cada objeto en `patrulla.sdf`: que estén todos, una vez cada
uno, a menos de 2 m, con captura y en el parte.

## `perception/feed.py`

- **Entra:** el resultado de cada imagen, también cuando no hay nada.
- **Sale:** un mensaje UDP con JSON hacia el control, y la cola en la que este los recoge.
- **Por qué UDP:** si nadie escucha o se pierde un mensaje, la percepción no se detiene. La imagen siguiente llega en 70 ms.

## `autonomy/reaction.py`

- **Entra:** los mensajes de la percepción, la telemetría en memoria y la ruta.
- **Sale:** órdenes al dron y `telemetry.inspections.jsonl`, una línea por parada.
- **`plan_view`** elige dónde ponerse: a la distancia a la que el objeto queda en el centro de la imagen (unos 13,5 m a 12 m
  de altura), acercándose o alejándose en línea recta. Rechaza el punto si ir, seguir la ruta o volver a casa desde él
  pasaría a menos de 5 m de la geovalla.
- **`next_target`** elige el evento sin atender más cercano. No para si queda poca batería (umbral de vuelta más 10 puntos) ni
  si se agotó el máximo de paradas. Un objeto lejano espera: la ruta quizá se acerque.
- **"Confirmado"** significa que, parado delante, el objeto aparece en al menos la mitad de las imágenes. Un error pasajero
  de YOLO visto de lejos no lo consigue.

## `autonomy/check_reaction.py`

Compara cada parada con la posición real del objeto y con hacia dónde miraba el dron. Con `--takeover` juzga otra cosa: que,
cuando se ordena volver en plena parada, el programa no recupere el mando.

## Seguimiento: `_follow`, en `autonomy/reaction.py`

- **Acercarse a quien se mueve:** `_approach` corrige el destino por el camino si el objeto ya no está donde estaba.
- **Recuperarlo:** al girar, el dron lo pierde de vista unos segundos y el agrupador lo cuenta después como evento nuevo.
  `_reacquire` busca uno igual, visible ahora y a una distancia que haya podido andar, y pasa a mirarlo.
- **Cuándo empieza:** con el dron ya parado, si está confirmado y va a más de 0,5 m/s durante 2 s. En marcha, el error de
  posición parecería movimiento.
- **Qué hace, 10 veces por segundo:** estima velocidad, predice dónde estará en un segundo, calcula desde dónde verlo centrado y
  manda ese punto, a 5 m como mucho del dron para no correr demasiado.
- **Junto a la geovalla:** si el punto no es seguro, espera en el último que lo era y solo gira.
- **Cuándo acaba:** `follow_s` cumplidos, 3 s sin verlo, batería cerca del umbral, o PX4 o un piloto al mando. Queda escrito en
  `telemetry.inspections.jsonl`, con el recorrido del objeto.

## `autonomy/check_follow.py`

Calcula dónde estaba de verdad la persona en cada instante, con la fórmula de su círculo y el reloj del simulador. Con eso juzga
si el dron la situaba bien, le apuntaba y mantenía la distancia, y que no siguiera a lo que está quieto.

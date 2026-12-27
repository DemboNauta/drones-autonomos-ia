# 06 · Decisiones técnicas

## D1. Docker Desktop en vez de instalar en Ubuntu/WSL2

PX4 publica una imagen oficial con PX4 y Gazebo compilados: versión exacta y arranque con un comando.
Instalar en Ubuntu obliga a mantener dependencias a mano y es más difícil de reproducir.
**Coste:** menos directo de depurar y unos 3 GB de imagen.

## D2. `mavsdk-grpc` 4.6.0, no `mavsdk`

En la versión 4, el nombre `mavsdk` de PyPI pasó a ser una librería distinta con otra API. La de siempre,
con `asyncio`, sigue como `mavsdk-grpc`. Se elige por madurez y porque casi todos los ejemplos la usan.
**Coste:** un proceso auxiliar. La interfaz `Drone` permite cambiarla.

## D3. ROS 2 después del MVP

Los hitos 1-4 no lo necesitan, y añade conceptos y puentes a la vez que se aprende PX4. Además, al decidirlo
(diciembre de 2026), la imagen oficial con PX4, Gazebo y ROS 2 solo tenía versiones beta.

## D4. Contenedores con red compartida

**Alternativa:** publicar UDP 14540 y ejecutar Python en Windows. Descartada porque mezcla redes y
cortafuegos. **Coste:** al recrear `sim` hay que recrear `gui`.

## D5. Entrypoint propio

El de la imagen manda el enlace de control a Windows, donde no hay nadie escuchando.
**Coste:** revisarlo al subir de versión de PX4.

## D6. Ventana 3D separada y con GPU

La simulación no depende de la ventana, así que las pruebas no la necesitan. Se conecta a WSLg desde
Docker Desktop, sin Ubuntu. Verificado: `GL_RENDERER = D3D12 (NVIDIA GeForce RTX 2080 Ti)`.
**Riesgo:** la ruta `/run/desktop/mnt/host/wslg` es interna de Docker Desktop y podría cambiar.

## D7. CSV para la telemetría

Se abre con cualquier herramienta. Los eventos del hito 4 irán en SQLite, que permite hacer consultas.

## D8. Un solo programa de control a la vez

Dos programas escuchando en UDP 14540 se reparten los mensajes y ambos creen haber perdido el enlace
(comprobado). `fly.ps1` usa un nombre de contenedor fijo, y Docker rechaza el segundo.

## D9. Licencia AGPL-3.0

Es la de Ultralytics YOLO, la que usamos para detectar. Usar la misma en un repo público evita conflictos.
**Alternativa:** un detector con licencia permisiva, si algún día se quiere cerrar el código.

## D10. La ruta la vuela PX4 (modo misión), no nuestro programa

**Alternativa:** ir mandando cada punto desde Python. Descartada porque un cuelgue detendría la patrulla a
medias. **Coste:** cambiar la ruta en pleno vuelo es menos directo; se verá al seguir objetivos.

## D11. Los límites se configuran, no se heredan

Los valores por defecto de PX4 1.18 en este simulador no servían:

| Ajuste | Por defecto | Problema |
|---|---|---|
| `GF_ACTION` | 2 (detenerse) | Se quedaría parado fuera hasta agotar la batería |
| `RTL_RETURN_ALT` | 30 m | Volver a casa rompería nuestro techo de 20 m |
| `BAT_CRIT_THR` | 7 % | Muy justo para regresar |
| `SIM_BAT_MIN_PCT` | 50 % | La batería simulada nunca baja más: el failsafe jamás saltaría |

## D12. La geovalla se dibuja hacia dentro

El dron no se para en seco. Empujado a 5 m/s rebasó la geovalla **entre 8 y 9 m**, y el techo hasta 2 m
subiendo a 2 m/s. Si hay un límite real que no se puede cruzar, la geovalla debe ir al menos 10 m antes, y
más si se vuela más rápido o con viento (no probado).

## D13. Pruebas en paralelo

Cada escenario del hito 2 tiene su simulador, con otro nombre de proyecto de Compose. Los seis tardan unos dos
minutos y mantienen el tiempo real en este equipo (6 núcleos).

## D14. La cámara se dibuja en la GPU sin pantalla

Medido con el dron en tierra y la cámara original de PX4 (1280x960 a 30 Hz):

| Vía | FPS | CPU del simulador |
|---|---|---|
| Por defecto (CPU) | 22,3 | 497 % (cinco núcleos) |
| GPU sin pantalla (EGL) | 29,7 | 135 % |
| GPU con pantalla (WSLg) | 30,1 | 128 % |

Se elige EGL: rinde casi igual y no depende de una ventana. **Coste:** el simulador exige ahora GPU NVIDIA.

## D15. Leer Gazebo directamente, sin ROS 2 ni vídeo por red

Los bindings oficiales de gz-transport entregan la imagen original con su hora. **Coste:** solo existen como paquetes de
Ubuntu, así que la imagen de percepción parte de Ubuntu 24.04. Con un dron real solo cambiaría `camera.py`.

## D16. YOLO26 `m` a 960 px

Comparados sobre los mismos 182 frames de una patrulla, usando la posición conocida de cada objeto. "Vistos" son
objetos bien encuadrados que se detectaron. Todos con umbral 0,4 y el simulador parado:

| Modelo | Personas | Vehículos | Tiempo |
|---|---|---|---|
| `n` a 960 | 18 de 18 | 15 de 36 | 17,7 ms |
| `s` a 960 | 18 de 18 | 26 de 36 | 19,5 ms |
| **`m` a 960** | **18 de 18** | **30 de 36** | **18,8 ms** |

El grande cuesta casi lo mismo, porque a este tamaño la GPU no es el cuello de botella. La muestra es pequeña y
de un solo mundo: sirve para elegir, no para presumir de precisión.

## D17. Umbral de confianza distinto por clase

Con 0,4 para todo, YOLO tomaba la **sombra del propio dron** por una persona, con hasta 0,68. Las personas que se veían
enteras daban 0,80 o más. Se pide 0,7 a las personas y 0,4 a los vehículos.
**Coste:** se pierden personas cortadas por el borde de la imagen, que suelen aparecer enteras en otro frame.
**Límite:** está ajustado a este simulador. Con imágenes reales habría que medirlo de nuevo.

## D18. JSON por líneas para las detecciones

Una línea por imagen: se puede leer aunque el programa muera a medias. Los eventos, que hay que consultar, irán en
SQLite.

## D19. Duplicados: solape sobre el recuadro pequeño, no IoU

YOLO dio a la vez un coche entero y solo su mitad. Con IoU se parecían un 63 %, por debajo del umbral, y salieron dos
eventos. Midiendo qué parte del pequeño queda dentro del grande, el resultado es 100 %. **Coste:** un vehículo tapado casi
por completo por otro se contaría como uno.

Además, el agrupador ya no se fía de una sola imagen: para creer que hay dos objetos juntos exige verlos a la vez en cinco.

## D20. No situar nada hasta que el dron avanza 5 m

Al despegar, PX4 cree mirar 6 o 7 grados más allá de donde mira; pasa también en su mundo original. Al avanzar, lo corrige con
el GPS. Un coche a 21 m salía desviado 2,6 m; ignorando esas imágenes, 0,3-0,6 m.
**Coste:** no se registra lo visto únicamente durante el despegue.

## D21. Parte calculado al aterrizar

**Alternativa:** registrar eventos en vuelo. Descartada en el MVP. Desde el hito 5 también se calculan en vuelo para
reaccionar ([D23](#d23-udp-local-entre-percepción-y-control)), pero el parte se sigue haciendo en tierra: se puede repetir.

## D22. Parte en HTML de un solo archivo

Lleva dentro imágenes y mapa: se puede enviar o archivar sin perder nada, y no necesita internet. El Markdown se genera
también porque se lee en cualquier editor.

## D23. UDP local entre percepción y control

**Alternativas:** que el control lea `detections.jsonl` mientras se escribe, un gestor de mensajes (ZeroMQ, MQTT) o ROS 2.
Un mensaje UDP con JSON no añade dependencias, tarda menos que mirar un archivo cada poco y no bloquea a la percepción si nadie
escucha. **Coste:** puede perderse algún mensaje, y solo sirve dentro de la misma máquina. Con ROS 2 se sustituiría por un topic.

## D24. Pausar la misión de PX4, no volarla nosotros

**Alternativa:** modo Offboard, con nuestro programa mandando consignas sin parar. Aquí PX4 sigue llevando la ruta y solo se le
pide ir a un punto y reanudarla. Si el programa muere en plena parada, PX4 se queda quieto, detecta que falta el enlace y
vuelve. Seguir a algo en movimiento sí necesita Offboard ([D27](#d27-seguir-con-offboard-y-consignas-de-posición)).

## D25. PX4 y el piloto mandan más que la reacción

Antes de cada orden se mira el modo de vuelo, y se calla si no es `MISSION`, `HOLD` u `OFFBOARD`. Pero PX4 informa de su modo una vez por
segundo: una orden podría cruzarse con una vuelta por batería recién decidida y anularla. Por eso no se empieza ninguna parada
con menos de 10 puntos sobre el umbral de vuelta. **Límite:** el cruce sigue siendo posible, por menos de un segundo, si es una
persona quien toma el mando.

## D26. Acercarse en línea recta y sin cambiar de altura

El objeto queda centrado en la imagen y el movimiento es fácil de comprobar contra la geovalla. **Coste:** no hay detección de
obstáculos. Vale en este mundo, que está despejado; en uno real habría que limitar las paradas o añadir sensores.

## D27. Seguir con Offboard y consignas de posición

**Alternativas:** el modo *Follow Me* de PX4, que ya sabe perseguir, o mandar velocidades. Follow Me no deja comprobar cada punto
contra nuestra geovalla y nuestra vuelta a casa. Y MAVSDK repite la última consigna aunque nuestro programa se atasque: con una
velocidad, el dron seguiría alejándose; con una posición, llega y se queda. **Coste:** hay que compensar a mano el retraso.

Si el programa muere del todo, dejan de llegar consignas y PX4 vuelve a casa (`COM_OBL_RC_ACT` = 3).

## D28. Un seguimiento corto y limitado

30 segundos y uno por misión: el trabajo es patrullar. Además, **no se reconoce a nadie**: si se pierde a una persona y aparece otra,
el sistema no sabe si es la misma. Sin ese límite podría pasar la batería persiguiendo a quien ya siguió.

## D29. Reconocer al perdido en la inspección, no en el agrupador

Quien camina y desaparece 3 s reaparece a más de 4 m, y el agrupador lo cuenta como otro. **Alternativa:** aceptar en el
agrupador distancias mayores cuanto más tiempo pase. Descartada: uniría personas distintas en cualquier patrulla. En una
inspección el riesgo es pequeño, porque solo se adopta al nuevo como objetivo; si resulta estar quieto, el original sigue pendiente.
**Coste:** el parte puede mostrar a la misma persona en dos eventos.

## D30. La ruta se da por completa también por la posición

Al acabar, PX4 vuelve a casa solo. Si ese cambio de modo llega antes que el aviso del último punto, la patrulla parece cortada por
seguridad. En los vuelos grabados el aviso ganaba por 0,1-0,7 s, hasta que en uno perdió. Ahora también vale haber estado parado a
menos de 1 m del último punto. **Alternativa:** esperar un poco más al aviso. Descartada: no hay un plazo que lo garantice.

## D31. El simulador no pide nada a internet al arrancar

El modelo del coche azul enlazaba sus texturas a un servidor. Un día respondió con un error 502, el coche salió gris y liso, y YOLO
no lo reconoció ni una vez. `fetch-assets.ps1` cambia ahora esos enlaces por la textura incluida en el modelo.
**Coste:** las ruedas no la traen y van en negro.

## D32. El encuentro con la persona se sincroniza en la prueba

Camina en círculo, y según el momento del despegue el dron podía no cruzarse con ella. La prueba del hito 6 lanza ahora el programa
siempre en el mismo punto de su vuelta. **Límite:** así se comprueba cómo la sigue, no cuántas veces la encontraría una patrulla cualquiera.

## Dos capas de seguridad

1. **Nuestro código** aterriza (`fly.ps1`) o vuelve a casa (`patrol.ps1`) ante un error o `Ctrl+C`.
2. **PX4**, si el programa muere de golpe. Comprobado con `docker kill` en vuelo: PX4 pierde el enlace, entra en
   failsafe, vuelve a casa, aterriza y desarma. Lo decide su parámetro `NAV_DLL_ACT`, que vale 2 (volver).

La segunda capa es la importante: no depende de que nuestro programa siga vivo.

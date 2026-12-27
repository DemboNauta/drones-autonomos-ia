# 02 · Conceptos clave

Para alguien que viene de la IA y empieza en robótica.

## PX4: el piloto

Programa de código abierto que mantiene el dron estable. Lee sensores, estima dónde está y mueve
los motores. Le dices "sube a 10 m" y él calcula la potencia de cada hélice.

Su pieza central es el **estimador (EKF2)**: combina GPS, acelerómetro, giróscopo, brújula y barómetro,
todos ruidosos, en una sola estimación de posición. Tarda unos segundos en converger tras arrancar; por
eso hay que esperar antes de despegar.

**SITL** (*software in the loop*) significa ejecutar PX4 en el PC en vez de en su placa. El código de
vuelo es el mismo; cambian los sensores y motores, que son simulados.

## Gazebo: el mundo

Simulador de física. Recibe la velocidad de los motores, calcula cómo se mueve el dron y devuelve lo que
medirían sus sensores. Forman un bucle cerrado:

```mermaid
flowchart LR
  A["Gazebo: física"] -->|sensores simulados| B["PX4: estima y controla"]
  B -->|velocidad de motores| A
```

El **factor de tiempo real (RTF)** indica si la simulación va al día: 1 = un segundo simulado por segundo
real; 0,5 = a cámara lenta. En este equipo se midió 1,00.

## MAVLink: el idioma

Protocolo de mensajes pequeños para drones. Cada mensaje tiene un número y campos fijos. Los más
importantes:

- `HEARTBEAT`: "sigo aquí", cerca de una vez por segundo. Si deja de llegar, el enlace se da por perdido.
- `GLOBAL_POSITION_INT`: posición y altura.
- `COMMAND_LONG`: una orden, como armar o aterrizar.

Aquí viaja por **UDP**, que no garantiza la entrega. Por eso las órdenes llevan confirmación (`ACK`).

## MAVSDK: la librería

Evita manejar mensajes MAVLink a mano. En Python usas `await drone.action.takeoff()`.
El paquete `mavsdk-grpc` tiene dos partes: tu código Python y `mavsdk_server`, un proceso auxiliar que
habla MAVLink. Se comunican por gRPC.

**Aceptar no es completar.** `takeoff()` vuelve cuando PX4 acepta la orden, con el dron aún en el suelo.
Hay que mirar la telemetría para saber si llegó arriba.

## Misión, failsafe y parámetros

- **Misión:** lista de waypoints guardada en PX4. La recorre solo, sin pedir permiso en cada punto.
- **Offboard:** lo contrario. Un programa manda consignas sin parar, por ejemplo una velocidad. Da más
  control, pero si el programa calla, PX4 activa un failsafe. Lo usamos para intentar romper los límites.
- **Parámetros:** ajustes de PX4 con nombre, como `GF_ACTION`. Hay más de mil.
- **Failsafe:** PX4 deja de obedecer y hace lo seguro. Con los ajustes de aquí espera antes unos 5 s
  quieto (`COM_FAIL_ACT_T`), para dar tiempo a una persona a intervenir.

| Parámetro | Valor | Efecto |
|---|---|---|
| `GF_ACTION` | 3 | Fuera de la geovalla o del techo: volver |
| `GF_MAX_VER_DIST` | de la ruta | Techo en metros |
| `RTL_RETURN_ALT` | de la ruta | Altura de la vuelta a casa |
| `COM_LOW_BAT_ACT` | 3 | Batería crítica: volver. De emergencia: aterrizar |
| `BAT_CRIT_THR`, `BAT_EMERGEN_THR` | de la ruta | Esos dos umbrales |
| `NAV_DLL_ACT` | 2 | Sin enlace: volver |
| `COM_OBL_RC_ACT` | 3 | En Offboard y sin consignas: volver |

## Visión: de la imagen a la detección

**OpenCV** maneja imágenes: convertir colores, dibujar, guardar. **YOLO** es una red neuronal que mira la
imagen una vez y devuelve recuadros con clase y confianza. Usamos una ya entrenada con **COCO**, fotos
cotidianas con 80 clases; no hemos entrenado nada.

- **Confianza:** cuánto se parece a lo aprendido, no la probabilidad de acertar. YOLO dio un 68 % de
  "persona" a la sombra del dron. Por eso el umbral se elige midiendo.
- **Solape:** qué parte de un recuadro cae dentro de otro. Sirve para saber si dos detecciones son el mismo objeto.
  La medida habitual es **IoU** (superficie común entre total); aquí no bastaba ([D19](06-decisiones.md)).
- **FPS y latencia no son lo mismo.** FPS es cuántas imágenes por segundo; latencia, cuánto tarda cada una.
  Se puede ir a 15 FPS y ver el mundo con dos segundos de retraso.
- **p50 y p95:** la mitad de las veces tarda menos que p50, y 95 de cada 100, menos que p95. El p95 enseña los
  tirones que la media esconde.

La **GPU** hace dos trabajos distintos: **dibujar** lo que ve la cámara (OpenGL, sin pantalla gracias a EGL) y
**calcular** la red neuronal (CUDA). Que funcione uno no garantiza el otro.

## Geolocalizar: del píxel al suelo

Cada píxel es una **línea recta** que sale de la cámara. Si sabes dónde está el dron y hacia dónde mira, puedes
seguir esa línea hasta el suelo: ahí está el objeto. Hacen falta:

- **Posición** del dron: latitud, longitud y altura.
- **Orientación**, con tres ángulos: rumbo (*yaw*), cabeceo (*pitch*, morro arriba o abajo) y alabeo (*roll*,
  inclinación lateral). La cámara va fija, así que al acelerar el dron se inclina y la cámara con él.
- **Campo de visión** de la cámara, que dice cuántos grados ocupa cada píxel.

Todo del **mismo instante**. Dos trampas: los errores de ángulo crecen con la distancia (6 grados a 20 m son 2 m), y se
supone que el suelo es plano.

## Reaccionar: percibir, decidir, actuar

Hasta el hito 4 el dron miraba y volaba por separado. Cerrar el bucle es usar lo que ve para decidir qué hace. Tres ideas:

- **Decidir con datos algo viejos.** Entre la foto y la orden pasan décimas de segundo, y a 5 m/s eso son metros. Por eso
  cada detección se sitúa con la posición que tenía el dron *en el instante de la foto*, no con la actual.
- **Latido.** La percepción envía un mensaje por imagen aunque no vea nada. Si solo hablase al detectar, "no hay nada" y
  "estoy muerta" sonarían igual.
- **Ceder el mando.** Puede haber tres jefes: nuestro programa, los failsafes de PX4 y un piloto. Un programa que repite sus
  órdenes sin mirar el modo de vuelo puede anular una vuelta de emergencia.

## Seguir a algo que se mueve

Perseguir es corregir sin parar: medir dónde está, calcular dónde debería ponerse el dron, mandarlo y volver a medir. Se
llama **lazo de control**, y aquí da unas diez vueltas por segundo.

- **Consigna** (*setpoint*): el valor que se pide, aquí una posición y un rumbo. PX4 se encarga de alcanzarla.
- **Retraso:** el dron tarda cerca de un segundo en llegar a la consigna. Si se le manda a donde *está* la persona, va siempre
  por detrás. Se le manda a donde *estará*.
- **Velocidad estimada:** la cámara no mide velocidad. Se ajusta una recta a las posiciones del último segundo y medio; su
  pendiente es la velocidad. Restar solo dos posiciones amplificaría el ruido de cada una.
- **Modo Offboard:** hasta ahora PX4 volaba solo entre órdenes. Aquí depende de consignas continuas y, si faltan, entra en
  failsafe. Hay que decidir de antemano qué hará entonces: volver a casa.

## SQLite

Base de datos en un solo archivo, sin servidor. Se consulta con SQL. La usamos para comparar misiones; para leer una
sola basta el parte.

## ROS 2: el sistema nervioso (futuro)

No es un sistema operativo, sino una forma de dividir un robot en programas (**nodos**) que se comunican
publicando y leyendo **topics**, como `/camera/image`. Aporta librerías de navegación, mapas y
visualización. PX4 se conecta a él mediante **uXRCE-DDS**. No hace falta para el MVP: ver
[decisiones](06-decisiones.md).

## asyncio en este proyecto

Hay que hacer varias cosas a la vez: escuchar telemetría, guardarla y dar órdenes. Con `asyncio`, un
único hilo alterna entre tareas en cada `await`. Consecuencia práctica: **nunca usar `time.sleep()`**,
porque congela también la telemetría; se usa `await asyncio.sleep()`.

## Glosario

| Término | Significado |
|---|---|
| Armar / desarmar | Habilitar / bloquear los motores |
| Preflight | Comprobaciones que PX4 exige antes de dejar armar |
| Hold | Modo en que mantiene posición y altura |
| Offboard | Modo en que un programa externo envía consignas continuas |
| RTL | *Return to launch*, volver a casa |
| Home | Punto de despegue, referencia de la altura relativa |
| Waypoint | Punto de una ruta |
| Geofence / geovalla | Zona de la que el dron no debe salir |
| Failsafe | Reacción automática ante un fallo |
| NED | Ejes norte-este-**abajo**. Subir es velocidad *negativa* en el eje D |
| Yaw | Hacia dónde apunta el morro, en grados |
| GCS | Estación de tierra, como QGroundControl |
| gz-transport | Mensajería interna de Gazebo |
| x500 | Modelo de cuadricóptero que simulamos |
| Inferencia | Usar una red ya entrenada para obtener un resultado |
| Pesos | Archivo con lo aprendido por la red (`yolo26m.pt`) |
| CUDA | Plataforma de NVIDIA para calcular en la GPU |
| EGL | Forma de dibujar con la GPU sin tener pantalla |
| Cabeceo (*pitch*) / alabeo (*roll*) | Inclinación hacia delante o atrás / hacia los lados |
| Consigna (*setpoint*) | Valor que se pide alcanzar: posición, rumbo, velocidad |
| Lazo de control | Medir, corregir y repetir |
| Inspección | Parada para mirar de cerca un evento durante la patrulla |
| Latido (*heartbeat*) | Mensaje periódico que solo significa "sigo vivo" |
| Evento | Un objeto detectado durante la misión, con su posición y horas |
| Avistamiento | Periodo en que se ve un objeto sin perderlo más de 5 s |
| Falso positivo | Detectar algo que no existe |
| WSL2 | Linux dentro de Windows; Docker Desktop se apoya en él |
| WSLg | Parte de WSL que muestra ventanas de Linux en Windows |

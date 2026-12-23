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

## `control/telemetry_log.py`

- **Entra:** `DroneState` y la fase de la misión.
- **Sale:** CSV con 10 filas por segundo.
- **Por qué ritmo fijo:** cada flujo llega a su propia frecuencia; muestrear el estado común da filas
  comparables. Escribe a disco en cada fila para no perder los datos si algo se cuelga.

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

## `perception/` y `events/`

Vacíos hasta los hitos 3 y 4.

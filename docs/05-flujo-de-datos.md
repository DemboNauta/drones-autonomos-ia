# 05 · Flujo de datos

## Telemetría (funciona)

```mermaid
sequenceDiagram
  participant G as Gazebo
  participant P as PX4
  participant S as mavsdk_server
  participant D as MavsdkDrone
  participant C as CSV
  G->>P: sensores simulados
  P->>P: EKF2 estima la posición
  P->>S: MAVLink por UDP 14540
  S->>D: gRPC
  D->>D: actualiza DroneState
  C->>D: lee 10 veces por segundo
```

La posición registrada es la **estimada** por PX4, no la real del simulador. En un dron de verdad tampoco
conocerías la real.

## Órdenes (funciona)

```mermaid
sequenceDiagram
  participant H as hover.py
  participant D as MavsdkDrone
  participant P as PX4
  H->>D: takeoff(10)
  D->>P: fijar altura, armar, despegar
  P-->>D: aceptado (aún en el suelo)
  loop hasta 9,5 m o fin del plazo
    P-->>D: posición
  end
  D-->>H: altura alcanzada
```

## Patrulla y límites (funciona)

```mermaid
sequenceDiagram
  participant T as perimetro.toml
  participant N as patrol.py
  participant P as PX4
  T->>N: ruta y límites
  N->>N: valida
  N->>P: límites, y los relee
  N->>P: ruta
  N->>P: despegar, iniciar ruta
  P-->>N: punto 1, 2, 3...
  alt ruta completa
    N->>P: volver a casa
  else límite alcanzado
    P->>P: failsafe: vuelve sin preguntar
    P-->>N: modo RETURN_TO_LAUNCH
  end
  P-->>N: en tierra y desarmado
```

## Vídeo y detecciones (funciona)

```mermaid
sequenceDiagram
  participant G as Gazebo
  participant C as camera.py
  participant Y as detector.py
  participant W as watch.py
  participant D as data/mission-*
  G->>C: imagen, 15 por segundo
  Note over C: guarda solo la última
  W->>C: dame la más reciente
  C-->>W: imagen y hora
  W->>Y: detectar
  Y-->>W: personas y vehículos
  W->>D: detections.jsonl, frame anotado, metrics.json
```

Cada línea de `detections.jsonl` es una imagen **con** detecciones: `time_utc`, `sim_time_s`, `image` (o `null` si
no se guardó) y `detections`. La latencia que medimos va desde que la imagen llega hasta que hay resultado; no
incluye lo que tarda Gazebo en dibujarla y enviarla.

## Columnas del CSV

| Columna | Significado |
|---|---|
| `time_utc`, `elapsed_s` | Hora UTC y segundos desde el inicio del registro |
| `phase` | `preflight`, `takeoff`, `hover`, `land`, `patrol`, `inspect`, `return` o `done` |
| `latitude_deg`, `longitude_deg` | Posición global |
| `relative_altitude_m` | Altura sobre el punto de despegue |
| `north_m_s`, `east_m_s`, `down_m_s` | Velocidad. `down` negativo = subiendo |
| `yaw_deg` | Orientación del morro |
| `pitch_deg`, `roll_deg` | Cabeceo (positivo = morro arriba) y alabeo (positivo = a la derecha) |
| `battery_percent` | Batería, de 0 a 100 |
| `flight_mode` | Modo de PX4 |
| `landed_state` | `ON_GROUND`, `TAKING_OFF`, `IN_AIR`, `LANDING` |
| `waypoint` | Puntos de la ruta alcanzados. Vacío si no hay ruta |
| `armed`, `ready_to_fly` | Motores habilitados; PX4 permite volar |

## Eventos y parte (funciona)

```mermaid
flowchart LR
  T["telemetry.csv"] -->|posición y ángulos| G["geolocate.py"]
  D["detections.jsonl"] -->|recuadros| G
  G -->|metros norte, este| K["tracker.py"]
  K -->|eventos| S[("missions.db")]
  K -->|eventos| R["report.md<br/>report.html"]
  F["frames/"] --> R
```

La clave de unión es la hora UTC, que llevan ambos archivos. La telemetría va a 10 Hz y la cámara a 15, así que casi nunca
coinciden: se interpola entre las dos filas vecinas.

## Reacción en vuelo (funciona)

```mermaid
sequenceDiagram
  participant W as watch.py
  participant I as Inspector
  participant N as patrol.py
  participant P as PX4
  loop cada imagen
    W->>I: detecciones por UDP, aunque estén vacías
    I->>I: sitúa y agrupa con la telemetría de ese instante
  end
  N->>I: ¿algo que atender?
  I-->>N: sí
  N->>P: ir al punto de vista (pausa la ruta)
  P-->>N: llegada
  I->>I: observa 4 s: ¿confirmado? ¿se mueve?
  opt se mueve
    loop 10 veces por segundo, hasta follow_s
      I->>P: consigna: posición y rumbo (Offboard)
      P-->>I: telemetría
    end
  end
  N->>P: reanudar la ruta
  Note over N,P: si el modo pasa a RETURN_TO_LAUNCH, no se manda nada más
```

Una imagen espera en la cola hasta que hay telemetría posterior a ella, porque la posición se interpola entre dos muestras.
Son como mucho 100 ms.

## Carpeta de una misión

| Archivo | Contenido |
|---|---|
| `telemetry.csv` | El vuelo, 10 filas por segundo |
| `telemetry.inspections.jsonl` | Las paradas, si se voló con `-React`: dónde, si llegó, en cuántas imágenes se vio, si se confirmó y el recorrido si se siguió |
| `detections.jsonl`, `frames/` | Lo que vio YOLO |
| `metrics.json` | FPS y latencias |
| `report.md`, `report.html` | El parte |

`data/missions.db` está fuera porque reúne todas las misiones. La tabla `events` guarda, para cada uno: tipo, primera y última
hora, avistamientos, imágenes, confianza máxima, posición, imagen e
`inspected` (1 confirmado de cerca, 0 sin confirmar, vacío si no hubo parada).

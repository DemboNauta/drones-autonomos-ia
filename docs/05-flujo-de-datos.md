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

## Columnas del CSV

| Columna | Significado |
|---|---|
| `time_utc`, `elapsed_s` | Hora UTC y segundos desde el inicio del registro |
| `phase` | `preflight`, `takeoff`, `hover`, `land`, `patrol`, `return` o `done` |
| `latitude_deg`, `longitude_deg` | Posición global |
| `relative_altitude_m` | Altura sobre el punto de despegue |
| `north_m_s`, `east_m_s`, `down_m_s` | Velocidad. `down` negativo = subiendo |
| `yaw_deg` | Orientación del morro |
| `battery_percent` | Batería, de 0 a 100 |
| `flight_mode` | Modo de PX4 |
| `landed_state` | `ON_GROUND`, `TAKING_OFF`, `IN_AIR`, `LANDING` |
| `waypoint` | Puntos de la ruta alcanzados. Vacío si no hay ruta |
| `armed`, `ready_to_fly` | Motores habilitados; PX4 permite volar |

## Vídeo, detecciones y eventos (previsto)

1. **Vídeo (hito 3):** cámara de Gazebo → gz-transport → OpenCV.
2. **Detecciones (hito 3):** imagen → YOLO → clase, confianza y recuadro.
3. **Eventos (hito 4):** detección + `DroneState` del mismo instante → posición estimada → SQLite → parte.

El punto delicado es "del mismo instante": cruzar una imagen con una posición posterior desplaza el
evento en el mapa.

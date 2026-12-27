# 01 · Arquitectura

Todo lo que aparece aquí existe hoy.

```mermaid
flowchart LR
  subgraph Windows
    PS["scripts/*.ps1"]
    WIN["Ventana 3D"]
    QGC["QGroundControl (opcional)"]
    DATA[("data/")]
  end
  subgraph Docker["Docker Compose: red compartida"]
    subgraph sim
      GZ["Gazebo<br/>mundo y física"]
      PX4["PX4<br/>autopiloto"]
    end
    CTL["control<br/>MAVSDK"]
    GUI["gui"]
    PER["perception<br/>YOLO en GPU"]
    EVT["events<br/>posición, SQLite, parte"]
  end
  PS --> Docker
  GZ -->|sensores| PX4
  PX4 -->|motores| GZ
  PX4 <-->|MAVLink UDP 14540| CTL
  PX4 -->|MAVLink UDP 14550| QGC
  GZ -->|gz-transport| GUI --> WIN
  CTL -->|CSV| DATA
  GZ -->|imágenes| PER -->|JSON, frames| DATA
  PER -->|detecciones en vivo, UDP 47001| CTL
  DATA -->|telemetría + detecciones| EVT
  EVT -->|missions.db, report.html| DATA
```

## Componentes

| Componente | Responsabilidad | Dónde |
|---|---|---|
| Gazebo | Simula el mundo: gravedad, motores, sensores | contenedor `sim` |
| PX4 | Pilota: estabiliza y ejecuta órdenes como "despega" | contenedor `sim` |
| Control | Decide qué órdenes dar y registra telemetría | contenedor `control` |
| Percepción | Mira por la cámara y detecta personas y vehículos | contenedor `perception` |
| Autonomía | Con `-React`, decide qué inspeccionar y desde dónde | contenedor `control` |
| Eventos | Tras el vuelo, une vuelo y detecciones en eventos con posición y escribe el parte | contenedor `control` |
| GUI | Dibuja el mundo. Es solo un espectador | contenedor `gui` |

## Dos niveles de decisión

PX4 corrige el equilibrio cientos de veces por segundo. Nuestro código decide cosas lentas: a qué
altura subir, cuándo aterrizar. Si nuestro código va lento, el dron **no se cae**; sigue estable
esperando órdenes. En un dron real ocurre lo mismo: PX4 iría en la controladora de vuelo y nuestro
código en un ordenador a bordo.

## Quién vuela la patrulla

La ruta se **sube a PX4**, y PX4 la recorre. Nuestro programa solo la inicia y observa. Lo mismo con la
seguridad: geovalla, techo y batería viven en PX4.

```mermaid
stateDiagram-v2
  [*] --> Preparación
  Preparación --> Despegue: límites y ruta aceptados
  Preparación --> [*]: rechazados, no se arma
  Despegue --> Patrulla
  Patrulla --> Inspección: evento nuevo (con -React)
  Inspección --> Patrulla: observado
  Inspección --> Seguimiento: se mueve
  Seguimiento --> Patrulla: tiempo agotado o perdido
  Seguimiento --> Vuelta: PX4 o un piloto toman el mando
  Inspección --> Vuelta: PX4 o un piloto toman el mando
  Patrulla --> Vuelta: ruta completa
  Patrulla --> Vuelta: Ctrl+C
  Patrulla --> Vuelta: PX4 detecta un límite
  Vuelta --> [*]: en tierra y desarmado
  Vuelta --> Aterrizaje: batería de emergencia
  Aterrizaje --> [*]
```

## Quién manda durante una inspección

Un solo bucle, en `patrol.py`, da las órdenes: o espera a que acabe la ruta, o inspecciona. Nunca las dos cosas a la vez.
Antes de cada orden mira el modo de vuelo. Si no es de los suyos (`MISSION`, `HOLD` u `OFFBOARD`), es que manda PX4 o una persona, y
calla. Los límites siguen en PX4: el código nuevo solo elige puntos dentro de ellos.

## Percepción separada del vuelo

`perception` no manda nada al dron: solo cuenta lo que ve. Si YOLO se cuelga, la patrulla sigue, sin reaccionar. Va en otra imagen
porque pesa 11,5 GB y sus dependencias no tienen que ver con volar.

## Eventos después del vuelo

El parte se calcula al aterrizar, a partir de los archivos de la misión. Ventaja: se puede repetir sobre un vuelo
grabado sin volver a volar, y un fallo aquí nunca afecta al dron. Con `-React` los eventos se calculan **además** en
vuelo, con el mismo código (`EventFinder`), para decidir dónde pararse.

## Por qué comparten red

`control`, `perception` y `gui` usan `network_mode: "service:sim"`, así que para todos `localhost` es el mismo.
Evita publicar puertos UDP a través de Windows, una fuente habitual de fallos difíciles de ver.

## Preparado para lo que viene

Las misiones usan la interfaz `Drone` ([interface.py](../src/drone_lab/control/interface.py)), no MAVSDK.

- **ROS 2:** otra clase que cumpla `Drone`, u otros nodos conectados a PX4 por uXRCE-DDS.
- **MCP:** un servidor que exponga métodos de `Drone` como herramientas para un agente. Los límites de
  seguridad deben quedar por debajo de esa capa, para que ninguna orden pueda saltárselos.

# drones-autonomos-ia

A drone autonomy lab that runs entirely in simulation: a drone patrols a perimeter, detects people and vehicles,
and writes a mission report. It is a civil, educational project with no real hardware.

**Status:** milestones 1 to 6 are implemented. The drone patrols within safety limits, detects people and vehicles with
YOLO, stops for a closer look at what it finds, follows what moves, works out where everything is and writes a
mission report. There is no AI agent, ROS 2 or obstacle avoidance yet. See the [roadmap](docs/08-roadmap.md).

![Detections during a patrol](docs/img/deteccion.jpg)

![Map and events in the mission report](docs/img/parte.jpg)

## Quick start

Requirements: Windows 11, an NVIDIA GPU, WSL2 and Docker Desktop
([step-by-step installation](docs/03-instalacion-y-arranque.md), in Spanish).

```powershell
.\scripts\start.ps1 -Gui     # simulator + 3D window
.\scripts\check.ps1          # is everything alive?
.\scripts\fly.ps1            # take off to 10 m, hover for 20 s and land
.\scripts\patrol.ps1         # patrol the perimeter and return home
.\scripts\patrol.ps1 -Vision # same, with detection and a mission report
.\scripts\patrol.ps1 -React  # also stop to inspect what it finds
.\scripts\stop.ps1           # stop everything
```

To see what the detector sees, with boxes and confidence, in the browser:

```powershell
.\scripts\live.ps1                               # latest mission, while a -Vision or -React patrol is flying
.\scripts\video.ps1 "C:\path\flight.mp4"         # recorded real footage, at its original speed
.\scripts\video.ps1 -Stop                        # close the video viewer
```

The video viewer has playback controls and is only reachable from this PC. It uses the same YOLO model and thresholds as
the missions, and also marks animals, which missions ignore. Those
thresholds were tuned in the simulator, so measure again before relying on them with a real camera.

Each milestone has its own end-to-end test, which runs real simulated flights:

```powershell
.\scripts\smoke-hito1.ps1    # milestone 1: flight from code
.\scripts\smoke-hito2.ps1    # milestone 2: safety limits, six flights in parallel
.\scripts\smoke-hito3.ps1    # milestone 3: detection and performance
.\scripts\smoke-hito4.ps1    # milestone 4: events, positions and report
.\scripts\smoke-hito5.ps1    # milestone 5: in-flight reaction
.\scripts\smoke-hito6.ps1    # milestone 6: following a walking person
```

## Documentation

The detailed documentation and the program output are in Spanish.

| Document | Contents |
|---|---|
| [00 Vision and goals](docs/00-vision-y-objetivos.md) | What we are building and what is out of scope |
| [01 Architecture](docs/01-arquitectura.md) | Components, communication and diagram |
| [02 Key concepts](docs/02-conceptos-clave.md) | PX4, Gazebo, MAVLink, MAVSDK, ROS 2 and glossary |
| [03 Installation and startup](docs/03-instalacion-y-arranque.md) | Install, start, stop and verify |
| [04 How each module works](docs/04-como-funciona-cada-modulo.md) | Inputs, outputs and reasons |
| [05 Data flow](docs/05-flujo-de-datos.md) | The path each piece of data takes |
| [06 Decisions](docs/06-decisiones.md) | What was chosen, what was rejected and why |
| [07 Common problems](docs/07-problemas-frecuentes.md) | Cause and solution |
| [08 Roadmap](docs/08-roadmap.md) | Milestones and future phases |
| [09 Learning log](docs/09-diario-de-aprendizaje.md) | What to learn, try and check |

## Structure

```
missions/     routes and limits of each patrol (TOML)
simulation/   PX4 + Gazebo simulator: world, camera and startup
src/drone_lab/
  control/    flight and telemetry
  perception/ camera and YOLO
  events/     events, SQLite and mission report
  autonomy/   in-flight decisions: what to inspect, from where and whom to follow
scripts/      startup, shutdown and checks
docker/       control and perception images
tests/        unit tests and flights that push the limits
data/         missions, telemetry and database (not in git)
```

## Versions and official documentation

| Component | Version | Documentation |
|---|---|---|
| PX4 | 1.18.0 | [SITL images](https://docs.px4.io/v1.18/en/simulation/px4_sitl_prebuilt_packages) |
| Gazebo Harmonic | 8.15.0 (included in the image) | [gazebosim.org](https://gazebosim.org/docs/harmonic/) |
| MAVSDK (`mavsdk-grpc`) | 4.6.0 | [Repository](https://github.com/mavlink/MAVSDK-Python), [rename](https://mavsdk.mavlink.io/main/en/python/migration.html) |
| PyTorch | 2.14.1 with CUDA 12.6 | [pytorch.org](https://docs.pytorch.org/docs/stable/index.html) |
| Ultralytics YOLO26 | 8.4.254 | [docs.ultralytics.com](https://docs.ultralytics.com/models/yolo26/) |
| OpenCV | 4.12.0 | [docs.opencv.org](https://docs.opencv.org/4.12.0/) |
| Python | 3.12 | [docs.python.org](https://docs.python.org/3.12/) |
| Docker Desktop | 4.103.0 | [Windows installation](https://docs.docker.com/desktop/setup/install/windows-install/) |

Docker images are also pinned by digest.

## License

[AGPL-3.0](LICENSE), the same as Ultralytics YOLO. The 3D models of people and vehicles are by OpenRobotics
([Gazebo Fuel](scripts/fetch-assets.ps1), CC0). They are downloaded at startup and are not in the repository.

# drone-autonomy-lab

Laboratorio de autonomía para drones en simulación: un dron que patrulla un perímetro, detecta
personas y vehículos y genera un parte de misión. Proyecto civil y educativo, sin hardware real.

**Estado:** hitos 1 a 5 completos. El dron patrulla un perímetro dentro de unos límites de seguridad, detecta
personas y vehículos con YOLO, se para a mirar de cerca lo que encuentra, calcula dónde está y genera un parte de
misión. Ver el [roadmap](docs/08-roadmap.md).

![Detecciones durante una patrulla](docs/img/deteccion.jpg)

![Mapa y eventos del parte de misión](docs/img/parte.jpg)

## Arranque rápido

Requisitos: Windows 11, GPU NVIDIA, WSL2 y Docker Desktop ([instalación paso a paso](docs/03-instalacion-y-arranque.md)).

```powershell
.\scripts\start.ps1 -Gui     # simulador + ventana 3D
.\scripts\check.ps1          # ¿está todo vivo?
.\scripts\fly.ps1            # despega a 10 m, espera 20 s y aterriza
.\scripts\patrol.ps1         # patrulla el perímetro y vuelve a casa
.\scripts\patrol.ps1 -Vision # igual, con detección y parte de misión
.\scripts\patrol.ps1 -React  # y además se para a inspeccionar lo que encuentra
.\scripts\stop.ps1           # parar todo
.\scripts\smoke-hito1.ps1    # prueba completa del hito 1
.\scripts\smoke-hito2.ps1    # prueba del hito 2: seis vuelos en paralelo
.\scripts\smoke-hito3.ps1    # prueba del hito 3: detección y rendimiento
.\scripts\smoke-hito4.ps1    # prueba del hito 4: eventos, posiciones y parte
.\scripts\smoke-hito5.ps1    # prueba del hito 5: reacción en vuelo
```

## Documentación

| Documento | Contenido |
|---|---|
| [00 Visión y objetivos](docs/00-vision-y-objetivos.md) | Qué construimos y qué queda fuera |
| [01 Arquitectura](docs/01-arquitectura.md) | Componentes, comunicación y diagrama |
| [02 Conceptos clave](docs/02-conceptos-clave.md) | PX4, Gazebo, MAVLink, MAVSDK, ROS 2 y glosario |
| [03 Instalación y arranque](docs/03-instalacion-y-arranque.md) | Instalar, arrancar, parar y verificar |
| [04 Cómo funciona cada módulo](docs/04-como-funciona-cada-modulo.md) | Entradas, salidas y porqués |
| [05 Flujo de datos](docs/05-flujo-de-datos.md) | Recorrido de cada dato |
| [06 Decisiones](docs/06-decisiones.md) | Qué se eligió, qué se descartó y por qué |
| [07 Problemas frecuentes](docs/07-problemas-frecuentes.md) | Causa y solución |
| [08 Roadmap](docs/08-roadmap.md) | Hitos y fases futuras |
| [09 Diario de aprendizaje](docs/09-diario-de-aprendizaje.md) | Qué aprender, probar y comprobar |

## Estructura

```
missions/     rutas y límites de cada patrulla (TOML)
simulation/   simulador PX4 + Gazebo: mundo, cámara y arranque
src/drone_lab/
  control/    vuelo y telemetría
  perception/ cámara y YOLO
  events/     eventos, SQLite y parte de misión
  autonomy/   decisiones en vuelo: qué inspeccionar y desde dónde
scripts/      arranque, parada y comprobación
docker/       imágenes de control y de percepción
tests/        tests unitarios y vuelos que fuerzan los límites
data/         misiones, telemetría y base de datos (fuera de git)
```

## Versiones y documentación oficial

| Componente | Versión | Documentación |
|---|---|---|
| PX4 | 1.18.0 | [Imágenes SITL](https://docs.px4.io/v1.18/en/simulation/px4_sitl_prebuilt_packages) |
| Gazebo Harmonic | 8.15.0 (incluido en la imagen) | [gazebosim.org](https://gazebosim.org/docs/harmonic/) |
| MAVSDK (`mavsdk-grpc`) | 4.6.0 | [Repositorio](https://github.com/mavlink/MAVSDK-Python), [cambio de nombre](https://mavsdk.mavlink.io/main/en/python/migration.html) |
| PyTorch | 2.14.1 con CUDA 12.6 | [pytorch.org](https://docs.pytorch.org/docs/stable/index.html) |
| Ultralytics YOLO26 | 8.4.254 | [docs.ultralytics.com](https://docs.ultralytics.com/models/yolo26/) |
| OpenCV | 4.12.0 | [docs.opencv.org](https://docs.opencv.org/4.12.0/) |
| Python | 3.12 | [docs.python.org](https://docs.python.org/3.12/) |
| Docker Desktop | 4.103.0 | [Instalación en Windows](https://docs.docker.com/desktop/setup/install/windows-install/) |

Las imágenes Docker están fijadas también por digest.

## Licencia

[AGPL-3.0](LICENSE), la misma que Ultralytics YOLO. Los modelos 3D de personas y vehículos son de OpenRobotics
([Gazebo Fuel](scripts/fetch-assets.ps1), CC0) y se descargan al arrancar; no
están en el repo.

# 03 · Instalación y arranque

## Requisitos

- Windows 11 (sirve Home) con la virtualización activada.
- 16 GB de RAM como mínimo; probado con 32 GB.
- Unos 30 GB libres para todo el MVP (estimación).
- GPU NVIDIA con driver reciente. El simulador la usa para la cámara, y YOLO para detectar. Probado con una
  RTX 2080 Ti de 11 GB.

## Instalación

En PowerShell. Windows pedirá permisos de administrador.

1. **WSL2:**

```powershell
wsl --install --no-distribution
```

Si pide reiniciar, reinicia antes de seguir.

2. **Docker Desktop.** Cambia `E:\docker` por la carpeta donde quieras las imágenes:

```powershell
winget install --id Docker.DockerDesktop -e --version 4.103.0 --override 'install --quiet --backend=wsl-2 --wsl-default-data-root=E:\docker'
```

3. **Abrir Docker Desktop** y aceptar sus condiciones. No hace falta cuenta.

4. **Opcional: limitar la memoria de WSL2.** Crea `%USERPROFILE%\.wslconfig` y reinicia Docker Desktop:

```ini
[wsl2]
memory=12GB
processors=10
swap=4GB
```

El primer arranque descarga y construye la imagen de percepción (11,5 GB): unos 15 minutos en el equipo de
desarrollo. También baja los modelos 3D y los pesos de YOLO (130 MB), comprobando su SHA-256.

No hace falta instalar Python, PX4 ni Gazebo: van en los contenedores. Tampoco Ubuntu; en el equipo de
desarrollo está instalado, pero el proyecto no lo usa.

Si PowerShell bloquea los scripts, permite ejecutarlos solo en esa ventana:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

## Uso diario

Con Docker Desktop abierto, desde la raíz del repo:

| Comando | Qué hace |
|---|---|
| `.\scripts\start.ps1` | Arranca el simulador sin ventana |
| `.\scripts\start.ps1 -Gui` | Igual, con ventana 3D |
| `.\scripts\check.ps1` | Comprueba que todo está vivo, sin mover el dron |
| `.\scripts\fly.ps1 -Altitude 15 -Hover 30` | Vuela a 15 m durante 30 s |
| `.\scripts\patrol.ps1 -Laps 2` | Patrulla dos vueltas y vuelve a casa |
| `.\scripts\patrol.ps1 -Route missions/otra.toml` | Patrulla con otra ruta |
| `.\scripts\patrol.ps1 -Vision` | Patrulla detectando y genera el parte en `data/mission-*` |
| `.\scripts\patrol.ps1 -React` | Igual que `-Vision`, se para a mirar de cerca cada persona o vehículo y sigue a lo que se mueva |
| `.\scripts\live.ps1` | Con una patrulla `-Vision` o `-React` en vuelo, enseña en el navegador las imágenes con recuadros y porcentajes |
| `.\scripts\video.ps1 "C:\ruta\vuelo.mp4"` | Pasa la detección por un vídeo real, a su velocidad. `-Stop` lo cierra |
| `.\scripts\stop.ps1` | Para todo. Conserva `data/` |
| `.\scripts\smoke-hito1.ps1` | Reinicia el simulador, vuela y juzga el resultado |
| `.\scripts\smoke-hito2.ps1` | Seis vuelos en paralelo, uno por escenario. No toca tu simulador |
| `.\scripts\smoke-hito2.ps1 -Only fence` | Solo ese escenario |
| `.\scripts\smoke-hito3.ps1` | Dos patrullas con cámara: con objetivos y en un mundo vacío |
| `.\scripts\smoke-hito4.ps1` | Dos misiones completas con parte, comparadas con las posiciones reales |
| `.\scripts\smoke-hito5.ps1` | Cuatro patrullas con reacción: con objetivos, vacía, con poca batería y con vuelta forzada |
| `.\scripts\smoke-hito6.ps1` | Dos seguimientos: uno completo y otro en el que se mata al programa a mitad |

`Ctrl+C` hace **aterrizar** al dron en `fly.ps1` y **volver a casa** en `patrol.ps1`. Espera a que termine: un segundo `Ctrl+C` corta
también el aterrizaje.

## Crear tu propia ruta

Copia [perimetro.toml](../missions/perimetro.toml) y edítala. Los puntos son metros `[norte, este]` desde el
despegue. Antes de volar se comprueba que la ruta quepa en los límites con holgura: 5 m hasta la geovalla y
3 m hasta el techo. Si no, el programa explica por qué y no arma.

El bloque `[react]` solo se usa con `-React`: qué clases merecen una parada, cuánto dura, cuánto puede apartarse el dron
y cuántas paradas hace como máximo. `follow_s` y `max_follows` limitan el seguimiento. **Ojo:** al inspeccionar o seguir, el dron sale de la línea de la ruta. Tiene en cuenta la
geovalla, pero no ve obstáculos: toda la zona de dentro debe estar despejada a la altura de vuelo.

La batería simulada dura 15 minutos. Para vaciarla antes, por ejemplo en 100 s:

```powershell
$env:SIM_BAT_DRAIN = 100
```

Después ejecuta `stop.ps1` y `start.ps1`, y patrulla **en la misma ventana**: en otra, sin la variable, Docker
recrearía el simulador con la batería normal. Para deshacerlo, borra la variable y reinicia igual:

```powershell
Remove-Item Env:SIM_BAT_DRAIN
```

## Ver los resultados de una misión

`patrol.ps1 -Vision` y `-React` dejan todo en `data/mission-<fecha>/`. Abre `report.html` con doble clic: es un solo archivo, con
mapa e imágenes dentro.

Para rehacer el parte de un vuelo grabado (si usaste otra ruta o varias vueltas, añade `--route` y `--laps`):

```powershell
docker compose --profile tools run --rm control drone_lab.events.report data/mission-FECHA
```

Para consultar todas las misiones:

```powershell
docker compose --profile tools run --rm control sqlite3 data/missions.db "SELECT mission, label, count(*) FROM events GROUP BY mission, label"
```

Ambas órdenes necesitan el simulador arrancado, porque comparten su red.

## Cambiar lo que hay en el mundo

Los objetivos están en [patrulla.sdf](../simulation/worlds/patrulla.sdf). Cada uno es un bloque `<include>`;
en `<pose>`, los dos primeros números son metros al **este** y al **norte**, al revés que en las rutas. Después,
`stop.ps1` y `start.ps1`.

Para volar en un mundo vacío, antes de arrancar:

```powershell
$env:SIM_WORLD = 'default'
```

Para volar con una persona que camina en círculo, a la que el dron seguirá con `-React`:

```powershell
$env:SIM_WORLD = 'seguimiento'
```

## Cómo saber que está vivo

`check.ps1` debe mostrar cuatro líneas `[OK]`:

```
[OK]    Docker: v29.10.2
[OK]    Simulador: Up About a minute (healthy)
[OK]    Gazebo: factor de tiempo real 1,00 (ideal 1)
[OK]    PX4: navigation mode: Hold
```

Para mirar por dentro:

```powershell
docker logs -f drone-lab-sim
```

```powershell
docker exec drone-lab-sim gz topic -l
```

```powershell
docker exec drone-lab-sim /opt/px4-gazebo/bin/px4-commander status
```

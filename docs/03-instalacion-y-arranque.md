# 03 · Instalación y arranque

## Requisitos

- Windows 11 (sirve Home) con la virtualización activada.
- 16 GB de RAM como mínimo; probado con 32 GB.
- Unos 30 GB libres para todo el MVP (estimación).
- GPU NVIDIA para la ventana 3D tal como está configurada. El vuelo sin ventana no la usa.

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
| `.\scripts\stop.ps1` | Para todo. Conserva `data/` |
| `.\scripts\smoke-hito1.ps1` | Reinicia el simulador, vuela y juzga el resultado |

`Ctrl+C` durante un vuelo hace **aterrizar** al dron. Espera a que termine: un segundo `Ctrl+C` corta
también el aterrizaje.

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

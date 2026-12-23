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

Se abre con cualquier herramienta. Los eventos del hito 4 irán en SQLite, donde sí hay que consultar.

## D8. Un solo programa de control a la vez

Dos programas escuchando en UDP 14540 se reparten los mensajes y ambos creen haber perdido el enlace
(comprobado). `fly.ps1` usa un nombre de contenedor fijo, y Docker rechaza el segundo.

## D9. Licencia AGPL-3.0

Es la de Ultralytics YOLO, prevista para el hito 3. Usar la misma en un repo público evita conflictos.
**Alternativa:** un detector con licencia permisiva, si algún día se quiere cerrar el código.

## Dos capas de seguridad

1. **Nuestro código** aterriza ante un error o `Ctrl+C`.
2. **PX4**, si el programa muere de golpe. Comprobado con `docker kill` en vuelo: PX4 pierde el enlace, entra en
   failsafe, vuelve a casa, aterriza y desarma. Lo decide su parámetro `NAV_DLL_ACT`, que vale 2 (volver).

La segunda capa es la importante: no depende de que nuestro programa siga vivo.

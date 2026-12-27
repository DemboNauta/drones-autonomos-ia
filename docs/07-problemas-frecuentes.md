# 07 · Problemas frecuentes

**V** = visto en este proyecto. **P** = previsible, no reproducido aquí.

| | Síntoma | Causa | Solución |
|---|---|---|---|
| V | `docker` no se reconoce | Terminal abierta antes de instalar Docker | Abre otra. Los scripts ya lo corrigen |
| P | `Docker no responde` | Docker Desktop cerrado o arrancando | Ábrelo y espera |
| V | `Preflight Fail: No connection to the GCS` en el log de PX4 | PX4 exige una estación conectada para armar | Normal en reposo: desaparece cuando se conecta MAVSDK |
| V | `Enlace perdido: 3.0 s sin recibir posición` | Simulador parado, o dos programas de control | `check.ps1`; deja un solo programa |
| V | `The container name "/drone-lab-control" is already in use` | Ya hay un vuelo en marcha | Espera a que acabe |
| V | `El dron ya está armado` | Un programa anterior murió en vuelo | Espera a que PX4 lo aterrice solo, o `stop.ps1` y `start.ps1` |
| P | `PX4 no responde en udpin://...` | PX4 no envía a localhost | Comprueba que se usa `simulation/entrypoint.sh` |
| V | La batería no baja del 50 % | Valor por defecto del simulador | Resuelto en `docker-compose.yml` (`SIM_BAT_*`) |
| V | Despega a 2,5 m en vez de a la altura pedida | PX4 relee parámetros una vez por segundo y usó el antiguo | Resuelto: espera de 1,5 s antes de armar |
| V | `Switching to Mission is currently not available` | Se inició la ruta recién subida, sin validar | Resuelto: la ruta se sube en tierra |
| V | `ruta no segura` | La ruta no cabe en los límites con holgura | El mensaje dice qué tramo o valor corregir |
| V | El dron vuelve sin acabar la ruta | Failsafe de PX4 | Mira las líneas `PX4 dice` y el código de salida 2 |
| V | `Unsupported image format` en el log de la ventana | Iconos SVG no soportados | Inofensivo |
| P | No aparece la ventana 3D | WSLg o driver de GPU | `docker logs drone-lab-gui`; el vuelo funciona sin ella |
| P | `AttributeError` siguiendo un tutorial de MAVSDK | Instalaste `mavsdk` 4.x, que es otra API | Usa `mavsdk-grpc` ([D2](06-decisiones.md)) |
| P | `not found` al arrancar un `.sh` que sí existe | Finales de línea de Windows | `.gitattributes` lo evita; vuelve a clonar |

| V | La cámara va lenta y el simulador ocupa cinco núcleos | Está dibujando en CPU | Resuelto en `docker-compose.yml` (`GALLIUM_DRIVER`, `/usr/lib/wsl`) |
| V | `Couldn't open display` en el log del simulador | Prueba primero con pantalla y luego sin ella | Inofensivo |
| V | YOLO ve una persona donde está la sombra del dron | Se parece lo bastante para un umbral bajo | Resuelto: umbral 0,7 ([D17](06-decisiones.md)) |
| V | Un vehículo sale dos veces | YOLO lo da como "car" y "truck", o entero y a medias | Resuelto: se unen ([D19](06-decisiones.md)) |
| V | `Enlace perdido` en un vuelo de `smoke-hito2.ps1`, visto una vez | Desconocida. Esa máquina movía seis simuladores a la vez | Repite solo ese vuelo con `-Only`. Si persiste, mira su `.sim.log` |
| V | `PX4 cortó la ruta en el punto 4 de 5` con batería de sobra y la ruta recorrida | El aviso del último punto llegó tarde | Resuelto ([D30](06-decisiones.md)) |
| V | Un coche no se detecta nunca y en las imágenes sale liso | No se pudo descargar su textura | Resuelto ([D31](06-decisiones.md)). Ejecuta `fetch-assets.ps1` |
| V | Posición desviada 2-3 m | Rumbo aún sin corregir tras despegar | Resuelto ([D20](06-decisiones.md)) |
| V | La imagen de percepción se reconstruye entera sin haberla tocado | Git cambió los finales de línea y Docker perdió la caché | Resuelto en `.gitattributes` |
| P | `el dron no llegó a armar` al generar el parte | El vuelo falló antes de despegar | Mira los mensajes de `patrol.ps1` |
| P | `La percepción no envía nada` | `patrol --react` lanzado sin percepción | Usa `patrol.ps1 -React`, que arranca ambas |
| P | `La percepción no responde: se patrulla a ciegas` | YOLO murió o se atascó en vuelo | La patrulla termina sola. Mira el log de percepción |
| P | Un objeto detectado no recibe parada | Lejos, pegado a la geovalla, con poca batería o agotado `max_stops` | Es lo previsto. Revisa `[react]` en la ruta |
| P | Una misma persona sale en varios eventos del parte | Se movía y se dejó de ver: no se sabe si es la misma | Es lo previsto ([D28](06-decisiones.md)) |
| V | La primera construcción tarda unos 15 minutos | PyTorch con CUDA ocupa varios GB | Normal. Las siguientes usan la caché |
| P | `no coincide con el SHA-256 esperado` | El archivo cambió en origen o llegó cortado | Repite. Si persiste, no lo uses y revisa el origen |
| P | `No aparece ninguna cámara en Gazebo` | El simulador se arrancó con una versión anterior | `stop.ps1` y `start.ps1` |

Si nada encaja, empieza de cero y guarda el log:

```powershell
.\scripts\stop.ps1
```

```powershell
.\scripts\start.ps1
```

```powershell
docker logs drone-lab-sim > data\sim.log
```

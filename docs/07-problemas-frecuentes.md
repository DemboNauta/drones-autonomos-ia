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

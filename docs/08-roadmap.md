# 08 · Roadmap

## Hecho

- **Hito 1: vuelo por código.**
- **Hito 2: patrulla con límites de seguridad.**
- **Hito 3: percepción.** Personas y vehículos con YOLO, con FPS y latencia medidos.

Resultados en [el diario](09-diario-de-aprendizaje.md).

## Siguiente: hito 4, eventos y parte

- Agrupar detecciones: un vehículo visto en 80 frames es **un** evento, no 80.
- Calcular dónde está cada objeto. Hay que añadir cabeceo y alabeo a la telemetría.
- Guardarlo en SQLite y generar el parte con tiempos, posiciones y capturas.

Riesgo principal: la precisión de la posición. En el simulador se puede medir, porque sabemos dónde está cada
objeto.

## Después del MVP

1. Seguir objetivos y reaccionar a detecciones.
2. ROS 2 Jazzy.
3. Navegación sin GPS.
4. Agente con MCP para dar órdenes en lenguaje natural.
5. Hardware real, tras estudiar normativa y seguridad.

## Pendiente de probar en la patrulla

- Viento. Los resultados son con aire en calma.
- Pérdida de GPS y fallo de motor.

## Pendiente de probar en la percepción

- Objetivos en movimiento: hoy todos están quietos.
- Fondos con árboles, edificios u otros objetos que confundan.
- Poca luz y otras alturas de vuelo.
- Imágenes reales.

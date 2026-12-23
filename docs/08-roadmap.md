# 08 · Roadmap

## Hecho

- **Hito 1: vuelo por código.**
- **Hito 2: patrulla con límites de seguridad.**

Resultados en [el diario](09-diario-de-aprendizaje.md).

## Siguiente: hito 3, percepción

- Cámara del simulador conectada a OpenCV.
- Personas y vehículos en el mundo simulado.
- YOLO en la GPU, con frames anotados.
- FPS y latencia medidos, por separado para la cámara y para YOLO.

Riesgo principal: la ventana 3D usa la GPU, pero el sensor de cámara sin pantalla va por otra vía (EGL) y
puede acabar en la CPU.

## Resto del MVP

- **Hito 4: eventos.** SQLite y parte de misión con tiempos, posiciones y capturas.

## Después del MVP

1. Seguir objetivos y reaccionar a detecciones.
2. ROS 2 Jazzy.
3. Navegación sin GPS.
4. Agente con MCP para dar órdenes en lenguaje natural.
5. Hardware real, tras estudiar normativa y seguridad.

## Pendiente de probar en la patrulla

- Viento. Los resultados son con aire en calma.
- Pérdida de GPS y fallo de motor.

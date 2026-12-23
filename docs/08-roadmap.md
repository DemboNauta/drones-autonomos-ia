# 08 · Roadmap

## Hecho

- **Hito 1: vuelo por código.** Resultado en [el diario](09-diario-de-aprendizaje.md).

## Siguiente: hito 2, patrulla

- Ruta de 4 o más waypoints formando un perímetro, definida en un archivo.
- Vuelta a casa al terminar.
- Geovalla y altura máxima.
- Vuelta a casa con batería baja.
- Fijar y probar de forma automática el failsafe por pérdida de enlace. Hoy funciona con el valor por defecto.

## Resto del MVP

- **Hito 3: percepción.** Cámara, YOLO, frames anotados, FPS y latencia. Riesgo principal: la ventana 3D usa
  la GPU, pero el sensor de cámara sin pantalla va por otra vía (EGL) y puede acabar en la CPU.
- **Hito 4: eventos.** SQLite y parte de misión con tiempos, posiciones y capturas.

## Después del MVP

1. Seguir objetivos y reaccionar a detecciones.
2. ROS 2 Jazzy.
3. Navegación sin GPS.
4. Agente con MCP para dar órdenes en lenguaje natural.
5. Hardware real, tras estudiar normativa y seguridad.

# 08 · Roadmap

## Hecho

- **Hito 1: vuelo por código.**
- **Hito 2: patrulla con límites de seguridad.**
- **Hito 3: percepción.** Personas y vehículos con YOLO, con FPS y latencia medidos.
- **Hito 4: eventos y parte.** Posición de cada objeto, SQLite e informe en Markdown y HTML.

El MVP está completo. Resultados en [el diario](09-diario-de-aprendizaje.md).

## Después del MVP

1. Reaccionar a detecciones y seguir objetivos. Antes hay que calcular los eventos en vuelo, no al aterrizar.
2. ROS 2 Jazzy.
3. Navegación sin GPS.
4. Agente con MCP para dar órdenes en lenguaje natural.
5. Hardware real, tras estudiar normativa y seguridad.

## Pendiente de probar en la patrulla

- Viento. Los resultados son con aire en calma.
- Pérdida de GPS y fallo de motor.
- Un corte de enlace sin explicar: en una de tres tandas de `smoke-hito2.ps1`, PX4 dejó de emitir en pleno vuelo en uno
  de los seis simuladores. No se ha repetido. Si vuelve a pasar, quedará el log en `data/smoke-hito2/*.sim.log`.

## Pendiente de probar en la percepción

- Objetivos en movimiento: hoy todos están quietos.
- Fondos con árboles, edificios u otros objetos que confundan.
- Poca luz y otras alturas de vuelo.
- Imágenes reales.

## Pendiente de probar en los eventos

- Terreno con desnivel: el cálculo supone suelo plano.
- Objetos a menos de 4 m entre sí que nunca salgan juntos en la imagen: hoy se unirían en un evento.
- Objetos en movimiento con vuelo real; solo está probado con datos sintéticos.

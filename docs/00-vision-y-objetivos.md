# 00 · Visión y objetivos

## Qué construimos

Un dron **simulado** que vigila e inspecciona un perímetro por sí mismo:

1. Patrulla una ruta de puntos.
2. Detecta y sigue personas y vehículos con su cámara.
3. Calcula dónde está lo detectado y lo registra como evento.
4. Reacciona ante detecciones.
5. Vuelve a casa si le queda poca batería.
6. Genera un parte de la misión.

## Para qué

- **Aprender** robótica aérea (PX4, ROS 2, percepción) entendiendo cada pieza.
- **Portfolio público** que cualquiera pueda reproducir.

## Alcance del MVP

| Hito | Resultado |
|---|---|
| 1 | Despegar, mantenerse y aterrizar por código, con telemetría |
| 2 | Patrullar un perímetro con límites de seguridad y vuelta a casa |
| 3 | Detectar personas y vehículos, midiendo FPS y latencia |
| 4 | Registrar eventos y generar el parte de misión |

## Después del MVP

| Hito | Resultado |
|---|---|
| 5 | Reaccionar en vuelo: pararse a mirar de cerca cada persona o vehículo y seguir la ruta |
| 6 | Seguir un rato a lo que se mueve, manteniéndolo centrado |

## Qué queda fuera de momento

- **ROS 2, navegación sin GPS y órdenes en lenguaje natural (MCP).** La arquitectura los tiene en cuenta.
- **Hardware real.** Volar de verdad exige además normativa, seguro y pruebas de seguridad.
- **Identificar personas.** El sistema distingue "persona" de "vehículo", no quién es quién.

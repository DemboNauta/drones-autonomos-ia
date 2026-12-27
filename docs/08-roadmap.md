# 08 · Roadmap

## Hecho

- **Hito 1: vuelo por código.**
- **Hito 2: patrulla con límites de seguridad.**
- **Hito 3: percepción.** Personas y vehículos con YOLO, con FPS y latencia medidos.
- **Hito 4: eventos y parte.** Posición de cada objeto, SQLite e informe en Markdown y HTML.

- **Hito 5: reacción en vuelo.** Se para a mirar de cerca lo que detecta y sigue la ruta.
- **Hito 6: seguimiento.** Sigue durante un rato a lo que se mueve, manteniéndolo centrado.

El MVP eran los cuatro primeros. Resultados en [el diario](09-diario-de-aprendizaje.md).

## Después del MVP

1. ROS 2 Jazzy.
2. Navegación sin GPS.
3. Agente con MCP para dar órdenes en lenguaje natural.
4. Hardware real, tras estudiar normativa y seguridad.

## Pendiente de probar en la patrulla

- Viento. Los resultados son con aire en calma.
- Pérdida de GPS y fallo de motor.
- Un corte de enlace sin explicar: en una de tres tandas de `smoke-hito2.ps1`, PX4 dejó de emitir en pleno vuelo en uno
  de los seis simuladores. No se ha repetido. Si vuelve a pasar, quedará el log en `data/smoke-hito2/*.sim.log`.

## Pendiente de probar en la percepción

- Objetivos en movimiento, salvo una persona andando.
- Fondos con árboles, edificios u otros objetos que confundan.
- Poca luz y otras alturas de vuelo.
- Imágenes reales.

## Pendiente de probar en la reacción

- Obstáculos: el dron no los ve. Solo tiene en cuenta la geovalla.
- Muerte de la percepción en pleno vuelo, o de nuestro programa en plena parada. El comportamiento previsto está en
  [D24](06-decisiones.md) y [07](07-problemas-frecuentes.md), pero no se ha volado.
- Una detección falsa real que provoque una parada: en estos vuelos no ha habido ninguna.
- Por qué la posición sale algo peor que sin paradas (0,59 m de media frente a 0,36).

## Pendiente de probar en el seguimiento

- Vehículos en marcha o personas corriendo: solo se ha seguido a una persona a 1,2 m/s.
- Varias personas a la vez, que se crucen o se tapen.
- Un objetivo que salga de la geovalla. Hay un test de que ese punto se rechaza, pero no se ha volado.
- Batería justa en pleno seguimiento.

## Pendiente de probar en los eventos

- Terreno con desnivel: el cálculo supone suelo plano.
- Objetos a menos de 4 m entre sí que nunca salgan juntos en la imagen: hoy se unirían en un evento.
- Que una misma persona en movimiento cuente como un solo evento. Hoy puede salir en varios.

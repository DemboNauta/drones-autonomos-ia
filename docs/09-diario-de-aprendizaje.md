# 09 · Diario de aprendizaje

## Hito 1 · Vuelo por código (23-12-2026)

### Resultado medido

Última ejecución de `smoke-hito1.ps1`, objetivo 10 m durante 20 s:

| Criterio | Medida |
|---|---|
| Altura estable (error < 1 m) | 9,54-10,02 m |
| Tiempo en el aire | 19,9 s |
| Deriva horizontal (< 1 m) | 0,06 m |
| Final | En tierra y desarmado |
| Telemetría | 495 filas, hueco máximo 0,11 s |

También probado: `Ctrl+C` en vuelo (aterriza), enlace cortado (avisa y termina con error), segundo vuelo
simultáneo (rechazado) y muerte súbita del programa (PX4 vuelve y aterriza solo).

### Qué se aprende

- PX4 pilota y nuestro código decide. Son programas distintos que hablan por MAVLink.
- Que una orden se acepte no significa que se haya cumplido.
- **El fallo más interesante.** `Ctrl+C` funcionaba al enviar la señal solo a Python. Al enviarla a todos los
  procesos, como hace una terminal, moría `mavsdk_server` y el dron se quedaba armado a 3,7 m. Probar el
  camino feliz no lo habría descubierto.

### Pruébalo tú

1. `.\scripts\start.ps1 -Gui` y `.\scripts\fly.ps1`. Compara lo que ves con los mensajes de la terminal.
2. Pulsa `Ctrl+C` durante el vuelo y observa cómo aterriza.
3. Abre el último CSV de `data/` y dibuja `relative_altitude_m` frente a `elapsed_s`. Localiza cada `phase`.
4. Pausa el simulador en pleno vuelo y mira el error. Después, reanúdalo:

```powershell
docker pause drone-lab-sim
```

```powershell
docker unpause drone-lab-sim
```

5. En `check_flight.py`, baja la tolerancia de altura de 1 m a 0,1 m. ¿Qué criterio falla y por qué?

### Comprobación

<details><summary>1. ¿Por qué no se cae el dron si nuestro código Python tarda un segundo en responder?</summary>

Porque la estabilidad la lleva PX4. Nuestro código solo da órdenes de alto nivel.
</details>

<details><summary>2. ¿Por qué <code>takeoff()</code> espera a la telemetría en vez de terminar cuando PX4 acepta?</summary>

Porque PX4 confirma al recibir la orden, con el dron en el suelo. Solo la altura demuestra que ha subido.
</details>

<details><summary>3. En el CSV, <code>down_m_s</code> vale -0,88 durante el despegue. ¿Es un error?</summary>

No. En los ejes NED el tercero apunta hacia abajo, así que subir es velocidad negativa.
</details>

## Hito 2 · Patrulla con límites (23-12-2026)

### Resultado medido

Última ejecución de `smoke-hito2.ps1`:

| Escenario | Qué se fuerza | Qué pasó |
|---|---|---|
| `patrol` | Nada, vuelo normal | 5 de 5 puntos a menos de 0,25 m; aterriza a 0,01 m de casa |
| `fence` | Empujar al norte a 5 m/s | Sale 7,9 m, vuelve y aterriza |
| `altitude` | Subir sin parar | Llega a 21,9 m con techo de 20, vuelve |
| `battery` | Batería que dura 100 s | Vuelve en el punto 5 de 13, con un 20 % |
| `link` | Matar el programa en vuelo | PX4 inicia la vuelta a los 18 s |
| `cancel` | `Ctrl+C` en vuelo | Vuelve a casa y aterriza |

### Qué se aprende

- **Una protección sin probar no es una protección.** Con los valores por defecto, la de batería no habría
  saltado nunca en este simulador.
- **Los failsafe tardan.** El umbral era 25 %, pero la vuelta empezó al 20 %: PX4 espera 5 s antes de actuar,
  y aquí la batería se vacía muy deprisa. Los umbrales necesitan margen.
- **Un dato puede mentir después de tiempo.** Tras aterrizar por emergencia, el contador decía "13 de 13
  puntos" cuando iba por el 3. Lo descubrió el juez independiente, no el programa de vuelo.
- **"Aceptado" no es "aplicado".** PX4 guardó la altura de despegue, pero despegó con la antigua.

### Pruébalo tú

1. `.\scripts\start.ps1 -Gui` y `.\scripts\patrol.ps1`. Sigue el recorrido en la ventana.
2. Copia la ruta, cambia un punto a `[40, 20]` y lee el error.
3. Pon `return_altitude_m = 30`. ¿Por qué se rechaza?
4. Vacía la batería en 100 s ([cómo](03-instalacion-y-arranque.md#crear-tu-propia-ruta)) y vuela con `-Laps 3`.
5. Con el CSV de una patrulla, dibuja longitud frente a latitud. Debe salir el rectángulo.

### Comprobación

<details><summary>1. ¿Por qué la geovalla la vigila PX4 y no nuestro programa?</summary>

Porque debe funcionar también cuando nuestro programa falla o se corta el enlace.
</details>

<details><summary>2. ¿Por qué la prueba de geovalla usa Offboard y no una ruta que se salga?</summary>

Porque una ruta así se rechaza en tierra y el dron nunca llegaría al límite. Offboard lo empuja de verdad.
</details>

<details><summary>3. La batería baja del 10 % durante la vuelta a casa. ¿Qué hace PX4 y por qué no sigue?</summary>

Aterriza donde está. Con tan poca batería, un aterrizaje controlado fuera de casa es mejor que caer por el
camino.
</details>

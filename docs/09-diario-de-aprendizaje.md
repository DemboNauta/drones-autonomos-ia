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

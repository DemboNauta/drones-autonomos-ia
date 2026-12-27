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

## Hito 3 · Percepción (23-12-2026)

### Resultado medido

Una patrulla completa con `patrol.ps1 -Vision`, en una RTX 2080 Ti que a la vez dibujaba el simulador:

| Medida | Valor |
|---|---|
| Cámara | 15,0 FPS, 1280x720 |
| Imágenes procesadas | 1560 de 1560 |
| YOLO, por imagen | 24 ms (p50), 37 ms (p95) |
| Desde que llega la imagen hasta el resultado | 29 ms (p50), 42 ms (p95) |
| Techo de YOLO sin esperar a la cámara | 47 FPS |

Limita la cámara, no YOLO: sobra margen para unos 30 FPS. La latencia no incluye el dibujado en Gazebo.

`smoke-hito3.ps1` vuela dos patrullas a la vez:

| Mundo | Frames con persona | Frames con vehículo | Falsos |
|---|---|---|---|
| Con objetivos | 98 | 208 | No se miden aquí |
| Vacío | 0 | 0 | 0 de 1577 |

Las cifras cuentan frames, no objetos: el mismo coche sale en decenas.

### Qué se aprende

- **Contar aciertos no basta.** El mundo vacío descubrió que YOLO veía una persona en la sombra del propio dron.
  Con objetivos delante, ese error parecía un acierto más.
- **El modelo pequeño no era más rápido.** `m` tarda casi lo mismo que `n` y ve el doble de vehículos. Sin medir
  habríamos elegido peor.
- **Desconfía también de tu medición.** Al comparar modelos salían detecciones "falsas" que eran vehículos reales:
  el cálculo ignoraba que el dron se inclina. Se vio al revisar los casos uno a uno.

### Pruébalo tú

1. `.\scripts\patrol.ps1 -Vision` y abre `frames/` en la última carpeta `data/mission-*`.
2. En `detector.py`, baja `persona` a 0,3 en `MIN_CONFIDENCE` y vuela en el mundo vacío. ¿Qué ve?
3. Mueve un vehículo en `patrulla.sdf`, reinicia el simulador y comprueba que lo sigue detectando.
4. Sube la cámara a 30 Hz en `model.sdf`. ¿Aguanta YOLO? Mira `processed_fps` y el p95.
5. Busca en `frames/` un vehículo sin recuadro. ¿Qué tiene de distinto esa vista?

### Comprobación

<details><summary>1. YOLO aguanta 47 FPS pero procesamos 15. ¿Por qué?</summary>

Porque la cámara envía 15 por segundo. YOLO termina y espera a la siguiente.
</details>

<details><summary>2. Si YOLO tardara 200 ms, ¿por qué no conviene una cola de imágenes?</summary>

Porque llegarían más de las que salen y la cola crecería: cada detección hablaría de un pasado más lejano. Es
mejor saltarse imágenes y mirar siempre la última.
</details>

<details><summary>3. ¿Por qué hay que probar en un mundo vacío?</summary>

Porque un detector que dijera "persona" siempre acertaría en todas las imágenes con personas. Solo sin objetivos se
ven los falsos positivos.
</details>

## Hito 4 · Eventos y parte (23-12-2026)

### Resultado medido

Última ejecución de `smoke-hito4.ps1`, comparando con la posición real de cada objeto:

| Criterio | Con objetivos | Mundo vacío |
|---|---|---|
| Objetos encontrados | 7 de 7 | No hay |
| Eventos de más o repetidos | 0 | 0 |
| Error de posición | 0,36 m de media, 0,64 m el peor | No aplica |
| Eventos con captura | 7 de 7 | No aplica |

También probado: tres vueltas seguidas (siguen siendo 7 eventos, con hasta 5 avistamientos) y una misión cortada por batería,
cuyo parte dice "Interrumpida en el punto 5 de 13".

### Qué se aprende

- **Un ángulo pequeño es un error grande.** El rumbo fallaba 6 o 7 grados al despegar y movía un coche 2,6 m.
- **Lo que pasa una vez puede fallar a la siguiente.** El primer vuelo dio 7 eventos perfectos; el segundo, 8. Bastó una
  imagen con un coche detectado dos veces. Los vuelos grabados permitieron arreglarlo y comprobarlo sin volver a volar.
- **Agrupar en metros, no en píxeles.** El dron se mueve: en la imagen, un coche aparcado cruza la pantalla.
- **Un detalle ajeno al código cuesta caro.** Git cambió finales de línea y Docker reinstaló PyTorch: 15 minutos.

### Pruébalo tú

1. `.\scripts\patrol.ps1 -Vision` y abre `report.html`. Compara el mapa con las posiciones de `patrulla.sdf`.
2. Pasa el ratón por los puntos del mapa.
3. En `tracker.py`, sube `SAME_OBJECT_M` a 10 y rehaz el parte ([cómo](03-instalacion-y-arranque.md#ver-los-resultados-de-una-misión)).
   ¿Cuántas personas quedan y por qué?
4. En `finder.py`, pon `HEADING_SETTLED_M = 0` y mira cuánto se mueve el coche del este.
5. Vacía la batería en 100 s, patrulla con `-Laps 3 -Vision` y lee el resultado del parte.

### Comprobación

<details><summary>1. ¿Por qué hace falta el cabeceo si ya sabemos posición, altura y rumbo?</summary>

Porque la cámara va fija al dron. Al acelerar, el morro baja y la cámara apunta más cerca, aunque el dron no haya
cambiado de rumbo ni de altura.
</details>

<details><summary>2. ¿Por qué la posición final usa las observaciones más cercanas y no la media de todas?</summary>

Porque el mismo error de ángulo desplaza más cuanto más lejos está el objeto. Las lejanas ensucian la media.
</details>

<details><summary>3. ¿Podría <code>check_events.py</code> juzgar un vuelo real?</summary>

No tal cual: necesita la posición verdadera de cada objeto, que aquí da el simulador. En la realidad habría que medirla
antes con un GPS preciso.
</details>

## Hito 5 · Reaccionar en vuelo (23-12-2026)

### Resultado medido

Última ejecución de `smoke-hito5.ps1`, cuatro vuelos:

| Vuelo | Resultado |
|---|---|
| Con objetivos | 7 de 7 inspeccionados y confirmados, una parada por objeto. Ruta completa |
| Mundo vacío | 0 paradas. Ruta completa |
| Batería que se vacía en 100 s | 3 paradas; PX4 vuelve a casa por batería y aterriza |
| Vuelta ordenada en plena parada | El programa cede el mando y el dron vuelve |

Al observar, el dron miraba al objeto con un desvío máximo de 4,4 grados. Error de posición: 0,59 m de media y 1,07 m el peor,
algo más que patrullando sin paradas (0,36 y 0,71). No se ha investigado la causa.

### Qué se aprende

- **Percibir, decidir, actuar.** Es la primera vez que lo que ve la cámara cambia lo que hace el dron.
- **Lo difícil es saber cuándo callar.** Dar la orden de acercarse es una llamada. Asegurarse de no pisar a PX4 llevó más
  código y una prueba propia.
- **El silencio tiene que significar algo.** Por eso la percepción habla aunque no vea nada.
- **Un juez también se equivoca.** El primer vuelo con vuelta forzada salió bien y suspendió: el criterio, heredado de otra
  prueba, exigía haber pasado antes por un punto de la ruta.

### Pruébalo tú

1. `.\scripts\start.ps1 -Gui` y `.\scripts\patrol.ps1 -React`. Mira las paradas y luego la columna "Visto de cerca" del parte.
2. En [perimetro.toml](../missions/perimetro.toml), deja `labels = ["persona"]`. ¿Cuántas paradas hace?
3. Baja `max_detour_m` a 3. ¿Desde dónde mira ahora los objetos?
4. En plena parada, ordena volver y comprueba que nadie lo impide:
   `docker exec drone-lab-sim /opt/px4-gazebo/bin/px4-commander mode auto:rtl`
5. Durante la patrulla, ejecuta `docker kill drone-lab-perception`. ¿Qué dice el programa? ¿Qué hace el dron?

### Comprobación

<details><summary>1. ¿Por qué cada detección se sitúa con la posición del dron en el instante de la foto y no con la actual?</summary>

Porque entre ambas pasan décimas de segundo. A 5 m/s, 0,2 s son un metro de error, y girando es peor.
</details>

<details><summary>2. ¿Por qué no se empieza una parada con la batería justo por encima del umbral de vuelta?</summary>

Porque PX4 podría decidir volver mientras nuestra orden va de camino, y la orden anularía la vuelta. El margen evita que ambas
cosas coincidan.
</details>

<details><summary>3. ¿Qué pasa si nuestro programa muere mientras el dron observa?</summary>

PX4 está en `HOLD`, así que se queda quieto. Al perder el enlace activa su failsafe y vuelve a casa, como en el hito 2.
</details>

## Hito 6 · Seguir a quien se mueve (27-12-2026)

### Resultado medido

Una persona camina en círculo a 1,2 m/s. Última ejecución de `smoke-hito6.ps1`:

| Criterio | Resultado |
|---|---|
| Duración | 31 s y 36 m, hasta agotar el tiempo previsto |
| Persona a la vista | 444 de 464 imágenes |
| Error al situarla | 0,75 m de mediana, 1,05 m el peor |
| Puntería, tras 3 s | 6,3 grados el peor desvío |
| Distancia, tras 3 s | 0,3 m el peor desvío sobre 13,5 m |
| Objetos quietos | Los 2 inspeccionados, ninguno seguido |
| Programa muerto en pleno seguimiento | PX4 inicia la vuelta a los 2 s y aterriza |

### Qué se aprende

- **Los datos mandan sobre la primera explicación.** El dron no conseguía seguir a nadie. La primera causa supuesta, que tardaba en
  llegar, era cierta pero no bastaba. Al comparar segundo a segundo la posición real con lo detectado se vio que en la última parada
  tenía a la persona delante y la ignoraba, porque esperaba a "otra".
- **Un objeto y su identidad son cosas distintas.** Ver una persona es fácil; saber que es la de antes, no.
- **Perseguir es predecir.** Apuntar a donde está deja al dron siempre por detrás.
- **Pensar en qué pasa si el programa se atasca** decide el diseño: por eso se mandan posiciones y no velocidades.
- **Aflojar un criterio o entenderlo.** La distancia se salía por 0,3 m y, otro día, la puntería por 1,5 grados. En ambos casos solo
  al empezar, mientras el dron se colocaba. Ahora se le dan 3 s y después se exige más que antes: el vuelo malo conocido sigue suspendiendo.
- **Los mensajes pueden llegar desordenados.** Un vuelo perfecto se dio por cortado porque "vuelvo a casa" llegó antes que "último
  punto alcanzado". El fallo llevaba ahí desde el hito 2. Ahora también se mira dónde está el dron ([D30](06-decisiones.md)).
- **La prueba también puede fallar.** Dos suspensos no eran del dron: a un coche le faltaba la textura, que venía de internet, y una vez
  la persona no se cruzó con él ([D31 y D32](06-decisiones.md)).

### Pruébalo tú

1. En la misma ventana: `$env:SIM_WORLD = 'seguimiento'`, `.\scripts\start.ps1 -Gui` y `.\scripts\patrol.ps1 -React`. En el mapa del
   parte, la línea naranja es el recorrido de la persona.
2. En `reaction.py`, pon `LEAD_S = 0`. ¿Cuánto cambia la distancia al objeto?
3. En `seguimiento.sdf`, sube la velocidad a 3 y el giro a 0,375 (mismo círculo, corriendo). ¿Aguanta?
4. Pon `follow_s = 0` en `perimetro.toml`: la inspecciona, pero no la sigue.
5. Mata el programa en pleno seguimiento con `docker kill drone-lab-control` y mira qué hace el dron.

Al acabar, `Remove-Item Env:SIM_WORLD`.

### Comprobación

<details><summary>1. ¿Por qué no se decide que algo se mueve mientras el dron se acerca?</summary>

Porque la posición calculada cambia al acercarse y al inclinarse el dron, aunque el objeto esté quieto. Parado, ese error casi
desaparece.
</details>

<details><summary>2. ¿Qué haría el dron si el programa se atascase y las consignas fueran velocidades?</summary>

MAVSDK repetiría la última velocidad y el dron seguiría avanzando hasta que lo parase la geovalla. Con posiciones, llega al último
punto y se queda.
</details>

<details><summary>3. ¿Por qué se conoce la posición real de la persona sin haberla grabado?</summary>

Porque camina en un círculo de radio, velocidad y salida conocidos. Basta el reloj del simulador, que va en cada imagen.
</details>

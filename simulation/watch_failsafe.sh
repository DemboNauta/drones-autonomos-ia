#!/bin/sh
# Observa a PX4 desde dentro, sin MAVLink: conectarse con MAVSDK restauraría el
# enlace y falsearía la prueba de "el programa de control ha muerto".
# Sale con 0 si vuelve a casa por failsafe, aterriza a menos de 2 m y desarma.
BIN=/opt/px4-gazebo/bin
returned=0
for second in $(seq 100); do
    status=$("$BIN/px4-commander" status 2>&1)
    if [ $returned = 0 ] && echo "$status" | grep -q 'navigation mode: Return' \
        && echo "$status" | grep -q 'in failsafe: yes'; then
        returned=1
        echo "[OK] PX4 inicia la vuelta por failsafe: a los $second s"
    fi
    if echo "$status" | grep -q 'Disarmed'; then
        if [ $returned = 0 ]; then echo "[FALLO] desarmado sin haber vuelto por failsafe"; exit 1; fi
        "$BIN/px4-listener" vehicle_local_position -n 1 | awk '
            $1 == "x:" {x = $2} $1 == "y:" {y = $2; seen = 1}
            END {
                d = sqrt(x * x + y * y); ok = seen && d < 2
                printf "[%s] aterriza en casa (< 2 m) y desarma: a %.2f m\n", ok ? "OK" : "FALLO", d
                exit !ok
            }'
        exit $?
    fi
    sleep 1
done
echo "[FALLO] sigue armado tras 100 s"
exit 1

#!/bin/sh
# Sustituye al entrypoint de la imagen de PX4.
#
# El original, en Docker Desktop, envía TODOS los enlaces MAVLink al host
# (Windows). Aquí solo desviamos el de la estación de tierra (QGroundControl,
# UDP 14550). El enlace de control (14540) se queda en localhost, que es donde
# escucha el contenedor "control" al compartir red con este.
set -e

RC=/opt/px4-gazebo/etc/init.d-posix/px4-rc.mavlink
HOST_IP=$(getent ahostsv4 host.docker.internal 2>/dev/null | awk '/STREAM/ {print $1; exit}')

# "-t" ausente = aún sin parchear (el contenedor puede reiniciarse).
if [ "$QGC_LINK" != 0 ] && [ -n "$HOST_IP" ] && ! grep -q 'mavlink start -x -t' "$RC"; then
    sed -i "s/mavlink start -x -u \$udp_gcs_port_local/mavlink start -x -t $HOST_IP -u \$udp_gcs_port_local/" "$RC"
fi

exec /opt/px4-gazebo/bin/px4-gazebo "$@"

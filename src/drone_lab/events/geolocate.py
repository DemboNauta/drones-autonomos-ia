"""De un recuadro en la imagen a una posición en el suelo, en metros [norte, este] desde casa.

Idea: cada píxel es una línea recta que sale de la cámara. Se gira esa línea según hacia dónde
mira el dron y se busca dónde corta el terreno. Supone suelo plano, a la altura del despegue.
"""

import math
from dataclasses import dataclass

from drone_lab.control.geo import Point, to_offset

Vector = tuple[float, float, float]


@dataclass(frozen=True)
class Camera:
    """Debe coincidir con simulation/models/x500_mono_cam/model.sdf; un test lo comprueba."""

    width: int = 1280
    height: int = 720
    horizontal_fov_rad: float = 1.2
    tilt_down_rad: float = 0.70
    height_above_home_m: float = 0.24  # con el dron posado, la cámara ya está a esta altura


# Se proyecta el centro del recuadro, que cae a media altura del objeto, no en el suelo.
HALF_HEIGHT_M = {"persona": 0.9, "vehiculo": 0.8}
EDGE_PX = 5            # un recuadro que toca el borde está cortado: su centro engaña
MIN_ALTITUDE_M = 5.0   # más abajo, la sombra del dron llena la imagen
MAX_DISTANCE_M = 60.0  # hacia el horizonte, un píxel de error son muchos metros


def is_cut(box: list[int], camera: Camera = Camera()) -> bool:
    x1, y1, x2, y2 = box
    return (x1 < EDGE_PX or y1 < EDGE_PX
            or x2 > camera.width - EDGE_PX or y2 > camera.height - EDGE_PX)


def centered_distance_m(label: str, altitude_m: float, camera: Camera = Camera()) -> float:
    """Distancia horizontal a la que el objeto sale en el centro de la imagen, con el dron nivelado."""
    return (altitude_m + camera.height_above_home_m - HALF_HEIGHT_M[label]) / math.tan(camera.tilt_down_rad)


def body_to_world(v: Vector, roll: float, pitch: float, yaw: float) -> Vector:
    """(delante, derecha, abajo) del dron -> (norte, este, abajo). Ángulos en radianes."""
    x, y, z = v
    y, z = y * math.cos(roll) - z * math.sin(roll), y * math.sin(roll) + z * math.cos(roll)
    x, z = x * math.cos(pitch) + z * math.sin(pitch), -x * math.sin(pitch) + z * math.cos(pitch)
    x, y = x * math.cos(yaw) - y * math.sin(yaw), x * math.sin(yaw) + y * math.cos(yaw)
    return x, y, z


def locate(label: str, box: list[int], pose: dict[str, float], home: Point,
           camera: Camera = Camera()) -> Point | None:
    """Posición [norte, este] del objeto, o None si no se puede calcular con garantías."""
    if is_cut(box, camera) or pose["relative_altitude_m"] < MIN_ALTITUDE_M:
        return None
    focal_px = camera.width / 2 / math.tan(camera.horizontal_fov_rad / 2)
    right = ((box[0] + box[2]) / 2 - camera.width / 2) / focal_px
    down = ((box[1] + box[3]) / 2 - camera.height / 2) / focal_px
    # Mismo rayo en ejes del dron: la cámara está inclinada hacia abajo.
    tilt = camera.tilt_down_rad
    ray = (math.cos(tilt) - down * math.sin(tilt), right, math.sin(tilt) + down * math.cos(tilt))
    north, east, fall = body_to_world(
        ray, *(math.radians(pose[a]) for a in ("roll_deg", "pitch_deg", "yaw_deg")))
    if fall <= 0:
        return None  # apunta al cielo
    drop = pose["relative_altitude_m"] + camera.height_above_home_m - HALF_HEIGHT_M[label]
    scale = drop / fall
    if math.hypot(north, east) * scale > MAX_DISTANCE_M:
        return None
    drone = to_offset(home, (pose["latitude_deg"], pose["longitude_deg"]))
    return drone[0] + north * scale, drone[1] + east * scale

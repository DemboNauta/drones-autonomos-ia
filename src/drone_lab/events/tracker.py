"""Agrupa detecciones en eventos: un coche visto en 80 imágenes es un evento, no 80.

Dos detecciones son el mismo objeto si tienen la misma etiqueta y caen cerca en el suelo. Se compara
en metros y no en píxeles porque el dron se mueve: en la imagen, lo quieto también cambia de sitio.
"""

import math
from dataclasses import dataclass, field
from statistics import median

from drone_lab.control.geo import Point

SAME_OBJECT_M = 4.0    # más que el error de posición, menos que la separación entre objetos
MIN_OBSERVATIONS = 5   # con menos imágenes puede ser un error pasajero de YOLO
STEP_M, STEP_S = 1.5, 0.7  # entre imágenes seguidas, un mismo objeto no puede saltar más
NEW_SIGHTING_S = 5.0   # sin verlo este tiempo, la siguiente vez cuenta como otro avistamiento


@dataclass(frozen=True)
class Observation:
    time_utc: str
    time_s: float        # la misma hora en segundos, para restar
    position: Point      # norte, este desde casa
    distance_m: float    # del dron al objeto, en horizontal
    confidence: float
    box: tuple[int, int, int, int]
    image: str | None    # frame guardado, si lo hay


@dataclass
class Event:
    label: str
    observations: list[Observation] = field(default_factory=list)
    numbers: set[int] = field(default_factory=set)  # identidad en la misión; varios si se unieron eventos

    @property
    def position(self) -> Point:
        """Mediana de la cuarta parte más cercana: a más distancia, más pesa un error de rumbo."""
        nearest = sorted(self.observations, key=lambda o: o.distance_m)
        return _median(nearest[:max(MIN_OBSERVATIONS, len(nearest) // 4)])

    @property
    def sightings(self) -> int:
        times = [o.time_s for o in self.observations]
        return 1 + sum(b - a > NEW_SIGHTING_S for a, b in zip(times, times[1:]))

    @property
    def snapshot(self) -> Observation | None:
        """La mejor imagen guardada: donde el objeto se ve más grande."""
        saved = [o for o in self.observations if o.image]
        return max(saved, default=None,
                   key=lambda o: (o.box[2] - o.box[0]) * (o.box[3] - o.box[1]))

    @property
    def latest(self) -> Point:
        """Dónde estaba la última vez. Para algo que se mueve, `position` no significa nada."""
        return _median(self.observations[-5:])

    def velocity(self, since_s: float) -> Point:
        """Metros por segundo hacia el norte y el este, con las observaciones desde ese instante.

        Es la pendiente de la recta que mejor se ajusta a todas ellas: restar solo la primera y la
        última dejaría el resultado en manos del error de dos imágenes.
        """
        recent = [o for o in self.observations if o.time_s >= since_s]
        if len(recent) < MIN_OBSERVATIONS:
            return 0.0, 0.0
        middle = sum(o.time_s for o in recent) / len(recent)
        spread = sum((o.time_s - middle) ** 2 for o in recent)
        return tuple(sum((o.time_s - middle) * o.position[axis] for o in recent) / spread for axis in (0, 1))

    def continues(self, o: Observation) -> bool:
        """Se veía hace un instante y casi en el mismo sitio."""
        last = self.observations[-1]
        return o.time_s - last.time_s < STEP_S and math.dist(o.position, last.position) < STEP_M

    def distance_to(self, position: Point) -> float:
        # Las últimas y no todas: si el objeto se mueve, interesa dónde estaba hace un momento.
        return math.dist(position, self.latest)


def _median(observations: list[Observation]) -> Point:
    return (median(o.position[0] for o in observations), median(o.position[1] for o in observations))


class EventTracker:
    """Se alimenta imagen a imagen, así que también sirve para reaccionar en pleno vuelo."""

    def __init__(self) -> None:
        self._events: list[Event] = []

    def add(self, seen: list[tuple[str, Observation]]) -> None:
        """Añade todo lo visto en una imagen. Primero las parejas sin interrupción y luego las más próximas.

        Solo con la distancia, quien camina y vuelve a pasar por donde se le vio hace un rato se
        asignaría a aquel evento antiguo, y el que se estaba siguiendo quedaría congelado.
        """
        pairs = sorted(
            ((not event.continues(o), event.distance_to(o.position), i, event)
             for i, (label, o) in enumerate(seen) for event in self._events if event.label == label),
            key=lambda pair: pair[:2])
        matched: set[int] = set()
        used: set[int] = set()
        for _, distance, i, event in pairs:
            # Dos objetos de una misma imagen nunca son el mismo evento.
            if distance <= SAME_OBJECT_M and i not in matched and id(event) not in used:
                event.observations.append(seen[i][1])
                matched.add(i)
                used.add(id(event))
        for i, (label, observation) in enumerate(seen):
            if i not in matched:
                self._events.append(Event(label, [observation], {len(self._events)}))

    @property
    def events(self) -> list[Event]:
        """Solo los confirmados, por orden de aparición."""
        merged: list[Event] = []
        for event in self._events:
            twin = next((m for m in merged if _same_object(m, event)), None)
            if twin:
                twin.numbers |= event.numbers
                twin.observations = sorted(twin.observations + event.observations, key=lambda o: o.time_s)
            else:
                merged.append(Event(event.label, list(event.observations), set(event.numbers)))
        return [e for e in merged if len(e.observations) >= MIN_OBSERVATIONS]


def _same_object(a: Event, b: Event) -> bool:
    """Un fallo suelto de YOLO parte un objeto en dos eventos casi en el mismo sitio.

    Para creer que son dos objetos hay que haberlos visto a la vez en varias imágenes.
    """
    if a.label != b.label or math.dist(a.position, b.position) > SAME_OBJECT_M:
        return False
    together = {o.time_utc for o in a.observations} & {o.time_utc for o in b.observations}
    return len(together) < MIN_OBSERVATIONS

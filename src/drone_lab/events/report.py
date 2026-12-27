"""Hito 4: convierte una misión terminada en eventos, base de datos y parte."""

import argparse
import base64
import sys
from collections import Counter
from html import escape
from pathlib import Path

from drone_lab.control.geo import Point
from drone_lab.control.route import load_route

from .mission import Mission, load_mission
from .store import save
from .tracker import Event

NAMES = {"persona": "Persona", "vehiculo": "Vehículo"}


def clock(time_utc: str) -> str:
    return time_utc[11:19]


def summary(mission: Mission) -> list[tuple[str, str]]:
    minutes, seconds = divmod(round(mission.duration_s), 60)
    if mission.completed:
        result = "Completada: ruta entera y en tierra"
    elif mission.landed:
        result = f"Interrumpida en el punto {mission.points_reached} de {mission.points_total}; en tierra"
    else:
        result = "SIN CONFIRMAR: la telemetría acaba antes del aterrizaje"
    count = Counter(e.label for e in mission.events)
    return [
        ("Resultado", result),
        ("Ruta", mission.route.name),
        ("Inicio", f"{mission.started_utc[:10]} {clock(mission.started_utc)} UTC"),
        ("Duración", f"{minutes} min {seconds:02d} s"),
        ("Distancia", f"{mission.distance_m:.0f} m"),
        ("Altura máxima", f"{mission.max_altitude_m:.1f} m"),
        ("Batería", f"{mission.battery_start:.0f} % → {mission.battery_end:.0f} %"),
        ("Personas", str(count["persona"])),
        ("Vehículos", str(count["vehiculo"])),
        ("Paradas para inspeccionar", str(len(mission.inspections))),
    ]


def inspected(stop: dict | None) -> str:
    if stop is None:
        return "No"
    if "follow" in stop:
        return f"Seguido {stop['follow']['end_s'] - stop['follow']['start_s']:.0f} s"
    return "Confirmado" if stop["confirmed"] else "Sin confirmar"


def event_cells(mission: Mission, number: int, event: Event) -> list[str]:
    north, east = event.position
    latitude, longitude = mission.latlon(event)
    return [
        f"E{number}", NAMES[event.label],
        f"{clock(event.observations[0].time_utc)} - {clock(event.observations[-1].time_utc)}",
        str(event.sightings), f"{max(o.confidence for o in event.observations):.0%}",
        f"{north:.1f}, {east:.1f}", f"{latitude:.6f}, {longitude:.6f}",
        inspected(mission.inspection(event)),
    ]


HEADERS = ["Evento", "Tipo", "Visto (UTC)", "Avistamientos", "Confianza", "Norte, este (m)", "Latitud, longitud",
           "Visto de cerca"]
NOTES = ("Posiciones estimadas desde la imagen, suponiendo suelo plano; norte y este se miden desde el despegue. "
         "Un avistamiento es un periodo sin perder el objeto más de 5 s. "
         "Si el objeto se movía, su posición es solo orientativa, y puede figurar en varios eventos.")


def to_markdown(mission: Mission) -> str:
    lines = [f"# Parte de misión {mission.name}", "", "| Dato | Valor |", "|---|---|"]
    lines += [f"| {k} | {v.replace('|', '/')} |" for k, v in summary(mission)]
    lines += ["", "## Eventos", ""]
    if not mission.events:
        return "\n".join([*lines, "Sin eventos.", ""])
    lines += ["| " + " | ".join(HEADERS) + " |", "|---" * len(HEADERS) + "|"]
    lines += ["| " + " | ".join(event_cells(mission, i, e)) + " |" for i, e in enumerate(mission.events, 1)]
    lines += ["", NOTES, "", "## Capturas", ""]
    for i, event in enumerate(mission.events, 1):
        shot = event.snapshot
        lines += [f"### E{i} · {NAMES[event.label]}", ""]
        lines += [f"![E{i}]({shot.image})" if shot else "Sin captura guardada.", ""]
    return "\n".join(lines)


def to_html(mission: Mission, folder: Path) -> str:
    """Un solo archivo, con las imágenes dentro: se puede enviar o abrir sin nada más."""
    facts = "".join(f"<div><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>" for k, v in summary(mission))
    if mission.events:
        head = "".join(f"<th>{h}</th>" for h in HEADERS)
        rows = "".join("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in event_cells(mission, i, e)) + "</tr>"
                       for i, e in enumerate(mission.events, 1))
        table = f'<div class="scroll"><table><tr>{head}</tr>{rows}</table></div><p class="note">{NOTES}</p>'
        shots = "".join(shot_html(i, e, folder) for i, e in enumerate(mission.events, 1))
        captures = f'<h2>Capturas</h2><div class="shots">{shots}</div>'
    else:
        table, captures = "<p>Sin eventos.</p>", ""
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Parte {escape(mission.name)}</title><style>{STYLE}</style></head><body>
<h1>Parte de misión</h1><p class="note">{escape(mission.name)}</p>
<dl>{facts}</dl>
<h2>Mapa</h2>{map_svg(mission)}
<h2>Eventos</h2>{table}{captures}
</body></html>
"""


def shot_html(number: int, event: Event, folder: Path) -> str:
    title = f"E{number} · {NAMES[event.label]}"
    shot = event.snapshot
    if not shot or not (folder / shot.image).is_file():
        return f"<figure><figcaption>{title}: sin captura</figcaption></figure>"
    data = base64.b64encode((folder / shot.image).read_bytes()).decode()
    # Recorte centrado en el objeto: en la imagen entera, una persona mide unos 90 píxeles.
    x1, y1, x2, y2 = shot.box
    width = min(1280, max(400, (x2 - x1) * 1.6, (y2 - y1) * 1.6 * 4 / 3))
    height = min(720, width * 3 / 4)
    left = min(max(0, (x1 + x2 - width) / 2), 1280 - width)
    top = min(max(0, (y1 + y2 - height) / 2), 720 - height)
    return (f'<figure><svg viewBox="{left:.0f} {top:.0f} {width:.0f} {height:.0f}" role="img" aria-label="{title}">'
            f'<image width="1280" height="720" href="data:image/jpeg;base64,{data}"/></svg>'
            f"<figcaption>{title}, {clock(shot.time_utc)} UTC</figcaption></figure>")


def map_svg(mission: Mission) -> str:
    """Plano visto desde arriba, con el norte hacia arriba y la misma escala en ambos ejes."""
    route = mission.route
    shown = [*route.limits.fence, *mission.track, *(e.position for e in mission.events)]
    pixels = 7  # por metro
    top, left = max(n for n, _ in shown) + 4, min(e for _, e in shown) - 4
    height = (top - min(n for n, _ in shown) + 4) * pixels
    width = (max(e for _, e in shown) + 4 - left) * pixels

    def xy(point: Point) -> tuple[float, float]:
        return (point[1] - left) * pixels, (top - point[0]) * pixels

    def path(points: list[Point]) -> str:
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in map(xy, points))

    marks = ""
    for i, event in enumerate(mission.events, 1):
        x, y = xy(event.position)
        shape = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7"/>' if event.label == "persona"
                 else f'<rect x="{x - 7:.1f}" y="{y - 7:.1f}" width="14" height="14" rx="2"/>')
        tip = ", ".join(event_cells(mission, i, event)[:3])
        marks += (f'<g class="{event.label}"><title>{escape(tip)}</title>'
                  f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="16"/>{shape}'
                  f'<text x="{x + 12:.1f}" y="{y + 5:.1f}">E{i}</text></g>')
    followed = "".join(f'<polyline class="followed" points="{path([(n, e) for _, n, e in s["follow"]["track"]])}"/>'
                       for s in mission.inspections if "follow" in s)
    hx, hy = xy((0, 0))
    bar_y = height - 14
    return f"""<div class="map"><p class="legend">
<span><svg viewBox="0 0 14 14" class="persona"><circle cx="7" cy="7" r="7"/></svg>Persona</span>
<span><svg viewBox="0 0 14 14" class="vehiculo"><rect width="14" height="14" rx="2"/></svg>Vehículo</span>
<span><svg viewBox="0 0 24 14" class="wide"><path class="track" d="M0 7H24"/></svg>Recorrido</span>
<span><svg viewBox="0 0 24 14" class="wide"><path class="followed" d="M0 7H24"/></svg>Objeto seguido</span>
<span><svg viewBox="0 0 24 14" class="wide"><path class="fence" d="M0 7H24"/></svg>Geovalla</span></p>
<svg viewBox="0 0 {width:.0f} {height:.0f}" role="img" aria-label="Plano de la misión">
<polygon class="fence" points="{path(route.limits.fence)}"/>
<polyline class="track" points="{path(mission.track)}"/>
{followed}
<path class="home" d="M{hx - 6:.1f} {hy:.1f}h12M{hx:.1f} {hy - 6:.1f}v12"/><text x="{hx + 10:.1f}" y="{hy + 18:.1f}">Casa</text>
{marks}
<path class="home" d="M14 {bar_y:.0f}h{10 * pixels}"/><text x="{22 + 10 * pixels}" y="{bar_y + 5:.0f}">10 m</text>
<text x="14" y="24">Norte ↑</text></svg></div>"""


STYLE = """
:root{color-scheme:light dark;--page:#f9f9f9;--surface:#fff;--ink:#191919;--soft:#666;--line:#e7e7e7;
--track:#a0a0a0;--persona:#f47230;--vehiculo:#257de0}
@media(prefers-color-scheme:dark){:root{--page:#0b0b0b;--surface:#191919;--ink:#efefef;--soft:#9c9c9c;
--line:#303030;--track:#777;--persona:#e76624;--vehiculo:#338ced}}
body{margin:0 auto;max-width:960px;padding:32px 16px;background:var(--page);color:var(--ink);
font:16px/1.5 system-ui,"Segoe UI",sans-serif}
h1{margin:0}h2{margin:32px 0 12px;font-size:20px}.note,figcaption,dt,.legend{color:var(--soft);font-size:14px}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px;margin:24px 0}
dl div:first-child{grid-column:1/-1}dd{margin:0;font-weight:600}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:8px 12px 8px 0;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--soft);font-weight:500}
.map{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:12px}
.map>svg{display:block;width:100%;max-width:640px;margin:auto}
.map text{font-size:14px;fill:var(--ink);paint-order:stroke;stroke:var(--surface);stroke-width:4px}
.legend{display:flex;flex-wrap:wrap;gap:16px;margin:0 0 8px}.legend span{display:flex;align-items:center;gap:6px}
.legend svg{width:14px;height:14px}.legend svg.wide{width:24px}
.persona{fill:var(--persona)}.vehiculo{fill:var(--vehiculo)}.map g>:not(text):not(.hit){stroke:var(--surface);stroke-width:2px}
.hit{fill:transparent}.track{fill:none;stroke:var(--track);stroke-width:2px}
.followed{fill:none;stroke:var(--persona);stroke-width:3px}
.fence{fill:none;stroke:var(--soft);stroke-width:1.5px;stroke-dasharray:6 5}.home{fill:none;stroke:var(--ink);stroke-width:2px}
.shots{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:16px}
figure{margin:0}figure svg{display:block;width:100%;border-radius:8px}figcaption{margin-top:6px}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="carpeta con telemetry.csv y detections.jsonl")
    parser.add_argument("--route", type=Path, default=Path("missions/perimetro.toml"))
    parser.add_argument("--laps", type=int, default=1)
    parser.add_argument("--db", type=Path, default=Path("data/missions.db"))
    args = parser.parse_args()
    try:
        mission = load_mission(args.folder, load_route(args.route), args.laps)
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    save(mission, args.db)
    (args.folder / "report.md").write_text(to_markdown(mission), encoding="utf-8")
    (args.folder / "report.html").write_text(to_html(mission, args.folder), encoding="utf-8")
    for key, value in summary(mission):
        print(f"{key}: {value}")
    for i, event in enumerate(mission.events, 1):
        print("  " + " | ".join(event_cells(mission, i, event)[:6]))
    print(f"Detecciones sin posición fiable (cortadas, a baja altura o al despegar): {mission.unlocated}")
    print(f"Parte: {args.folder / 'report.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Visualização da simulação no browser (Solara).

Correr na raiz do repositório com:
    solara run viz/app.py

O que mostra:
    - escolha do cenário (lê todos os ficheiros de config/scenarios/, por isso
      um cenário novo aparece sozinho na lista);
    - comparação de dois cenários lado a lado, com a mesma semente: os pedidos
      são exatamente os mesmos, só muda a política;
    - mapa da cidade, KPIs por zona e gráficos ao longo do tempo.

Os textos do ecrã estão em inglês (como os slides); os comentários em português.

Organização do ficheiro:
    1. cenários e modelos     2. números para o ecrã
    3. desenho (SVG/HTML)     4. página Solara (botões e layout)
As partes 1 a 3 são funções normais, testadas em tests/test_viz.py.
O desenho é feito em SVG (texto) e não em matplotlib, porque é muito mais rápido.
"""

from __future__ import annotations

import asyncio
import sys
from html import escape
from pathlib import Path

import solara
import solara.lab
import solara.server.settings

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # para encontrar o pacote experiments/
    sys.path.insert(0, str(ROOT))

from experiments.run import load_scenario  # noqa: E402
from rideshare_sim.core.entities import PassengerType, RequestStatus, VehicleStatus  # noqa: E402
from rideshare_sim.core.metrics import zone_kpis  # noqa: E402
from rideshare_sim.model import RideshareModel  # noqa: E402

solara.server.settings.theme.show_banner = False  # sem o rodapé do Solara por cima dos gráficos

# ------------------------------------------------------------------ cores
# Validadas para daltonismo. A cor diz sempre a mesma coisa em todo o ecrã.
EVENT = "#eb6834"       # passageiros do evento (e carros que os servem)
CITY = "#2a78d6"        # passageiros da cidade (e carros que os servem)
FREE = "#1baf7a"        # carro livre
RELOC = "#4a3aa7"       # carro a reposicionar-se
EVENT_SOFT = "#fdeee6"  # zona do evento / período do pico
INK, INK_2, GRID, SURFACE = "#14140f", "#5b5a55", "#e6e5e0", "#ffffff"
OK, BAD = "#0a7a3d", "#c22f2f"

# Critério de otimização: desistências na cidade até +2 p.p. face a E0 (que tem 0%)
CITY_LIMIT_PCT = 2.0


# ======================================================================
# 1. Cenários e modelos
# ======================================================================

SCENARIO_DIR = ROOT / "config" / "scenarios"

# nome do ficheiro -> (nome curto, explicação). Um cenário que não esteja aqui
# (ex.: o E5) aparece na mesma, com o nome e a descrição do próprio ficheiro.
SCENARIO_TEXT = {
    "e0_normal_day": ("E0 · Normal day", "No event, immediate matching"),
    "e0b_batch_normal_day": ("E0b · Normal day, batch", "No event, batch matching every 1 min"),
    "e1_baseline": ("E1 · Baseline", "Event, immediate matching, no relocation"),
    "e2_batch": ("E2 · Batch 1 min", "Event, batch matching every 1 min"),
    "e2b_batch_30s": ("E2b · Batch 30 s", "Event, batch matching every 30 s"),
    "e3_relocation": ("E3 · Relocation, no limit", "Event, all free cars sent to the stadium"),
    **{f"e4_relocation_cap{x}": (f"E4 · Relocation, max {x}%",
                                 f"Event, up to {x}% of the fleet sent to the stadium")
       for x in (10, 20, 30, 40, 50)},
}


def scenario_names() -> list[str]:
    return sorted(p.stem for p in SCENARIO_DIR.glob("*.yaml"))


def scenario_text(name: str) -> tuple[str, str]:
    return SCENARIO_TEXT.get(name, (name.replace("_", " "), ""))


# Parâmetros que se podem mudar com os sliders: chave -> onde está no config
SLIDER_PATHS = {
    "cars": ("supply", "n_vehicles"),
    "peak": ("demand", "event", "peak_rate_per_min"),
    "city": ("demand", "city_rate_per_min"),
    "patience": ("demand", "patience_mean_min"),
}


def get_path(params: dict, path: tuple) -> float:
    for key in path:
        params = params[key]
    return params


def scenario_defaults(name: str) -> dict:
    """Valores dos sliders tal como estão no cenário."""
    _, params = load_scenario(SCENARIO_DIR / f"{name}.yaml")
    return {k: get_path(params, path) for k, path in SLIDER_PATHS.items()}


def build_model(name: str, seed: int, changes: dict | None = None) -> RideshareModel:
    """Cria o modelo de um cenário; `changes` = só os sliders que foram mexidos."""
    _, params = load_scenario(SCENARIO_DIR / f"{name}.yaml")
    for key, value in (changes or {}).items():
        *parents, last = SLIDER_PATHS[key]
        get_path(params, tuple(parents))[last] = value
    return RideshareModel(params=params, seed=seed)


def advance(models: list, steps: int = 1, until: float | None = None) -> None:
    """Avança todos os modelos: `steps` passos, ou até ao minuto `until`."""
    for m in models:
        if until is None:
            for _ in range(steps):
                if m.running:
                    m.step()
        else:
            while m.running and m.time_min < until:
                m.step()


# ======================================================================
# 2. Números para o ecrã
# ======================================================================

def car_group(v) -> str:
    """Grupo do carro no mapa: o que está a fazer e para quem."""
    if v.status == VehicleStatus.IDLE:
        return "free"
    if v.status == VehicleStatus.RELOCATING:
        return "relocating"
    who = "event" if v.passenger.ptype == PassengerType.EVENT else "city"
    return f"{'pickup' if v.status == VehicleStatus.TO_PICKUP else 'riding'}_{who}"


def snapshot(model) -> dict:
    """Os números que aparecem nos cartões, com as mesmas fórmulas dos KPIs finais."""
    km_empty = sum(v.km_empty for v in model.vehicles)
    km_total = km_empty + sum(v.km_loaded for v in model.vehicles)
    waiting = {z: sum(p.ptype == t and p.status == RequestStatus.WAITING for p in model.passengers)
               for z, t in (("event", PassengerType.EVENT), ("city", PassengerType.CITY))}
    groups = [car_group(v) for v in model.vehicles]
    return {
        **zone_kpis(model.passengers, "event"),
        **zone_kpis(model.passengers, "city"),
        "waiting_event": waiting["event"],
        "waiting_city": waiting["city"],
        "cars": {g: groups.count(g) for g in
                 ("free", "pickup_event", "riding_event", "pickup_city", "riding_city", "relocating")},
        "n_cars": len(groups),
        "pct_km_empty": 100 * km_empty / km_total if km_total else 0.0,
        "has_event": model.params["demand"]["event"]["enabled"],
    }


# ======================================================================
# 3. Desenho (devolve texto HTML/SVG)
# ======================================================================

def header_html(model) -> str:
    """Relógio e barra do tempo, com o período do pico assinalado."""
    t, t0, t1 = model.time_min, model.start_min, model.end_min
    dur = model.params["demand"]["event"]["duration_min"]
    pos = lambda x: 100 * (x - t0) / (t1 - t0)  # noqa: E731
    phase = ("Before the match ends" if t < 0 else
             "Demand peak at the stadium" if t < dur else "After the peak")
    ticks = "".join(f'<span style="left:{pos(x):.2f}%">{lab}</span>' for x, lab in
                    ((t0, f"{t0} min"), (0, "match ends"), (dur, f"+{dur}"), (t1, f"+{t1} min")))
    return f"""
    <div class="rs-head">
      <div class="rs-clock"><b>{t:+.0f} min</b><span>{phase}</span></div>
      <div class="rs-time">
        <div class="rs-track">
          <i style="left:{pos(0):.2f}%;width:{pos(dur) - pos(0):.2f}%"></i>
          <u style="width:{pos(t):.2f}%"></u>
        </div>
        <div class="rs-ticks">{ticks}</div>
      </div>
    </div>"""


def _minutes(x: float) -> str:
    return "–" if x != x else f"{x:.1f} min"  # x != x só é verdade para NaN


def cards_html(s: dict) -> str:
    """Três cartões: passageiros do evento, passageiros da cidade e frota."""
    def zone(title, color, z, note):
        return f"""
        <div class="rs-card" style="border-top-color:{color}">
          <h4>{title}</h4>
          <p class="rs-big">{s[f'pct_abandoned_{z}']:.1f}%<small> gave up</small></p>
          <p><b>{s[f'waiting_{z}']}</b> waiting for a match</p>
          <p>Mean wait {_minutes(s[f'wait_mean_{z}_min'])}</p>
          <p>{note}</p>
        </div>"""

    if s["has_event"]:
        event = zone("Event passengers", EVENT, "event", "&nbsp;")
    else:
        event = (f'<div class="rs-card" style="border-top-color:{EVENT}"><h4>Event passengers</h4>'
                 '<p class="rs-big">–</p><p>No event in this scenario</p></div>')
    good = s["pct_abandoned_city"] <= CITY_LIMIT_PCT
    note = (f'<b style="color:{OK if good else BAD}">{"✓ within" if good else "✗ above"} '
            f'the {CITY_LIMIT_PCT:.0f}% limit</b>')
    return f"""
    <div class="rs-cards">
      {event}
      {zone("City passengers", CITY, "city", note)}
      <div class="rs-card" style="border-top-color:{FREE}">
        <h4>Fleet</h4>
        <p class="rs-big">{s['cars']['free']}<small> of {s['n_cars']} free</small></p>
        <p><b>{s['pct_km_empty']:.0f}%</b> of km driven empty</p>
      </div>
    </div>"""


# grupo -> (cor, preenchido?, texto da legenda)
CAR_STYLE = {
    "free": (FREE, True, "Free car"),
    "pickup_event": (EVENT, False, "Going to event passenger"),
    "riding_event": (EVENT, True, "Carrying event passenger"),
    "pickup_city": (CITY, False, "Going to city passenger"),
    "riding_city": (CITY, True, "Carrying city passenger"),
    "relocating": (RELOC, True, "Relocating to stadium"),
}


def _dot(x, y, color, filled, r=3.6) -> str:
    if color == RELOC:  # losango, para não depender só da cor (roxo e azul são próximos)
        k = r + 1.6
        return (f'<path d="M{x} {y - k}L{x + k} {y}L{x} {y + k}L{x - k} {y}Z" fill="{color}" '
                f'stroke="{SURFACE}" stroke-width=".8"/>')
    fill, stroke = (color, SURFACE) if filled else (SURFACE, color)
    return (f'<circle cx="{x}" cy="{y}" r="{r if filled else r - .4}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{.8 if filled else 1.7}"/>')


def _car(x, y, group, vertical=False) -> str:
    """Carrinho visto de cima (mapa detalhado). Cheio = livre ou com passageiro; contorno = vai buscar."""
    color, filled, _ = CAR_STYLE[group]
    fill, line = (color, SURFACE) if filled else (SURFACE, color)
    # vidros; o carro a reposicionar-se tem uma seta, para não depender só da cor
    detail = ('<path d="M-1.6 -1.7L1.4 0L-1.6 1.7" fill="none" stroke="#fff" stroke-width="1.3"/>'
              if group == "relocating" else
              f'<rect x="-2.3" y="-1.7" width="4.6" height="3.4" rx=".9" fill="{line}" opacity=".85"/>')
    return (f'<g transform="translate({x},{y}){" rotate(90)" if vertical else ""}">'
            f'<rect x="-5.2" y="-3" width="10.4" height="6" rx="2" fill="{fill}" stroke="{line}" '
            f'stroke-width="{.8 if filled else 1.4}"/>{detail}</g>')


def _city_background(size_x: int, size_y: int) -> str:
    """Quarteirões entre as ruas (os carros andam nas ruas). É só decoração.

    Desenha um bocado de 5×5 quarteirões e repete-o (<pattern>), o que é muito
    mais rápido do que desenhar os 1600 um a um.
    """
    tones = ("#e9e8e2", "#e3e2dc", "#edece7")
    blocks = "".join(
        f'<rect x="{i * 10 + 1.6}" y="{j * 10 + 1.6}" width="6.8" height="6.8" rx="1" '
        f'fill="{"#dbe8d6" if (i, j) == (3, 1) else tones[(i * 2 + j * 3) % 3]}"/>'
        for i in range(5) for j in range(5))
    return (f'<defs><pattern id="blocks" x="5" y="5" width="50" height="50" patternUnits="userSpaceOnUse">'
            f'{blocks}</pattern></defs><rect width="{size_x}" height="{size_y}" fill="#fbfbf9"/>'
            f'<rect x="5" y="5" width="{size_x - 10}" height="{size_y - 10}" fill="url(#blocks)"/>'
            f'<rect width="{size_x}" height="{size_y}" fill="none" stroke="#cfcec8"/>')


def _stadium(x, y) -> str:
    """Estádio visto de cima: bancadas e relvado."""
    return (f'<g transform="translate({x},{y})">'
            f'<ellipse rx="20" ry="16.5" fill="#cbc9c2" stroke="{EVENT}" stroke-width="2"/>'
            f'<ellipse rx="15.5" ry="12" fill="#e9e8e2"/>'
            '<rect x="-10" y="-6.5" width="20" height="13" rx="1" fill="#a8cda2" stroke="#fff"/>'
            '<path d="M0 -6.5V6.5" stroke="#fff"/><circle r="2.4" fill="none" stroke="#fff"/></g>')


def map_svg(model, s: dict, detailed: bool = False) -> str:
    """Mapa da cidade: 1 célula = 10 unidades do desenho.

    `detailed` = quarteirões, estádio e carrinhos (quando se vê um só cenário).
    Na comparação os mapas são pequenos e as formas simples leem-se melhor.
    """
    w = model.world
    size_x, size_y = w.width * 10, w.height * 10
    px = lambda c: (c[0] * 10 + 5, size_y - c[1] * 10 - 5)  # noqa: E731  (célula -> desenho)
    out = [f'<svg class="rs-map" viewBox="0 0 {size_x} {size_y}" role="img" aria-label="City map">']
    if detailed:
        out.append(_city_background(size_x, size_y))
    else:
        out.append(f'<rect width="{size_x}" height="{size_y}" fill="#fafaf8" stroke="#cfcec8"/>')
        # ruas, a cada 5 células
        out += [f'<path d="M{k} 0V{size_y}M0 {k}H{size_x}" stroke="{GRID}" stroke-width=".8"/>'
                for k in range(50, size_x, 50)]

    # zona do evento (losango = distância Manhattan ≤ raio)
    sx, sy = px(w.stadium)
    r = (w.event_zone_radius + .5) * 10
    if s["has_event"]:
        out.append(f'<path d="M{sx} {sy - r}L{sx + r} {sy}L{sx} {sy + r}L{sx - r} {sy}Z" '
                   f'fill="{EVENT_SOFT}" stroke="{EVENT}" stroke-dasharray="3 2"/>')
    if detailed:
        out.append(_stadium(sx, sy))

    # linha de cada carro até ao passageiro que vai buscar: mostra de onde vêm os carros
    for v in model.vehicles:
        if v.status == VehicleStatus.TO_PICKUP:
            (x1, y1), (x2, y2) = px(v.pos), px(v.target)
            color = CAR_STYLE[car_group(v)][0]
            out.append(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{color}" stroke-width="1" opacity=".28"/>')

    # carros (os livres por cima, para se verem bem)
    for v in sorted(model.vehicles, key=lambda v: v.is_free):
        group = car_group(v)
        if detailed:
            # os carros andam primeiro na horizontal e só depois na vertical (ver GridWorld)
            vertical = v.target is not None and v.pos[0] == v.target[0]
            out.append(_car(*px(v.pos), group, vertical))
        else:
            out.append(_dot(*px(v.pos), *CAR_STYLE[group][:2]))

    # pedidos da cidade à espera (triângulo)
    for p in model.passengers:
        if p.ptype == PassengerType.CITY and p.status == RequestStatus.WAITING:
            x, y = px(p.origin)
            out.append(f'<path d="M{x} {y - 6}L{x + 5.5} {y + 4}H{x - 5.5}Z" fill="{CITY}" '
                       f'stroke="{INK}" stroke-width="1"/>')

    # estádio (na versão simples) e número de pessoas à espera
    if not detailed:
        out.append(f'<rect x="{sx - 7}" y="{sy - 7}" width="14" height="14" rx="2" fill="{EVENT}" '
                   f'stroke="{SURFACE}" stroke-width="1.5"/>')
    if s["has_event"]:
        out.append(f'<g transform="translate({sx},{sy - r - 15})">'
                   f'<rect x="-50" y="-11" width="100" height="20" rx="10" fill="{SURFACE}" stroke="{EVENT}"/>'
                   f'<text text-anchor="middle" y="3.5" font-size="11" font-weight="600" fill="{INK}">'
                   f'{s["waiting_event"]} waiting</text></g>')
    out.append("</svg>")
    return "".join(out)


def legend_html(s: dict | None = None) -> str:
    """Legenda do mapa. Com `s` (um só cenário), usa carrinhos e mostra quantos há de cada tipo."""
    count = (lambda group: f' <b>{s["cars"][group]}</b>') if s else (lambda group: "")
    waiting = f' <b>{s["waiting_city"]}</b>' if s else ""
    icon = ((lambda g: f'<svg width="17" height="11" viewBox="-6 -4 12 8">{_car(0, 0, g)}</svg>') if s else
            (lambda g: f'<svg width="12" height="12" viewBox="-6 -6 12 12">'
                       f'{_dot(0, 0, *CAR_STYLE[g][:2], 4.6)}</svg>'))
    items = [f'<span>{icon(g)}'
             f'{label}{count(g)}</span>' for g, (_, _, label) in CAR_STYLE.items()]
    items.append(f'<span><svg width="12" height="12" viewBox="-6 -6 12 12"><path d="M0 -5L5 4H-5Z" '
                 f'fill="{CITY}" stroke="{INK}"/></svg>City passenger waiting{waiting}</span>')
    if not s:  # no mapa detalhado o estádio reconhece-se sozinho
        items.append(f'<span><svg width="12" height="12"><rect x="1" y="1" width="10" height="10" rx="2" '
                     f'fill="{EVENT}"/></svg>Stadium</span>')
    return f'<div class="rs-legend">{"".join(items)}</div>'


def y_top(models: list, columns: tuple) -> float:
    """Máximo do eixo y, comum a todos os modelos (senão a comparação enganava)."""
    top = max(max(m.datacollector.model_vars[c]) for m in models for c in columns)
    for limit in (10, 20, 40, 60, 80, 100, 150, 200, 300, 500, 1000):
        if top <= limit:
            return limit
    return 1.1 * top


def chart_svg(model, title: str, columns: tuple, top: float, unit: str = "", width: int = 520) -> str:
    """Gráfico de linhas evento vs. cidade ao longo do tempo."""
    height, left, right, up, down = 158, 34, 62, 26, 22
    t0, t1 = model.start_min, model.end_min
    data = model.datacollector.model_vars
    minutes = data["Minute"]
    fx = lambda t: left + (width - left - right) * (t - t0) / (t1 - t0)  # noqa: E731
    fy = lambda y: height - down - (height - up - down) * y / top  # noqa: E731
    has_event = model.params["demand"]["event"]["enabled"]

    out = [f'<svg class="rs-chart" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">',
           f'<text x="0" y="13" font-size="13" font-weight="600" fill="{INK}">{escape(title)}</text>']
    if has_event:  # fundo = período do pico
        dur = model.params["demand"]["event"]["duration_min"]
        out.append(f'<rect x="{fx(0)}" y="{up}" width="{fx(dur) - fx(0)}" height="{height - up - down}" '
                   f'fill="{EVENT_SOFT}"/>')
    for y in (0, top / 2, top):
        out.append(f'<path d="M{left} {fy(y)}H{width - right}" stroke="{GRID}"/>'
                   f'<text x="{left - 5}" y="{fy(y) + 4}" text-anchor="end" font-size="11" fill="{INK_2}">'
                   f'{y:.0f}{unit}</text>')
    for t in range(int(t0), int(t1) + 1, 30 if width > 400 else 60):
        out.append(f'<text x="{fx(t)}" y="{height - 6}" text-anchor="middle" font-size="11" fill="{INK_2}">'
                   f'{f"{t:+d}" if t else "0"}</text>')

    # linhas e, no fim de cada uma, o nome e o valor atual
    zones = [("City", CITY, columns[1])]
    if has_event:
        zones.insert(0, ("Event", EVENT, columns[0]))
    labels = []
    for name, color, col in zones:
        points = " ".join(f"{fx(t):.1f},{fy(y):.1f}" for t, y in zip(minutes, data[col]))
        out.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2" '
                   'stroke-linejoin="round"/>')
        x, y = fx(minutes[-1]), fy(data[col][-1])
        out.append(f'<circle cx="{x}" cy="{y}" r="4" fill="{color}" stroke="{SURFACE}" stroke-width="2"/>')
        labels.append([y, name, data[col][-1]])
    labels.sort()
    if len(labels) == 2 and labels[1][0] - labels[0][0] < 14:  # não deixar as etiquetas sobrepostas
        middle = min((labels[0][0] + labels[1][0]) / 2, height - down - 7)
        labels[0][0], labels[1][0] = middle - 7, middle + 7
    for y, name, value in labels:
        out.append(f'<text x="{fx(minutes[-1]) + 8}" y="{y + 4}" font-size="12" fill="{INK}" '
                   f'paint-order="stroke" stroke="{SURFACE}" stroke-width="3">{name} '
                   f'<tspan font-weight="600">{value:.0f}{unit}</tspan></text>')

    # faixas invisíveis: ao passar o rato mostram os valores desse minuto
    step = (fx(t1) - fx(t0)) / ((t1 - t0) / 2)
    for i in range(0, len(minutes), 4):
        text = f"{minutes[i]:+.0f} min · " + " · ".join(f"{n} {data[c][i]:.0f}{unit}" for n, _, c in zones)
        out.append(f'<rect x="{fx(minutes[i]) - step / 2}" y="{up}" width="{step}" '
                   f'height="{height - up - down}" fill="transparent"><title>{escape(text)}</title></rect>')
    out.append("</svg>")
    return "".join(out)


CHARTS = [
    ("People waiting for a match", ("Waiting (event)", "Waiting (city)"), "", None),
    ("Gave up so far (% of requests)", ("Abandoned % (event)", "Abandoned % (city)"), "%", 100),
]


def panel_html(model, name: str, models: list, compare: bool) -> str:
    """Tudo o que se vê de um cenário. `models` serve só para a escala comum."""
    s = snapshot(model)
    short, explanation = scenario_text(name)
    charts = "".join(chart_svg(model, title, cols, top or y_top(models, cols), unit,
                               width=310 if compare else 520)
                     for title, cols, unit, top in CHARTS)
    title = f'<div class="rs-title"><h3>{escape(short)}</h3><span>{escape(explanation)}</span></div>'
    if compare:  # a legenda é comum aos dois mapas e fica por cima (ver Page)
        return f'<section class="rs-panel">{title}{cards_html(s)}{map_svg(model, s)}<div class="rs-charts">{charts}</div></section>'
    city = f'<div>{map_svg(model, s, detailed=True)}{legend_html(s)}</div>'
    return (f'<section class="rs-panel rs-single">{title}<div class="rs-split">{city}'
            f'<div class="rs-charts">{cards_html(s)}{charts}</div></div></section>')


CSS = """
.rs-app{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;color:#14140f}
.rs-app p,.rs-app h3,.rs-app h4{margin:0}
.rs-head{display:flex;gap:28px;align-items:center;margin-bottom:6px}
.rs-clock{min-width:200px}.rs-clock b{display:block;font-size:30px;line-height:1.1;font-variant-numeric:tabular-nums}
.rs-clock span{font-size:14px;color:#5b5a55}
.rs-time{flex:1;margin-right:28px}
.rs-track{position:relative;height:10px;border-radius:5px;background:#e6e5e0;overflow:hidden}
.rs-track i,.rs-track u{position:absolute;top:0;bottom:0}
.rs-track i{background:#f6bfa5}.rs-track u{left:0;background:#14140f;opacity:.55}
.rs-ticks{position:relative;height:18px;font-size:12px;color:#5b5a55}
.rs-ticks span{position:absolute;transform:translateX(-50%);white-space:nowrap;top:3px}
.rs-ticks span:first-child{transform:none}.rs-ticks span:last-child{transform:translateX(-100%)}
.rs-panels{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:16px}
.rs-panel{background:#fff;border:1px solid #e6e5e0;border-radius:12px;padding:10px 14px}
.rs-title{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;margin-bottom:6px}
.rs-title h3{font-size:18px;font-weight:650}.rs-title span{font-size:13px;color:#5b5a55}
.rs-cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-bottom:8px}
.rs-card{border:1px solid #e6e5e0;border-top:4px solid;border-radius:8px;padding:7px 10px;font-size:12.5px;line-height:1.45;color:#5b5a55}
.rs-card h4{font-size:13px;font-weight:600;color:#14140f}
.rs-card b{color:#14140f}
.rs-card .rs-big{font-size:25px;font-weight:650;line-height:1.25;color:#14140f;font-variant-numeric:tabular-nums}
.rs-card small{font-size:12.5px;font-weight:400;color:#5b5a55}
.rs-map{display:block;width:100%;max-width:max(300px,calc(100vh - 455px));margin:0 auto}
.rs-single .rs-map{max-width:max(380px,calc(100vh - 255px))}
.rs-split{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:22px}
.rs-legend{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:2px 12px;margin:8px 0;font-size:12.5px;color:#5b5a55}
.rs-legend b{color:#14140f}.rs-legend svg{vertical-align:-1.5px;margin-right:6px}
.rs-chart{display:block;width:100%;margin-top:8px}
.rs-panel:not(.rs-single) .rs-charts{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.rs-common .rs-legend{display:flex;flex-wrap:wrap;gap:2px 16px;margin:0 0 8px}
.rs-foot{font-size:12.5px;color:#5b5a55;margin-top:8px}
.rs-side{font-size:13px}
.rs-side .v-card__title{font-size:15px!important;padding:8px 14px 0!important}
.rs-side .v-card__text{padding:6px 14px 10px!important}
.rs-side .v-btn{text-transform:none!important;letter-spacing:0!important;box-shadow:none!important}
.rs-side .v-messages,.rs-side .v-text-field__details{display:none!important}
.rs-side .v-input__slider{margin:0!important}.rs-side .v-input__slot{margin-bottom:4px!important}
.rs-side .v-input{margin:0!important;padding-top:0!important}
.rs-side .v-slider .v-input__control,.rs-side .v-slider .v-slider__container{min-height:0!important;height:20px!important}
.rs-side .v-slider{margin-bottom:9px!important}
.rs-side .v-input__slot{min-height:0!important}
.rs-side .v-select .v-input__slot{min-height:46px!important;margin-bottom:6px!important}
"""


# ======================================================================
# 4. Página Solara
# ======================================================================

NO_COMPARE = "none"
SPEEDS = {"Slow": (1, .22), "Normal": (1, .09), "Fast": (3, .09)}  # (passos por imagem, pausa em s)

scenario_a = solara.reactive("e1_baseline")
scenario_b = solara.reactive("e2b_batch_30s")
seed = solara.reactive(0)
speed = solara.reactive("Normal")
playing = solara.reactive(False)
restarts = solara.reactive(0)     # aumenta para recomeçar do início
frame = solara.reactive(0)        # aumenta para redesenhar o ecrã
sliders = solara.reactive(scenario_defaults("e1_baseline"))


def pick_scenario(name: str) -> None:
    """Ao mudar o cenário principal, os sliders voltam aos valores desse cenário."""
    playing.set(False)
    scenario_a.set(name)
    sliders.set(scenario_defaults(name))


def restart(*_) -> None:
    playing.set(False)
    restarts.set(restarts.value + 1)


@solara.component
def ParameterSlider(key: str, label: str, low: int, high: int, step: int = 1):
    def change(value):
        playing.set(False)
        sliders.set({**sliders.value, key: value})
    value = int(sliders.value[key])
    solara.HTML(tag="div", unsafe_innerHTML=f"{label}: <b>{value}</b>")
    solara.SliderInt("", value=value, on_value=change, min=low, max=high, step=step, thumb_label=False)


@solara.component
def Controls(models: list, changed: bool):
    def jump(minute: float):
        playing.set(False)
        advance(models, until=minute)
        frame.set(frame.value + 1)

    def one_step():
        advance(models)
        frame.set(frame.value + 1)

    # as listas mostram o nome curto; `by_label` faz a ligação ao nome do ficheiro
    by_label = {scenario_text(n)[0]: n for n in scenario_names()}

    def pick_b(label):
        playing.set(False)
        scenario_b.set(by_label.get(label, NO_COMPARE))

    finished = not any(m.running for m in models)
    now = models[0].time_min
    label_b = "No comparison" if scenario_b.value == NO_COMPARE else scenario_text(scenario_b.value)[0]

    with solara.Card("Scenario", margin=0):
        solara.Select("Scenario", values=list(by_label), value=scenario_text(scenario_a.value)[0],
                      on_value=lambda label: pick_scenario(by_label[label]))
        solara.Select("Compare with", values=["No comparison", *by_label], value=label_b, on_value=pick_b)
    with solara.Card("Run", margin=0):
        solara.Button("Pause" if playing.value else "Play", color=INK, dark=True, block=True, disabled=finished,
                      icon_name="mdi-pause" if playing.value else "mdi-play",
                      on_click=lambda: playing.set(not playing.value))
        with solara.Row(gap="6px", style={"margin": "6px 0"}):
            solara.Button("Step", on_click=one_step, disabled=playing.value or finished, small=True)
            solara.Button("Restart", on_click=restart, small=True)
        with solara.Row(gap="6px", style={"margin-bottom": "6px"}):
            # -15 min é quando o reposicionamento começa: evita ver uma hora de cidade calma
            solara.Button("Skip to -15", on_click=lambda: jump(-15), disabled=now >= -15, small=True)
            solara.Button("Go to end", on_click=lambda: jump(10**6), disabled=finished, small=True)
        solara.ToggleButtonsSingle(value=speed, values=list(SPEEDS), dense=True)
    with solara.Card("Parameters", margin=0), solara.Column(gap="0px"):
        ParameterSlider("cars", "Cars", 50, 400, 10)
        ParameterSlider("peak", "Event peak (requests/min)", 0, 50)
        ParameterSlider("city", "City demand (requests/min)", 0, 20)
        ParameterSlider("patience", "Mean patience (min)", 1, 30)
        solara.HTML(tag="div", unsafe_innerHTML=f"Random seed: <b>{seed.value}</b>")
        solara.SliderInt("", value=seed, on_value=restart, min=0, max=29, thumb_label=False)
        solara.Button("Back to scenario values", small=True, disabled=not changed,
                      on_click=lambda: pick_scenario(scenario_a.value))


@solara.component
def Page():
    solara.Title("Ride-sharing fleet management")
    solara.Style(CSS)

    # só contam como alterações os sliders diferentes do cenário principal
    defaults = solara.use_memo(lambda: scenario_defaults(scenario_a.value), [scenario_a.value])
    changes = {k: v for k, v in sliders.value.items() if v != defaults[k]}
    names = [scenario_a.value]
    if scenario_b.value != NO_COMPARE:
        names.append(scenario_b.value)

    # os modelos são criados de novo sempre que muda um cenário, a semente ou um slider
    models = solara.use_memo(
        lambda: [build_model(n, seed.value, changes) for n in names],
        [tuple(names), seed.value, tuple(sorted(changes.items())), restarts.value])

    # ciclo do botão Play: avança, redesenha e espera um pouco
    async def play():
        steps, pause = SPEEDS[speed.value]
        while playing.value and any(m.running for m in models):
            advance(models, steps)
            frame.set(frame.value + 1)
            await asyncio.sleep(pause)
        if not any(m.running for m in models):
            playing.set(False)

    solara.lab.use_task(play, dependencies=[playing.value, speed.value, id(models)])
    frame.get()  # liga esta página ao contador: redesenha a cada avanço

    note = "One replication (seed %d) for illustration; the reported results use 30 replications." % seed.value
    if len(names) == 2 and scenario_defaults(names[1]) == defaults:
        note += " Both scenarios receive the same random city requests and start with the same fleet."
    if changes:
        note += " Parameters differ from the scenario file."
    legend = f'<div class="rs-common">{legend_html()}</div>' if len(models) > 1 else ""
    panels = "".join(panel_html(m, n, models, len(models) > 1) for m, n in zip(models, names))

    with solara.Row(gap="20px", style={"padding": "10px 16px", "align-items": "flex-start"}, classes=["rs-app"]):
        with solara.Column(gap="10px", style={"width": "270px", "flex": "0 0 270px"}, classes=["rs-side"]):
            Controls(models, bool(changes))
        with solara.Column(style={"flex": "1 1 0", "min-width": "0"}):
            solara.HTML(tag="div", unsafe_innerHTML=(
                f'{header_html(models[0])}{legend}<div class="rs-panels">{panels}</div><p class="rs-foot">{note}</p>'))
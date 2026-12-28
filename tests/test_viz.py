"""Testes da visualização (viz/app.py): cenários, números e desenho.

Usam os cenários que existirem em config/scenarios/, por isso funcionam com ou
sem os da Fase 3 (E3 e E4); quando eles chegarem, passam a ser testados também.
"""

import xml.etree.ElementTree as ET

import pytest

from rideshare_sim.core.metrics import compute_kpis
from rideshare_sim.model import run_replication
from experiments.run import load_scenario
from viz import app


def test_all_scenarios_are_listed():
    names = app.scenario_names()
    assert {"e0_normal_day", "e1_baseline", "e2_batch", "e2b_batch_30s"} <= set(names)
    labels = [app.scenario_text(n)[0] for n in names]
    assert len(set(labels)) == len(labels)  # os menus usam o nome curto: não pode haver repetidos


def test_new_scenario_still_gets_a_label():
    assert app.scenario_text("e5_big_event")[0] == "e5 big event"


@pytest.mark.parametrize("name", app.scenario_names())
def test_panel_draws_every_scenario(name):
    model = app.build_model(name, seed=0)
    for minute in (-60, -10, 20, 10**6):  # início, reposicionamento, pico e fim
        app.advance([model], until=minute)
        s = app.snapshot(model)
        assert sum(s["cars"].values()) == s["n_cars"] == 150
        for detailed in (True, False):
            ET.fromstring(app.map_svg(model, s, detailed))  # SVG bem formado
        for title, cols, unit, top in app.CHARTS:
            ET.fromstring(app.chart_svg(model, title, cols, top or app.y_top([model], cols), unit))
        for compare in (True, False):
            assert "nan" not in app.panel_html(model, name, [model], compare)
    assert not model.running


@pytest.mark.parametrize("name", [n for n in app.scenario_names() if not n.startswith("e0")])
def test_screen_numbers_match_the_experiments(name):
    """O ecrã tem de mostrar exatamente os KPIs do experiments/run.py."""
    _, params = load_scenario(app.SCENARIO_DIR / f"{name}.yaml")
    kpis = compute_kpis(run_replication(params, seed=3))
    model = app.build_model(name, seed=3)
    app.advance([model], until=10**6)
    s = app.snapshot(model)
    for key in ("pct_abandoned_event", "pct_abandoned_city", "wait_mean_event_min",
                "wait_mean_city_min", "pct_km_empty"):
        assert s[key] == pytest.approx(kpis[key])


def test_compared_scenarios_get_the_same_requests():
    models = [app.build_model(n, seed=1) for n in ("e1_baseline", "e2b_batch_30s")]
    app.advance(models, until=30)
    a, b = ([(p.t_request, p.origin, p.destination) for p in m.passengers] for m in models)
    assert a == b and models[0].time_min == models[1].time_min == 30


def test_sliders_change_only_what_was_moved():
    model = app.build_model("e2b_batch_30s", seed=0, changes={"cars": 200, "peak": 30})
    assert len(model.vehicles) == 200
    assert model.params["demand"]["event"]["peak_rate_per_min"] == 30
    assert model.params["policy"]["matching"] == "batch"
    assert app.scenario_defaults("e2b_batch_30s")["cars"] == 150  # o ficheiro não muda
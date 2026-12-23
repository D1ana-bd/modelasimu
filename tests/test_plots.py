"""Testes do analysis/plots.py (gráficos e tabela de KPIs).

Correr com:  pytest -v tests/test_plots.py
"""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd
import pytest

from analysis.plots import kpi_table, kpi_values, make_all, timeseries_ci
from analysis.stats import mean_ci
from experiments.run import run_experiment
from rideshare_sim.model import load_params


@pytest.fixture(scope="module")
def results_dir(tmp_path_factory):
    """Corre E0 e E1 com 3 replicações numa pasta temporária (uma vez para todos os testes)."""
    out = tmp_path_factory.mktemp("results")
    p1 = load_params()
    p0 = copy.deepcopy(p1)
    p0["demand"]["event"]["enabled"] = False
    run_experiment("e0", p0, reps=3, out_dir=out, verbose=False)
    run_experiment("e1", p1, reps=3, out_dir=out, verbose=False)
    return out


def test_make_all_creates_files(results_dir, tmp_path):
    paths = make_all(["e0", "e1"], ["E0", "E1"], results_dir=results_dir, out_dir=tmp_path)
    names = {p.name for p in paths}
    assert names == {"waiting_e0_vs_e1.png", "kpis_e0_vs_e1.png",
                     "kpis_e0_vs_e1.csv", "kpis_e0_vs_e1.md"}
    for p in paths:
        assert p.exists() and p.stat().st_size > 0


def test_event_kpis_not_applicable_without_event(results_dir):
    """Num dia sem evento, os KPIs do evento aparecem como "–" (e não 0%)."""
    runs = {"E0": pd.read_csv(results_dir / "e0.csv"), "E1": pd.read_csv(results_dir / "e1.csv")}
    assert kpi_values(runs["E0"], "pct_abandoned_event").isna().all()
    assert kpi_values(runs["E0"], "pct_abandoned_city").notna().all()

    table = kpi_table(runs)
    assert table.loc["Desistências – evento (%)", "E0"] == "–"
    assert table.loc["Desistências – evento (%)", "E1"] != "–"


def test_timeseries_ci_matches_mean_ci(results_dir):
    """A banda do gráfico, num minuto qualquer, é o IC das replicações nesse minuto."""
    ts = pd.read_csv(results_dir / "e1_timeseries.csv")
    minute = 25.0
    band = timeseries_ci(ts, "Waiting (event)").loc[minute]
    r = mean_ci(ts.loc[ts["Minute"] == minute, "Waiting (event)"])
    assert band["mean"] == pytest.approx(r["mean"])
    assert band["ci_low"] == pytest.approx(r["ci_low"])
    assert band["ci_high"] == pytest.approx(r["ci_high"])


def test_timeseries_covers_whole_simulation(results_dir):
    """A série vai de −60 a +120 min, de 30 em 30 s."""
    c = timeseries_ci(pd.read_csv(results_dir / "e1_timeseries.csv"), "Waiting (city)")
    assert c.index.min() == -60 and c.index.max() == 120
    assert np.allclose(np.diff(c.index), 0.5)


def test_too_many_experiments_rejected(results_dir, tmp_path):
    with pytest.raises(ValueError):
        make_all(["e0"] * 5, results_dir=results_dir, out_dir=tmp_path)
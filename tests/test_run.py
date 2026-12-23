"""Testes do experiments/run.py (cenários e replicações).

Correr com:  pytest -v tests/test_run.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
import yaml

from experiments.run import deep_merge, load_scenario, main, run_experiment
from rideshare_sim.model import load_params

SCENARIOS = Path(__file__).resolve().parents[1] / "config" / "scenarios"


@pytest.fixture
def params() -> dict:
    return load_params()


# -------------------------------------------------------------- cenários

def test_deep_merge_changes_only_what_is_given(params):
    """Muda só a chave indicada; o resto do base fica igual e o base não é alterado."""
    merged = deep_merge(params, {"demand": {"event": {"enabled": False}}})
    assert merged["demand"]["event"]["enabled"] is False
    assert merged["demand"]["event"]["peak_rate_per_min"] == params["demand"]["event"]["peak_rate_per_min"]
    assert merged["supply"] == params["supply"]
    assert params["demand"]["event"]["enabled"] is True   # o original fica intacto


def test_deep_merge_rejects_typos(params):
    """Um erro de escrita no cenário dá erro (em vez de ser ignorado em silêncio)."""
    with pytest.raises(KeyError, match="demand.event.enabeld"):
        deep_merge(params, {"demand": {"event": {"enabeld": False}}})


def test_scenario_without_overrides_is_rejected(tmp_path):
    """Um cenário que copia o base.yaml (sem `overrides:`) dá erro em vez de ser ignorado."""
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: bad\npolicy:\n  relocation:\n    enabled: true\n")
    with pytest.raises(ValueError, match="policy"):
        load_scenario(bad)


def test_all_scenario_files_are_valid():
    """Todos os ficheiros em config/scenarios/ carregam sem erro."""
    files = sorted(SCENARIOS.glob("*.yaml"))
    assert files
    for f in files:
        load_scenario(f)


def test_e0_scenario_has_no_event():
    name, p = load_scenario(SCENARIOS / "e0_normal_day.yaml")
    assert name == "e0_normal_day"
    assert p["demand"]["event"]["enabled"] is False
    assert p["policy"]["matching"] == "immediate"
    assert p["policy"]["relocation"]["enabled"] is False


def test_e1_scenario_is_the_baseline(params):
    """E1 = base.yaml (evento normal, matching imediato, sem reposicionamento)."""
    name, p = load_scenario(SCENARIOS / "e1_baseline.yaml")
    assert name == "e1_baseline"
    assert p == params


def test_e0_and_e1_differ_only_in_the_event(params):
    """Para a comparação ser justa, E0 e E1 só podem diferir no evento."""
    _, p0 = load_scenario(SCENARIOS / "e0_normal_day.yaml")
    _, p1 = load_scenario(SCENARIOS / "e1_baseline.yaml")
    p0["demand"]["event"]["enabled"] = True
    assert p0 == p1


# ------------------------------------------------------------ replicações

def test_run_experiment_writes_files(params, tmp_path):
    """Cria os 3 ficheiros, com 1 linha por replicação e sementes 0 … N−1."""
    df = run_experiment("test", params, reps=3, out_dir=tmp_path, verbose=False)

    assert (tmp_path / "test.csv").exists()
    assert (tmp_path / "test_timeseries.csv").exists()
    assert (tmp_path / "test_params.yaml").exists()

    assert len(df) == 3
    assert list(df["seed"]) == [0, 1, 2]
    for col in ("pct_abandoned_event", "pct_abandoned_city", "wait_mean_event_min"):
        assert col in df.columns

    ts = pd.read_csv(tmp_path / "test_timeseries.csv")
    assert set(ts["seed"]) == {0, 1, 2}
    assert {"Minute", "Waiting (event)", "Waiting (city)"} <= set(ts.columns)

    saved = yaml.safe_load(open(tmp_path / "test_params.yaml"))
    assert saved["params"] == params


def test_run_experiment_is_reproducible(params, tmp_path):
    """Números aleatórios comuns: correr duas vezes dá exatamente o mesmo CSV."""
    a = run_experiment("a", params, reps=2, out_dir=tmp_path, verbose=False)
    b = run_experiment("b", params, reps=2, out_dir=tmp_path, verbose=False)
    pd.testing.assert_frame_equal(a.drop(columns="scenario"), b.drop(columns="scenario"))


def test_cli(tmp_path):
    """A linha de comandos corre um cenário e grava o CSV com o nome do cenário."""
    main([str(SCENARIOS / "e0_normal_day.yaml"), "--reps", "2", "--out", str(tmp_path)])
    df = pd.read_csv(tmp_path / "e0_normal_day.csv")
    assert len(df) == 2
    assert (df["n_requests_event"] == 0).all()
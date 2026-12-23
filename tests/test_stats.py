"""Testes do analysis/stats.py (médias, IC 95% e comparação emparelhada).

Correr com:  pytest -v tests/test_stats.py
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from scipy import stats as st

from analysis.stats import compare, main, mean_ci, paired_diff, reps_needed, summarize


def results(values: dict, seeds=None) -> pd.DataFrame:
    """DataFrame com o formato do CSV do run.py (scenario, seed, KPIs)."""
    n = len(next(iter(values.values())))
    df = pd.DataFrame(values)
    df.insert(0, "seed", list(seeds) if seeds is not None else list(range(n)))
    df.insert(0, "scenario", "test")
    return df


# ------------------------------------------------------------ uma amostra

def test_mean_ci_by_hand():
    """[1,2,3,4,5]: média 3, s = 1,581; meia-largura = t(0,975; 4) · s/√5 = 1,963."""
    r = mean_ci([1, 2, 3, 4, 5])
    assert r["n"] == 5
    assert r["mean"] == pytest.approx(3.0)
    assert r["std"] == pytest.approx(1.5811388)
    assert r["half_width"] == pytest.approx(2.7764451 * 1.5811388 / math.sqrt(5))


def test_mean_ci_matches_scipy():
    """O IC é igual ao do scipy (t de Student)."""
    x = np.random.default_rng(0).normal(10, 2, 30)
    r = mean_ci(x)
    low, high = st.t.interval(0.95, len(x) - 1, loc=x.mean(), scale=st.sem(x))
    assert r["ci_low"] == pytest.approx(low)
    assert r["ci_high"] == pytest.approx(high)


def test_mean_ci_ignores_nan_and_handles_small_samples():
    """NaN (ex.: espera do evento em E0) é ignorado; com <2 valores não há IC."""
    assert mean_ci([1.0, np.nan, 3.0])["mean"] == pytest.approx(2.0)
    assert mean_ci([1.0, np.nan, 3.0])["n"] == 2
    assert math.isnan(mean_ci([5.0])["ci_low"])
    assert mean_ci([np.nan, np.nan])["n"] == 0


def test_constant_values_have_zero_width():
    """KPI sempre igual (ex.: 0% de desistências em E0): IC de largura 0."""
    r = mean_ci([0.0] * 10)
    assert r["mean"] == 0.0
    assert r["half_width"] == 0.0


def test_summarize_one_row_per_kpi():
    df = results({"pct_abandoned_city": [1.0, 2.0, 3.0], "wait_mean_city_min": [4.0, 5.0, 6.0]})
    table = summarize(df)
    assert list(table.index) == ["pct_abandoned_city", "wait_mean_city_min"]  # sem seed/scenario
    assert table.loc["wait_mean_city_min", "mean"] == pytest.approx(5.0)


def test_reps_needed():
    """Se a meia-largura é o dobro da pretendida, são precisas 4× mais replicações."""
    x = [1, 2, 3, 4, 5]                          # média 3, meia-largura 1,963
    target = 1.963 / 2 / 3                       # metade da meia-largura, relativa à média
    assert reps_needed(x, rel_precision=target) == pytest.approx(20, abs=1)
    assert math.isnan(reps_needed([0.0, 0.0, 0.0]))   # média 0: precisão relativa não definida


# ------------------------------------------------- comparação emparelhada

def test_paired_diff_by_hand():
    """B − A = [1, 2, 3] → diferença média 2, significativa (IC não contém 0)."""
    a = results({"k": [1.0, 2.0, 3.0]})
    b = results({"k": [2.0, 4.0, 6.0]})
    r = paired_diff(a, b, "k")
    assert r["n_pairs"] == 3
    assert r["diff"] == pytest.approx(2.0)
    assert r["mean_a"] == pytest.approx(2.0) and r["mean_b"] == pytest.approx(4.0)
    assert r["p_value"] == pytest.approx(st.ttest_rel(b["k"], a["k"]).pvalue)


def test_paired_diff_pairs_by_seed_not_by_row():
    """O emparelhamento é pela semente, mesmo que as linhas venham por outra ordem."""
    a = results({"k": [10.0, 20.0, 30.0]}, seeds=[0, 1, 2])
    b = results({"k": [31.0, 11.0, 21.0]}, seeds=[2, 0, 1])
    r = paired_diff(a, b, "k")
    assert r["diff"] == pytest.approx(1.0)
    assert r["p_value"] == 0.0                   # diferença sempre igual a 1
    assert r["significant"]


def test_paired_diff_not_significant_when_ci_contains_zero():
    a = results({"k": [1.0, 2.0, 3.0, 4.0]})
    b = results({"k": [2.0, 1.0, 4.0, 3.0]})     # diferenças +1, −1, +1, −1
    r = paired_diff(a, b, "k")
    assert r["diff"] == pytest.approx(0.0)
    assert not r["significant"]


def test_paired_diff_drops_nan_pairs():
    """Sementes com NaN num dos lados ficam de fora."""
    a = results({"k": [1.0, np.nan, 3.0]})
    b = results({"k": [2.0, 5.0, 4.0]})
    assert paired_diff(a, b, "k")["n_pairs"] == 2


def test_compare_table():
    a = results({"x": [1.0, 2.0, 3.0], "y": [0.0, 0.0, 0.0]})
    b = results({"x": [2.0, 3.0, 4.0], "y": [0.0, 0.0, 0.0]})
    t = compare(a, b)
    assert t.loc["x", "diff"] == pytest.approx(1.0) and t.loc["x", "significant"]
    assert t.loc["y", "diff"] == 0.0 and not t.loc["y", "significant"]


def test_cli(tmp_path, capsys):
    a = results({"pct_abandoned_city": [0.0, 0.0, 0.0]})
    b = results({"pct_abandoned_city": [14.0, 15.0, 16.0]})
    a.to_csv(tmp_path / "a.csv", index=False)
    b.to_csv(tmp_path / "b.csv", index=False)
    main([str(tmp_path / "b.csv"), "--compare", str(tmp_path / "a.csv")])
    out = capsys.readouterr().out
    assert "IC 95%" in out and "pct_abandoned_city" in out
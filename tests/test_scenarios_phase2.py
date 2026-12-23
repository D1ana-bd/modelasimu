"""Testes dos cenários da Fase 2 (matching em lote).

Cada cenário só pode diferir da sua referência naquilo que quer testar;
senão a comparação não é justa.

Correr com:  pytest -v tests/test_scenarios_phase2.py
"""

from __future__ import annotations

from pathlib import Path

from experiments.run import load_scenario

SCENARIOS = Path(__file__).resolve().parents[1] / "config" / "scenarios"


def load(name: str) -> dict:
    return load_scenario(SCENARIOS / f"{name}.yaml")[1]


def without_matching(p: dict) -> dict:
    """Parâmetros sem as chaves do matching (para comparar o resto)."""
    import copy
    q = copy.deepcopy(p)
    q["policy"].pop("matching")
    q["policy"].pop("batch_window_ticks")
    return q


def test_e2_is_batch_with_one_minute_window():
    p = load("e2_batch")
    assert p["policy"]["matching"] == "batch"
    assert p["policy"]["batch_window_ticks"] * p["time"]["tick_minutes"] == 1.0
    assert p["demand"]["event"]["enabled"] is True
    assert p["policy"]["relocation"]["enabled"] is False


def test_e2b_window_equals_one_tick():
    """E2b decide a cada passo, como o imediato."""
    p = load("e2b_batch_30s")
    assert p["policy"]["matching"] == "batch"
    assert p["policy"]["batch_window_ticks"] == 1


def test_e2_variants_differ_from_e1_only_in_matching():
    e1 = load("e1_baseline")
    assert without_matching(load("e2_batch")) == without_matching(e1)
    assert without_matching(load("e2b_batch_30s")) == without_matching(e1)


def test_e0b_differs_from_e0_only_in_matching():
    e0 = load("e0_normal_day")
    e0b = load("e0b_batch_normal_day")
    assert e0b["policy"]["matching"] == "batch"
    assert e0b["demand"]["event"]["enabled"] is False
    assert without_matching(e0b) == without_matching(e0)


def test_same_window_on_normal_day_and_peak():
    """Para a H4, o lote tem a mesma janela no dia normal e no pico."""
    assert (load("e0b_batch_normal_day")["policy"]["batch_window_ticks"]
            == load("e2_batch")["policy"]["batch_window_ticks"])
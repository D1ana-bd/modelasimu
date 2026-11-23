"""Testes dos KPIs (core/metrics.py), em especial os KPIs por zona.

Correr com:  pytest -v tests/test_metrics.py
"""

from __future__ import annotations

import copy
import math
from types import SimpleNamespace

import pytest

from rideshare_sim.core.entities import PassengerType, RequestStatus
from rideshare_sim.core.metrics import compute_kpis, pct_abandoned, zone_kpis
from rideshare_sim.model import load_params, run_replication

ZONE_KEYS = [
    "n_requests_event", "wait_mean_event_min", "wait_p90_event_min", "pct_abandoned_event",
    "n_requests_city", "wait_mean_city_min", "wait_p90_city_min", "pct_abandoned_city",
]


@pytest.fixture
def params() -> dict:
    return load_params()


def fake(status, ptype=PassengerType.CITY, wait=None):
    """Passageiro "falso" só com os atributos que as métricas usam (para contas à mão)."""
    return SimpleNamespace(
        status=status,
        ptype=ptype,
        t_pickup=None if wait is None else 1.0,
        wait_for_pickup=wait,
    )


# ------------------------------------------------------- contas feitas à mão

def test_pct_abandoned_by_hand():
    """2 desistências em 5 pedidos com desfecho conhecido = 40%.

    Os 3 que ainda estão à espera (WAITING) ficam fora do denominador;
    MATCHED e RIDING já não podem desistir, por isso contam como "não desistiu".
    """
    S = RequestStatus
    passengers = [
        fake(S.ABANDONED), fake(S.ABANDONED),
        fake(S.SERVED), fake(S.MATCHED), fake(S.RIDING),
        fake(S.WAITING), fake(S.WAITING), fake(S.WAITING),
    ]
    assert pct_abandoned(passengers) == pytest.approx(40.0)


def test_pct_abandoned_nobody_decided():
    """Sem nenhum desfecho conhecido (lista vazia ou só à espera) devolve 0%."""
    assert pct_abandoned([]) == 0.0
    assert pct_abandoned([fake(RequestStatus.WAITING)]) == 0.0


def test_zone_kpis_by_hand():
    """Separa por tipo e calcula espera média, P90 e desistências de cada zona."""
    S, E, C = RequestStatus, PassengerType.EVENT, PassengerType.CITY
    passengers = [
        # evento: esperas 2, 4, 6 min + 1 desistência  → média 4, 25% desistências
        fake(S.SERVED, E, wait=2.0), fake(S.SERVED, E, wait=4.0),
        fake(S.RIDING, E, wait=6.0), fake(S.ABANDONED, E),
        # cidade: 1 servido (1 min) + 1 ainda à espera  → média 1, 0% desistências
        fake(S.SERVED, C, wait=1.0), fake(S.WAITING, C),
    ]
    ev = zone_kpis(passengers, "event")
    ci = zone_kpis(passengers, "city")

    assert ev["n_requests_event"] == 4
    assert ev["wait_mean_event_min"] == pytest.approx(4.0)
    assert ev["wait_p90_event_min"] == pytest.approx(5.6)  # numpy: 4 + 0.8 * (6 - 4)
    assert ev["pct_abandoned_event"] == pytest.approx(25.0)

    assert ci["n_requests_city"] == 2
    assert ci["wait_mean_city_min"] == pytest.approx(1.0)
    assert ci["pct_abandoned_city"] == 0.0


def test_zone_without_pickups_gives_nan():
    """Sem ninguém recolhido não há espera para medir: NaN (e não 0, que seria enganador)."""
    k = zone_kpis([fake(RequestStatus.ABANDONED, PassengerType.EVENT)], "event")
    assert math.isnan(k["wait_mean_event_min"])
    assert math.isnan(k["wait_p90_event_min"])
    assert k["pct_abandoned_event"] == 100.0


# ------------------------------------------------- numa replicação completa

def test_compute_kpis_has_zone_keys(params):
    """O compute_kpis devolve os KPIs por zona (nomes combinados com a colega)."""
    k = compute_kpis(run_replication(params, seed=1))
    for key in ZONE_KEYS:
        assert key in k


def test_zones_add_up_to_total(params):
    """Cada pedido pertence a exatamente uma zona, e as desistências batem com o total."""
    m = run_replication(params, seed=1)
    k = compute_kpis(m)
    assert k["n_requests_event"] + k["n_requests_city"] == k["n_requests"]

    # o total de desistências reconstruído a partir das zonas bate com o global
    decided = {
        z: sum(1 for p in m.passengers
               if p.ptype == t and p.status != RequestStatus.WAITING)
        for z, t in (("event", PassengerType.EVENT), ("city", PassengerType.CITY))
    }
    from_zones = (k["pct_abandoned_event"] * decided["event"]
                  + k["pct_abandoned_city"] * decided["city"])
    assert from_zones / sum(decided.values()) == pytest.approx(k["pct_abandoned"])


def test_live_chart_matches_final_kpi(params):
    """O gráfico em tempo real e o KPI final usam a mesma definição de desistências."""
    m = run_replication(params, seed=2)
    k = compute_kpis(m)
    df = m.datacollector.get_model_vars_dataframe()
    assert df["Abandoned % (event)"].iloc[-1] == pytest.approx(k["pct_abandoned_event"])
    assert df["Abandoned % (city)"].iloc[-1] == pytest.approx(k["pct_abandoned_city"])


def test_normal_day_has_no_event_kpis(params):
    """E0 (sem evento): zero pedidos do evento, espera do evento = NaN, 0% desistências."""
    p = copy.deepcopy(params)
    p["demand"]["event"]["enabled"] = False
    k = compute_kpis(run_replication(p, seed=1))
    assert k["n_requests_event"] == 0
    assert math.isnan(k["wait_mean_event_min"])
    assert k["pct_abandoned_event"] == 0.0
    assert k["n_requests_city"] == k["n_requests"]


def test_event_zone_suffers_more_than_city(params):
    """Validação (face): com o pico, quem está no estádio desiste mais do que na cidade."""
    k = compute_kpis(run_replication(params, seed=1))
    assert k["pct_abandoned_event"] > k["pct_abandoned_city"]
    assert k["wait_mean_event_min"] > k["wait_mean_city_min"]
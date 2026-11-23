"""Testes dos números aleatórios comuns (CRN) entre experiências.

Com a mesma semente, a cidade e a frota inicial têm de ser exatamente iguais
em todas as experiências; só pode mudar o que a experiência muda de propósito.

Correr com:  pytest -v tests/test_crn.py
"""

from __future__ import annotations

import copy

import pytest

from rideshare_sim.core.entities import PassengerType
from rideshare_sim.model import RideshareModel, load_params, run_replication


@pytest.fixture
def params() -> dict:
    return load_params()


def city_requests_of(model) -> list[tuple]:
    """Impressão digital dos pedidos da cidade: instante, origem, destino, paciência."""
    return [(p.t_request, p.origin, p.destination, p.patience_min)
            for p in model.passengers if p.ptype == PassengerType.CITY]


def no_event(params) -> dict:
    p = copy.deepcopy(params)
    p["demand"]["event"]["enabled"] = False
    return p


def test_city_demand_identical_with_and_without_event(params):
    """E0 vs. E1, mesma semente: os pedidos da cidade são exatamente os mesmos."""
    for seed in range(3):
        e0 = run_replication(no_event(params), seed=seed)
        e1 = run_replication(params, seed=seed)
        assert city_requests_of(e0) == city_requests_of(e1)


def test_city_demand_identical_with_different_fleet(params):
    """Mudar a frota (ou a política) não altera a procura gerada."""
    small = copy.deepcopy(params)
    small["supply"]["n_vehicles"] = 50
    a = run_replication(params, seed=4)
    b = run_replication(small, seed=4)
    assert city_requests_of(a) == city_requests_of(b)


def test_event_demand_identical_with_different_city_rate(params):
    """O pico do evento também é independente da procura da cidade."""
    busier = copy.deepcopy(params)
    busier["demand"]["city_rate_per_min"] = 8
    a = run_replication(params, seed=5)
    b = run_replication(busier, seed=5)
    fp = lambda m: [(p.t_request, p.destination, p.patience_min)
                    for p in m.passengers if p.ptype == PassengerType.EVENT]
    assert fp(a) == fp(b)


def test_initial_fleet_identical_across_experiments(params):
    """A posição inicial dos carros só depende da semente."""
    a = RideshareModel(params, seed=6)
    b = RideshareModel(no_event(params), seed=6)
    assert [v.pos for v in a.vehicles] == [v.pos for v in b.vehicles]


def test_different_seeds_give_different_demand(params):
    """Sanidade: sementes diferentes dão procuras diferentes."""
    a = run_replication(params, seed=0)
    b = run_replication(params, seed=1)
    assert city_requests_of(a) != city_requests_of(b)
"""Testes das regras de matching (supply/matching.py).

Usam passageiros e carros "falsos" (só com posição e instante do pedido)
e o mundo verdadeiro, para as contas se poderem fazer à mão.

Correr com:  pytest -v tests/test_matching.py
"""

from __future__ import annotations

import itertools
from types import SimpleNamespace

import numpy as np
import pytest

from rideshare_sim.model import load_params
from rideshare_sim.supply.matching import match_batch, match_immediate, pickup_cost_matrix
from rideshare_sim.world.grid_world import GridWorld


@pytest.fixture
def world() -> GridWorld:
    return GridWorld(load_params())


def P(name, pos, t=0.0):
    """Passageiro falso."""
    return SimpleNamespace(name=name, pos=pos, t_request=t)


def V(name, pos):
    """Carro falso."""
    return SimpleNamespace(name=name, pos=pos)


def total_pickup(pairs, world) -> float:
    return sum(world.travel_time(v.pos, p.pos) for p, v in pairs)


def names(pairs) -> set[tuple[str, str]]:
    return {(p.name, v.name) for p, v in pairs}


def check_valid(pairs, waiting, free):
    """Cada passageiro e cada carro aparecem no máximo uma vez; nº de pares = mín(P, V)."""
    ps = [p for p, _ in pairs]
    vs = [v for _, v in pairs]
    assert len(set(map(id, ps))) == len(ps)
    assert len(set(map(id, vs))) == len(vs)
    assert len(pairs) == min(len(waiting), len(free))


# ------------------------------------------------------- casos feitos à mão

def test_batch_beats_greedy_by_hand(world):
    """Caso clássico em que a decisão "gulosa" (FIFO) é pior do que a ótima.

        x:   0    4  5          10
             P2   A  P1         B        (tudo na linha y = 0)

    Imediato: P1 (mais antigo) fica com A (1 célula) e P2 com B (10)  → 11 células.
    Lote:     P2 fica com A (4) e P1 com B (5)                         →  9 células.
    """
    p1, p2 = P("P1", (5, 0), t=0.0), P("P2", (0, 0), t=0.5)
    a, b = V("A", (4, 0)), V("B", (10, 0))
    tick = world.tick_minutes

    imm = match_immediate([p1, p2], [a, b], world)
    bat = match_batch([p1, p2], [a, b], world)

    assert names(imm) == {("P1", "A"), ("P2", "B")}
    assert names(bat) == {("P2", "A"), ("P1", "B")}
    assert total_pickup(imm, world) == pytest.approx(11 * tick)
    assert total_pickup(bat, world) == pytest.approx(9 * tick)


def test_cost_matrix_by_hand(world):
    """Linha = passageiro, coluna = carro, valor = tempo de recolha em minutos."""
    m = pickup_cost_matrix([P("P1", (5, 0)), P("P2", (0, 0))],
                           [V("A", (4, 0)), V("B", (10, 0))], world)
    tick = world.tick_minutes
    assert m.shape == (2, 2)
    assert np.allclose(m, np.array([[1, 5], [4, 10]]) * tick)


def test_more_passengers_than_cars(world):
    """3 passageiros, 2 carros: 2 pares; fica de fora o passageiro mais longe."""
    waiting = [P("perto1", (1, 0)), P("perto2", (9, 0)), P("longe", (40, 40))]
    free = [V("A", (0, 0)), V("B", (10, 0))]
    pairs = match_batch(waiting, free, world)
    check_valid(pairs, waiting, free)
    assert names(pairs) == {("perto1", "A"), ("perto2", "B")}


def test_more_cars_than_passengers(world):
    """1 passageiro, 3 carros: o passageiro fica com o carro mais próximo."""
    waiting = [P("P", (20, 20))]
    free = [V("longe", (0, 0)), V("perto", (21, 20)), V("medio", (25, 25))]
    assert names(match_batch(waiting, free, world)) == {("P", "perto")}


def test_empty_inputs(world):
    assert match_batch([], [V("A", (0, 0))], world) == []
    assert match_batch([P("P", (0, 0))], [], world) == []


# ------------------------------------------- propriedades em casos aleatórios

def random_instance(rng, n_p, n_v):
    waiting = [P(f"P{i}", (int(rng.integers(41)), int(rng.integers(41))), t=float(i))
               for i in range(n_p)]
    free = [V(f"V{j}", (int(rng.integers(41)), int(rng.integers(41)))) for j in range(n_v)]
    return waiting, free


def brute_force_min(waiting, free, world) -> float:
    """Custo mínimo testando todas as afetações possíveis (só para casos pequenos)."""
    k = min(len(waiting), len(free))
    best = np.inf
    for ps in itertools.combinations(waiting, k):
        for vs in itertools.permutations(free, k):
            best = min(best, sum(world.travel_time(v.pos, p.pos) for p, v in zip(ps, vs)))
    return best


@pytest.mark.parametrize("n_p,n_v", [(3, 3), (4, 2), (2, 5), (5, 4)])
def test_batch_is_optimal_vs_brute_force(world, n_p, n_v):
    """Em 20 casos aleatórios pequenos, o lote dá exatamente o mínimo possível."""
    rng = np.random.default_rng(n_p * 10 + n_v)
    for _ in range(20):
        waiting, free = random_instance(rng, n_p, n_v)
        pairs = match_batch(waiting, free, world)
        check_valid(pairs, waiting, free)
        assert total_pickup(pairs, world) == pytest.approx(brute_force_min(waiting, free, world))


def test_batch_never_worse_than_immediate(world):
    """Com carros suficientes para todos, o lote nunca tem custo total maior do que o imediato."""
    rng = np.random.default_rng(123)
    for _ in range(200):
        waiting, free = random_instance(rng, int(rng.integers(1, 15)), 15)
        imm = match_immediate(waiting, free, world)
        bat = match_batch(waiting, free, world)
        check_valid(bat, waiting, free)
        assert total_pickup(bat, world) <= total_pickup(imm, world) + 1e-9


def test_batch_is_deterministic(world):
    """Mesma entrada → exatamente os mesmos pares (reprodutibilidade)."""
    waiting, free = random_instance(np.random.default_rng(7), 10, 6)
    assert names(match_batch(waiting, free, world)) == names(match_batch(waiting, free, world))


# ------------------------------------------------------- ligação ao modelo

import copy  # noqa: E402

from rideshare_sim.core.entities import PassengerType  # noqa: E402
from rideshare_sim.core.metrics import compute_kpis  # noqa: E402
from rideshare_sim.model import RideshareModel, run_replication  # noqa: E402


def with_matching(mode: str, window: int = 2) -> dict:
    p = copy.deepcopy(load_params())
    p["policy"]["matching"] = mode
    p["policy"]["batch_window_ticks"] = window
    return p


def test_model_picks_matcher_from_config():
    assert RideshareModel(with_matching("batch"), seed=0).match is match_batch
    assert RideshareModel(with_matching("immediate"), seed=0).match is match_immediate
    assert RideshareModel(with_matching("batch"), seed=0).matching_mode == "batch"


def test_unknown_matching_mode_is_rejected():
    with pytest.raises(ValueError, match="policy.matching"):
        RideshareModel(with_matching("fastest"), seed=0)


def test_batch_matches_only_at_window_ends():
    """Janela de 2 passos (1 min): todos os matches acontecem em minutos certos."""
    m = run_replication(with_matching("batch", window=2), seed=1)
    t_match = [p.t_match for p in m.passengers if p.t_match is not None]
    assert t_match and all(t == int(t) for t in t_match)

    # no imediato há matches a meio do minuto (a cada 30 s)
    m = run_replication(with_matching("immediate"), seed=1)
    assert any(p.t_match != int(p.t_match) for p in m.passengers if p.t_match is not None)


def test_batch_run_keeps_request_balance():
    """Uma replicação completa em lote não perde pedidos."""
    k = compute_kpis(run_replication(with_matching("batch"), seed=2))
    assert k["n_served"] + k["n_abandoned"] + k["n_unresolved"] == k["n_requests"]
    assert k["n_served"] > 0


def test_same_demand_with_immediate_and_batch():
    """Números aleatórios comuns: mudar o matching não muda os pedidos gerados."""
    fp = lambda m: [(p.t_request, p.ptype, p.origin, p.destination, p.patience_min)
                    for p in m.passengers]
    a = run_replication(with_matching("immediate"), seed=3)
    b = run_replication(with_matching("batch"), seed=3)
    assert fp(a) == fp(b)
    assert any(p.ptype == PassengerType.EVENT for p in a.passengers)


def test_batch_with_one_tick_window_runs():
    """Lote com janela de 1 passo (30 s), para comparar só o algoritmo com o imediato."""
    m = run_replication(with_matching("batch", window=1), seed=4)
    assert any(p.t_match != int(p.t_match) for p in m.passengers if p.t_match is not None)
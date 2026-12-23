"""Testes do reposicionamento (Fase 3) – verificação cruzada.

Escritos por quem não implementou a política (Diana), para verificar o código
da Fase 3 (Catarina): supply/relocation.py, Vehicle.relocate_to e a ligação
no model.py. Não alteram o comportamento; documentam-no e protegem-no.

Correr com:  pytest -v tests/test_relocation.py
"""

from __future__ import annotations

import copy
from pathlib import Path
from types import SimpleNamespace

import pytest

from experiments.run import load_scenario
from rideshare_sim.core.entities import PassengerType, VehicleStatus
from rideshare_sim.core.metrics import compute_kpis
from rideshare_sim.model import RideshareModel, load_params, run_replication
from rideshare_sim.supply.relocation import relocate_to_event
from rideshare_sim.world.grid_world import GridWorld

SCENARIOS = Path(__file__).resolve().parents[1] / "config" / "scenarios"
S = VehicleStatus


# ------------------------------------------------------------ preparação

@pytest.fixture
def params() -> dict:
    return load_params()


def reloc_params(params, cap=None, lead=15, event=True) -> dict:
    p = copy.deepcopy(params)
    p["policy"]["relocation"].update({"enabled": True, "cap_pct": cap, "lead_min": lead})
    p["demand"]["event"]["enabled"] = event
    return p


def fake_fleet(positions, statuses=None):
    """Frota "falsa": carros só com posição, estado e uma referência ao modelo."""
    model = SimpleNamespace(vehicles=[])
    statuses = statuses or [S.IDLE] * len(positions)
    for i, (pos, st) in enumerate(zip(positions, statuses)):
        model.vehicles.append(SimpleNamespace(name=f"V{i}", pos=pos, status=st, model=model))
    return model.vehicles


def free_of(fleet):
    return [v for v in fleet if v.status == S.IDLE]


@pytest.fixture
def world(params) -> GridWorld:
    return GridWorld(params)


# estádio em (20, 20); zona do evento = distância ≤ 3
FAR = [(0, 0), (40, 40), (20, 0), (5, 20), (20, 30)]   # distâncias 40, 40, 20, 15, 10


# ------------------------------------------- quando é que a política atua

def test_disabled_does_nothing(params, world):
    p = copy.deepcopy(params)                                # base: relocation.enabled = false
    assert relocate_to_event(free_of(fake_fleet(FAR)), 0.0, p, world) == []


def test_no_event_does_nothing(params, world):
    """Num dia sem evento não há para onde reposicionar."""
    p = reloc_params(params, event=False)
    assert relocate_to_event(free_of(fake_fleet(FAR)), 0.0, p, world) == []


@pytest.mark.parametrize("t,acts", [(-15.5, False), (-15.0, True), (0.0, True),
                                    (59.5, True), (60.0, False), (90.0, False)])
def test_time_window(params, world, t, acts):
    """Atua de −lead_min (−15) até ao fim do pico (60 min, exclusive)."""
    p = reloc_params(params)
    moves = relocate_to_event(free_of(fake_fleet(FAR)), t, p, world)
    assert bool(moves) is acts


# --------------------------------------------------------- quem é enviado

def test_no_cap_sends_every_free_car_outside_zone(params, world):
    """Sem limite: todos os carros livres fora da zona vão para o estádio."""
    fleet = fake_fleet(FAR + [(21, 21)])                     # o último já está na zona
    moves = relocate_to_event(free_of(fleet), 0.0, reloc_params(params), world)
    sent = [v.name for v, _ in moves]
    assert set(sent) == {"V0", "V1", "V2", "V3", "V4"}       # V5 (na zona) fica
    assert all(target == world.stadium for _, target in moves)


def test_closest_cars_are_sent_first(params, world):
    """Os carros são escolhidos do mais perto para o mais longe do estádio."""
    moves = relocate_to_event(free_of(fake_fleet(FAR)), 0.0, reloc_params(params), world)
    dists = [world.distance(v.pos, world.stadium) for v, _ in moves]
    assert dists == sorted(dists)


def test_cap_limits_number_of_cars(params, world):
    """Frota de 10 e X = 30% → no máximo 3 carros; vão os 3 mais perto."""
    fleet = fake_fleet(FAR + [(0, 40), (40, 0), (1, 1), (2, 2), (39, 39)])
    moves = relocate_to_event(free_of(fleet), 0.0, reloc_params(params, cap=30), world)
    assert len(moves) == 3
    assert {v.name for v, _ in moves} == {"V4", "V3", "V2"}  # distâncias 10, 15, 20


def test_cap_counts_cars_already_there(params, world):
    """Carros já a caminho (RELOCATING) ou parados na zona ocupam lugares do limite.

    Frota de 10, X = 30% → 3 lugares; 1 a caminho + 1 parado na zona → sobra 1.
    """
    positions = FAR + [(0, 40), (40, 0), (1, 1), (10, 10), (20, 21)]
    statuses = [S.IDLE] * 8 + [S.RELOCATING, S.IDLE]          # V8 a caminho, V9 na zona
    fleet = fake_fleet(positions, statuses)
    moves = relocate_to_event(free_of(fleet), 0.0, reloc_params(params, cap=30), world)
    assert [v.name for v, _ in moves] == ["V4"]


def test_cap_full_sends_nobody(params, world):
    positions = FAR + [(20, 21), (21, 20), (19, 20)]
    statuses = [S.IDLE] * 5 + [S.IDLE, S.IDLE, S.RELOCATING]
    fleet = fake_fleet(positions, statuses)                   # 8 carros, X = 25% → 2 lugares, já há 3
    assert relocate_to_event(free_of(fleet), 0.0, reloc_params(params, cap=25), world) == []


def test_cap_rounds_down(params, world):
    """X% da frota arredonda para baixo: 5 carros × 30% = 1,5 → 1 carro."""
    moves = relocate_to_event(free_of(fake_fleet(FAR)), 0.0, reloc_params(params, cap=30), world)
    assert len(moves) == 1


# ------------------------------------------------------ comportamento do carro

def test_vehicle_relocation_by_hand(params):
    """Um carro a 4 células do estádio: 4 passos a RELOCATING, 1 km vazio, depois IDLE."""
    m = RideshareModel(reloc_params(params), seed=0)
    v = m.vehicles[0]
    start = (m.world.stadium[0] - 4, m.world.stadium[1])
    m.grid.move_agent(v, start)
    v.relocate_to(m.world.stadium)
    assert v.status == S.RELOCATING and not v.is_free         # a caminho não aceita pedidos

    for _ in range(3):
        v.step()
        assert v.status == S.RELOCATING
    v.step()
    assert v.pos == m.world.stadium
    assert v.status == S.IDLE and v.target is None
    assert v.km_empty == pytest.approx(4 * m.world.cell_km)   # 4 × 250 m = 1 km
    assert v.km_loaded == 0.0
    assert v.busy_ticks == 4                                  # conta para a utilização


def test_relocate_to_own_cell_does_nothing(params):
    m = RideshareModel(reloc_params(params), seed=0)
    v = m.vehicles[0]
    v.relocate_to(v.pos)
    assert v.status == S.IDLE


# ------------------------------------------------------ no modelo completo

def run_tracking(p, seed=1):
    """Corre uma replicação e guarda, em cada passo, o nº de carros a reposicionar."""
    m = RideshareModel(p, seed=seed)
    trace = []
    while m.running:
        m.step()
        trace.append((m.time_min, sum(v.status == S.RELOCATING for v in m.vehicles)))
    return m, trace


def test_relocation_happens_only_when_enabled(params):
    _, off = run_tracking(params)
    _, on = run_tracking(reloc_params(params))
    assert max(n for _, n in off) == 0
    assert max(n for _, n in on) > 0


def test_no_relocation_before_lead_time(params):
    """Ninguém começa a reposicionar antes de −15 min."""
    _, trace = run_tracking(reloc_params(params))
    assert all(n == 0 for t, n in trace if t < -15)
    assert any(n > 0 for t, n in trace if -15 <= t < 0)


@pytest.mark.parametrize("cap", [10, 30, 50])
def test_cap_respected_at_every_step(params, cap):
    """Em nenhum passo há mais carros a reposicionar do que X% da frota."""
    p = reloc_params(params, cap=cap)
    m, trace = run_tracking(p)
    limit = int(len(m.vehicles) * cap / 100)
    assert max(n for _, n in trace) <= limit


def test_relocation_keeps_request_balance(params):
    k = compute_kpis(run_replication(reloc_params(params), seed=2))
    assert k["n_served"] + k["n_abandoned"] + k["n_unresolved"] == k["n_requests"]


def test_relocation_does_not_change_demand(params):
    """Números aleatórios comuns: o reposicionamento não muda os pedidos gerados."""
    fp = lambda m: [(p.t_request, p.ptype, p.origin, p.destination, p.patience_min)
                    for p in m.passengers]
    a = run_replication(params, seed=3)
    b = run_replication(reloc_params(params), seed=3)
    assert fp(a) == fp(b)
    assert any(p.ptype == PassengerType.EVENT for p in a.passengers)


def test_relocation_adds_empty_km(params):
    """Validação de face: mandar carros vazios para o estádio aumenta os km vazios."""
    km = lambda p: sum(compute_kpis(run_replication(p, seed=s))["km_empty"] for s in range(3))
    assert km(reloc_params(params)) > km(params)


def test_relocation_works_with_batch_matching(params):
    """As duas políticas juntas (candidato ao E5) correm sem erros."""
    p = reloc_params(params, cap=30)
    p["policy"]["matching"] = "batch"
    p["policy"]["batch_window_ticks"] = 1
    k = compute_kpis(run_replication(p, seed=4))
    assert k["n_served"] + k["n_abandoned"] + k["n_unresolved"] == k["n_requests"]


# ------------------------------------------------------------- cenários

def test_e3_scenario_turns_relocation_on():
    """Protege contra o erro original: o E3 tem mesmo o reposicionamento ligado."""
    _, p = load_scenario(SCENARIOS / "e3_relocation.yaml")
    r = p["policy"]["relocation"]
    assert r["enabled"] is True and r["cap_pct"] is None and r["lead_min"] == 15
    assert p["policy"]["matching"] == "immediate"


@pytest.mark.parametrize("x", [10, 20, 30, 40, 50])
def test_e4_scenarios_have_their_cap(x):
    _, p = load_scenario(SCENARIOS / f"e4_relocation_cap{x}.yaml")
    assert p["policy"]["relocation"]["enabled"] is True
    assert p["policy"]["relocation"]["cap_pct"] == x


def test_e3_e4_differ_from_e1_only_in_relocation():
    """Para comparar com o E1, só pode mudar o reposicionamento."""
    _, e1 = load_scenario(SCENARIOS / "e1_baseline.yaml")
    names = ["e3_relocation"] + [f"e4_relocation_cap{x}" for x in (10, 20, 30, 40, 50)]
    for name in names:
        _, p = load_scenario(SCENARIOS / f"{name}.yaml")
        p["policy"]["relocation"] = e1["policy"]["relocation"]
        assert p == e1, name
"""KPIs: em tempo real (para os gráficos) e no fim de cada replicação."""

from __future__ import annotations

import numpy as np

from rideshare_sim.core.entities import PassengerType, RequestStatus, VehicleStatus


# ------------------------------------------------ em tempo real (DataCollector)

def _count(model, status, ptype=None) -> int:
    return sum(1 for p in model.passengers
               if p.status == status and (ptype is None or p.ptype == ptype))


def pct_abandoned(passengers) -> float:
    """% de desistências entre os pedidos com desfecho já conhecido.

    Definição usada em todo o projeto (gráficos e KPIs finais):
        desistências / (pedidos − pedidos ainda à espera de match)

    Quem já tem carro (MATCHED, RIDING, SERVED) já não pode desistir, porque a
    paciência só conta enquanto espera; por isso entra no denominador como
    "não desistiu". Só fica de fora quem ainda está à espera (WAITING), cujo
    desfecho ainda não se sabe.
    """
    decided = [p for p in passengers if p.status != RequestStatus.WAITING]
    if not decided:
        return 0.0
    return 100 * sum(p.status == RequestStatus.ABANDONED for p in decided) / len(decided)


def _pct_abandoned(model, ptype) -> float:
    """% de desistências (ver `pct_abandoned`) só dos passageiros deste tipo."""
    return pct_abandoned([p for p in model.passengers if p.ptype == ptype])


MODEL_REPORTERS = {
    "Minute": lambda m: m.time_min,
    "Abandoned % (city)": lambda m: _pct_abandoned(m, PassengerType.CITY),
    "Abandoned % (event)": lambda m: _pct_abandoned(m, PassengerType.EVENT),
    "Busy %": lambda m: 100 * sum(v.status != VehicleStatus.IDLE for v in m.vehicles) / max(len(m.vehicles), 1),
    "Waiting (city)": lambda m: _count(m, RequestStatus.WAITING, PassengerType.CITY),
    "Waiting (event)": lambda m: _count(m, RequestStatus.WAITING, PassengerType.EVENT),
    "Abandoned (city)": lambda m: _count(m, RequestStatus.ABANDONED, PassengerType.CITY),
    "Abandoned (event)": lambda m: _count(m, RequestStatus.ABANDONED, PassengerType.EVENT),
    "Served": lambda m: _count(m, RequestStatus.SERVED),
    "Idle vehicles": lambda m: sum(v.status == VehicleStatus.IDLE for v in m.vehicles),
    "Busy vehicles": lambda m: sum(v.status != VehicleStatus.IDLE for v in m.vehicles),
}


# ------------------------------------------------------ no fim da replicação

def _wait_stats(passengers) -> tuple[float, float]:
    """Espera até à recolha (média e P90, em min) de quem chegou a ser recolhido.

    Quem desistiu não entra (nunca foi recolhido): isto subestima a espera
    quando há muitas desistências, por isso deve ler-se junto com a % de
    desistências. Sem nenhum passageiro recolhido devolve NaN (sem dados).
    """
    waits = np.array([p.wait_for_pickup for p in passengers if p.t_pickup is not None])
    if not waits.size:
        return np.nan, np.nan
    return float(waits.mean()), float(np.percentile(waits, 90))


def zone_kpis(passengers, zone: str) -> dict:
    """KPIs de uma zona, com o nome da zona como sufixo.

    A zona é definida pelo TIPO de passageiro (decisão do grupo, opção A):
        "event" = pico do estádio (PassengerType.EVENT)
        "city"  = procura normal da cidade (PassengerType.CITY)
    """
    ptype = {"event": PassengerType.EVENT, "city": PassengerType.CITY}[zone]
    group = [p for p in passengers if p.ptype == ptype]
    wait_mean, wait_p90 = _wait_stats(group)
    return {
        f"n_requests_{zone}": len(group),
        f"wait_mean_{zone}_min": wait_mean,
        f"wait_p90_{zone}_min": wait_p90,
        f"pct_abandoned_{zone}": pct_abandoned(group),
    }


def compute_kpis(model) -> dict:
    passengers = model.passengers
    vehicles = model.vehicles
    n = len(passengers)

    served = [p for p in passengers if p.status == RequestStatus.SERVED]
    abandoned = [p for p in passengers if p.status == RequestStatus.ABANDONED]
    wait_mean, wait_p90 = _wait_stats(passengers)

    total_ticks = model.steps
    utilization = (sum(v.busy_ticks for v in vehicles) / (len(vehicles) * total_ticks)
                   if vehicles and total_ticks else 0.0)

    km_empty = sum(v.km_empty for v in vehicles)
    km_loaded = sum(v.km_loaded for v in vehicles)
    km_total = km_empty + km_loaded

    left_queue = [p.t_match for p in passengers if p.t_match is not None]
    left_queue += [p.t_abandon for p in abandoned]

    kpis = {
        "n_requests": n,
        "n_served": len(served),
        "n_abandoned": len(abandoned),
        "n_unresolved": n - len(served) - len(abandoned),
        "pct_abandoned": pct_abandoned(passengers),
        "wait_mean_min": wait_mean,
        "wait_p90_min": wait_p90,
        "utilization": utilization,
        "km_empty": km_empty,
        "km_loaded": km_loaded,
        "pct_km_empty": 100 * km_empty / km_total if km_total else 0.0,
        "emissions_kg_co2": km_total * model.params["kpi"]["emission_kg_co2_per_km"],
        "clearance_time_min": max(left_queue) if left_queue else 0.0,
        "end_time_min": model.time_min,
    }
    # KPIs por zona (evento vs. resto da cidade)
    kpis.update(zone_kpis(passengers, "event"))
    kpis.update(zone_kpis(passengers, "city"))
    return kpis


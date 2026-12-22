"""Política de reposicionamento preventivo para a zona do evento."""

from __future__ import annotations

from typing import TYPE_CHECKING

from rideshare_sim.core.entities import VehicleStatus
from rideshare_sim.core.interfaces import Cell, World

if TYPE_CHECKING:
    from rideshare_sim.supply.vehicle import Vehicle


def relocate_to_event(
    free: list[Vehicle], time_min: float, params: dict, world: World
) -> list[tuple[Vehicle, Cell]]:
    """Envia os carros livres mais próximos para o estádio, até `cap_pct`% da frota.

    Atua apenas com o reposicionamento e o evento ativos, dentro da janela
    `-lead_min <= time_min < duration_min`.
    """
    reloc = params["policy"]["relocation"]
    event = params["demand"]["event"]

    if not reloc["enabled"] or not event["enabled"] or not free:
        return []

    if time_min < -reloc["lead_min"] or time_min >= event["duration_min"]:
        return []

    candidates = [v for v in free if not world.in_event_zone(v.pos)]
    if not candidates:
        return []
    candidates.sort(key=lambda v: world.distance(v.pos, world.stadium))

    cap_pct = reloc["cap_pct"]
    if cap_pct is None:
        chosen = candidates
    else:
        model = getattr(free[0], "model", None)
        all_vehicles = (
            model.vehicles
            if model is not None and hasattr(model, "vehicles")
            else free
        )
        n_total = len(all_vehicles) if model is not None else params["supply"]["n_vehicles"]
        already_there = sum(
            1
            for v in all_vehicles
            if v.status == VehicleStatus.RELOCATING
            or (v.status == VehicleStatus.IDLE and world.in_event_zone(v.pos))
        )
        max_cars = int(n_total * cap_pct / 100)
        slots = max(0, max_cars - already_there)
        chosen = candidates[:slots]

    return [(v, world.stadium) for v in chosen]

"""Regras de matching (que carro livre vai buscar que passageiro).

match_immediate: baseline. Por ordem de chegada (FIFO), cada passageiro fica
                 com o carro livre mais próximo (decisão "gulosa", um a um).
match_batch:     Fase 2. Junta os pedidos de uma janela e escolhe, de uma vez,
                 a afetação que minimiza o tempo TOTAL de recolha
                 (problema de afetação, resolvido de forma ótima).

As duas têm a mesma assinatura (ver core/interfaces.py: Match). Quem é chamada
e de quanto em quanto tempo decide-o o model.py.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment


def match_immediate(waiting, free, world):
    """O passageiro que espera há mais tempo fica com o carro livre mais próximo."""
    available = list(free)
    pairs = []
    for p in sorted(waiting, key=lambda p: p.t_request):
        if not available:
            break
        nearest = min(available, key=lambda v: world.travel_time(v.pos, p.pos))
        pairs.append((p, nearest))
        available.remove(nearest)
    return pairs


def pickup_cost_matrix(waiting, free, world) -> np.ndarray:
    """Matriz de custos: linha = passageiro, coluna = carro, valor = tempo de recolha (min)."""
    return np.array([[world.travel_time(v.pos, p.pos) for v in free] for p in waiting],
                    dtype=float).reshape(len(waiting), len(free))


def match_batch(waiting, free, world):
    """Afetação ótima: minimiza a soma dos tempos de recolha de todos os pares.

    Usa `scipy.optimize.linear_sum_assignment` (algoritmo húngaro) sobre a
    matriz de custos passageiro × carro:
        - se há mais carros do que passageiros, todos os passageiros têm carro;
        - se há mais passageiros do que carros, cada carro fica com um
          passageiro e os que sobram continuam à espera da janela seguinte
          (a sua paciência continua a contar).

    Os passageiros são ordenados por ordem de chegada antes de montar a matriz,
    por isso, entre soluções com o mesmo custo total, o algoritmo tende a
    preferir os mais antigos. O resultado é determinístico (mesma entrada,
    mesmos pares), o que mantém a reprodutibilidade das replicações.

    Nota: só se minimiza o tempo de recolha; quanto tempo cada passageiro já
    esperou não entra no custo. Com poucos carros, um passageiro longe de
    todos os carros pode ficar várias janelas sem carro (ver testes).
    """
    if not waiting or not free:
        return []
    passengers = sorted(waiting, key=lambda p: p.t_request)
    vehicles = list(free)
    rows, cols = linear_sum_assignment(pickup_cost_matrix(passengers, vehicles, world))
    return [(passengers[i], vehicles[j]) for i, j in zip(rows, cols)]


# Nome no config (policy.matching) → função. O model.py escolhe por aqui.
MATCHERS = {
    "immediate": match_immediate,
    "batch": match_batch,
}
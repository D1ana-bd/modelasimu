"""Corre uma experiência: N replicações de um cenário e guarda os resultados.

Um cenário é um YAML pequeno em config/scenarios/ que só diz o que muda em
relação ao config/base.yaml:

    name: e1_baseline
    description: "..."
    overrides:
      demand: {event: {enabled: true}}

Números aleatórios comuns: a replicação i usa sempre a semente i (0 … N−1),
em todas as experiências. Assim, E0 e E1 com a mesma semente partem da mesma
sequência de números aleatórios, e as diferenças entre experiências têm menos
"ruído" (comparação emparelhada no analysis/stats.py).

Uso (a partir da raiz do repositório):
    python -m experiments.run config/scenarios/e1_baseline.yaml
    python -m experiments.run config/scenarios/e0_normal_day.yaml --reps 5

Ficheiros criados em experiments/results/:
    <nome>.csv             1 linha por replicação, com todos os KPIs
    <nome>_timeseries.csv  série temporal (DataCollector) de todas as replicações
    <nome>_params.yaml     parâmetros usados (para reprodutibilidade)
"""

from __future__ import annotations

import argparse
import copy
import time
from pathlib import Path

import pandas as pd
import yaml

from rideshare_sim.core.metrics import compute_kpis
from rideshare_sim.model import load_params, run_replication

RESULTS_DIR = Path(__file__).resolve().parent / "results"
ALLOWED_SCENARIO_KEYS = {"name", "description", "overrides"}


# ------------------------------------------------------------ cenários

def deep_merge(base: dict, overrides: dict, path: str = "") -> dict:
    """Devolve uma cópia de `base` com os valores de `overrides` por cima.

    Só aceita chaves que já existem no base: um erro de escrita no cenário
    (ex.: `enabeld`) dá erro em vez de ser ignorado em silêncio.
    """
    merged = copy.deepcopy(base)
    for key, value in overrides.items():
        where = f"{path}.{key}" if path else key
        if key not in merged:
            raise KeyError(f"Chave desconhecida no cenário: '{where}' (não existe no base.yaml)")
        if isinstance(value, dict) and isinstance(merged[key], dict):
            merged[key] = deep_merge(merged[key], value, where)
        else:
            merged[key] = value
    return merged


def load_scenario(path: Path | str, base: dict | None = None) -> tuple[str, dict]:
    """Lê um cenário e devolve (nome, parâmetros completos).

    O cenário só pode ter as chaves `name`, `description` e `overrides`.
    Um cenário escrito como cópia do base.yaml (sem `overrides:`) dá erro:
    se não desse, as alterações seriam ignoradas em silêncio e a experiência
    correria com os valores do base.
    """
    path = Path(path)
    with open(path) as f:
        scenario = yaml.safe_load(f) or {}
    unknown = set(scenario) - ALLOWED_SCENARIO_KEYS
    if unknown:
        raise ValueError(
            f"{path.name}: chaves não permitidas no topo do cenário: {sorted(unknown)}. "
            "Um cenário só tem `name`, `description` e `overrides:` "
            "(com o que muda em relação ao base.yaml).")
    name = scenario.get("name", path.stem)
    params = deep_merge(base if base is not None else load_params(), scenario.get("overrides") or {})
    return name, params


# ---------------------------------------------------------- experiência

def run_experiment(
    name: str,
    params: dict,
    reps: int,
    out_dir: Path | str = RESULTS_DIR,
    verbose: bool = True,
) -> pd.DataFrame:
    """Corre `reps` replicações (sementes 0 … reps−1) e guarda os 3 ficheiros.

    Devolve o DataFrame dos KPIs (1 linha por replicação).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows, series = [], []
    t0 = time.perf_counter()
    for seed in range(reps):
        model = run_replication(params, seed=seed)
        rows.append({"scenario": name, "seed": seed, **compute_kpis(model)})

        ts = model.datacollector.get_model_vars_dataframe()
        ts.insert(0, "seed", seed)
        ts.insert(0, "scenario", name)
        series.append(ts)

        if verbose:
            print(f"  [{name}] replicação {seed + 1}/{reps}", end="\r", flush=True)

    kpis = pd.DataFrame(rows)
    kpis.to_csv(out_dir / f"{name}.csv", index=False)
    pd.concat(series, ignore_index=True).to_csv(out_dir / f"{name}_timeseries.csv", index=False)
    with open(out_dir / f"{name}_params.yaml", "w") as f:
        yaml.safe_dump({"name": name, "replications": reps, "seeds": f"0..{reps - 1}",
                        "params": params}, f, sort_keys=False, allow_unicode=True)

    if verbose:
        print(f"  [{name}] {reps} replicações em {time.perf_counter() - t0:.1f} s"
              f"  →  {out_dir / (name + '.csv')}")
    return kpis


# ------------------------------------------------------------------ CLI

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Corre N replicações de um cenário.")
    parser.add_argument("scenario", help="ficheiro YAML em config/scenarios/")
    parser.add_argument("--reps", type=int, default=None,
                        help="número de replicações (por omissão: `replications` do base.yaml)")
    parser.add_argument("--out", default=str(RESULTS_DIR), help="pasta dos resultados")
    args = parser.parse_args(argv)

    name, params = load_scenario(args.scenario)
    reps = args.reps if args.reps is not None else params["replications"]
    run_experiment(name, params, reps, out_dir=args.out)


if __name__ == "__main__":
    main()
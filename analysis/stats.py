"""Estatística das experiências: médias, IC a 95% e comparações emparelhadas.

Cada experiência tem N replicações independentes (sementes 0 … N−1). Para cada
KPI, a média das N replicações é uma estimativa; o intervalo de confiança usa
a distribuição t de Student com N−1 graus de liberdade (Law & Kelton):

    média ± t(1−α/2; N−1) · s / √N

Comparação de duas experiências A e B: como usam as MESMAS sementes (números
aleatórios comuns), comparamos replicação a replicação. Para cada semente
calcula-se a diferença D = B − A e faz-se o IC de D (teste t emparelhado).
Se o IC não contém 0, a diferença é estatisticamente significativa.

Uso (a partir da raiz do repositório):
    python -m analysis.stats experiments/results/e1_baseline.csv
    python -m analysis.stats experiments/results/e1_baseline.csv \\
        --compare experiments/results/e0_normal_day.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as st

# KPIs mostrados por omissão (os mais importantes para as hipóteses)
MAIN_KPIS = [
    "pct_abandoned_event", "pct_abandoned_city",
    "wait_mean_event_min", "wait_p90_event_min",
    "wait_mean_city_min", "wait_p90_city_min",
    "pct_abandoned", "wait_mean_min",
    "utilization", "pct_km_empty", "km_empty", "emissions_kg_co2",
]

# colunas que não são KPIs
_NOT_KPIS = {"scenario", "seed", "end_time_min"}


def kpi_columns(df: pd.DataFrame) -> list[str]:
    """Todas as colunas numéricas que são KPIs."""
    return [c for c in df.select_dtypes("number").columns if c not in _NOT_KPIS]


# ---------------------------------------------------------- uma amostra

def mean_ci(values, alpha: float = 0.05) -> dict:
    """Média, desvio-padrão e IC (1−alpha) com t de Student. Ignora NaN.

    Com menos de 2 valores não há IC (devolve NaN).
    """
    x = np.asarray(values, dtype=float)
    x = x[~np.isnan(x)]
    n = x.size
    if n == 0:
        return {"n": 0, "mean": np.nan, "std": np.nan,
                "ci_low": np.nan, "ci_high": np.nan, "half_width": np.nan}
    mean = float(x.mean())
    if n == 1:
        return {"n": 1, "mean": mean, "std": np.nan,
                "ci_low": np.nan, "ci_high": np.nan, "half_width": np.nan}
    std = float(x.std(ddof=1))                     # desvio-padrão amostral (N−1)
    half = float(st.t.ppf(1 - alpha / 2, n - 1) * std / np.sqrt(n))
    return {"n": n, "mean": mean, "std": std,
            "ci_low": mean - half, "ci_high": mean + half, "half_width": half}


def summarize(df: pd.DataFrame, kpis: list[str] | None = None, alpha: float = 0.05) -> pd.DataFrame:
    """Tabela com n, média, desvio-padrão e IC de cada KPI (1 linha por KPI)."""
    kpis = kpis or kpi_columns(df)
    table = pd.DataFrame({k: mean_ci(df[k], alpha) for k in kpis}).T
    table.index.name = "kpi"
    table["n"] = table["n"].astype(int)
    return table


def reps_needed(values, rel_precision: float = 0.05, alpha: float = 0.05) -> int | float:
    """Quantas replicações seriam precisas para a meia-largura do IC ser
    `rel_precision` × média (aproximação de Law & Kelton: n* = n · (h / h*)²).

    Serve para justificar no relatório que 30 replicações chegam.
    Devolve NaN se a média for 0 ou não houver dados.
    """
    r = mean_ci(values, alpha)
    if r["n"] < 2 or not r["mean"]:
        return np.nan
    target = rel_precision * abs(r["mean"])
    if r["half_width"] == 0:
        return r["n"]
    return int(np.ceil(r["n"] * (r["half_width"] / target) ** 2))


# -------------------------------------------------- comparação emparelhada

def paired_diff(a: pd.DataFrame, b: pd.DataFrame, kpi: str, alpha: float = 0.05) -> dict:
    """IC da diferença B − A de um KPI, emparelhando as replicações pela semente.

    Só entram as sementes com valor nos dois lados (sem NaN).
    """
    pairs = a[["seed", kpi]].merge(b[["seed", kpi]], on="seed", suffixes=("_a", "_b")).dropna()
    d = (pairs[f"{kpi}_b"] - pairs[f"{kpi}_a"]).to_numpy()
    r = mean_ci(d, alpha)

    # teste t emparelhado (H0: diferença média = 0)
    if r["n"] < 2:
        p = np.nan
    elif r["std"] == 0:                            # diferença sempre igual
        p = 1.0 if r["mean"] == 0 else 0.0
    else:
        t = r["mean"] / (r["std"] / np.sqrt(r["n"]))
        p = float(2 * st.t.sf(abs(t), r["n"] - 1))

    significant = bool(r["n"] >= 2 and (r["ci_low"] > 0 or r["ci_high"] < 0))
    return {
        "n_pairs": r["n"],
        "mean_a": float(pairs[f"{kpi}_a"].mean()) if r["n"] else np.nan,
        "mean_b": float(pairs[f"{kpi}_b"].mean()) if r["n"] else np.nan,
        "diff": r["mean"], "ci_low": r["ci_low"], "ci_high": r["ci_high"],
        "p_value": p, "significant": significant,
    }


def compare(a: pd.DataFrame, b: pd.DataFrame, kpis: list[str] | None = None,
            alpha: float = 0.05) -> pd.DataFrame:
    """Tabela de comparação emparelhada B − A para vários KPIs (1 linha por KPI)."""
    kpis = kpis or [k for k in kpi_columns(a) if k in b.columns]
    table = pd.DataFrame({k: paired_diff(a, b, k, alpha) for k in kpis}).T
    table.index.name = "kpi"
    table["n_pairs"] = table["n_pairs"].astype(int)
    table["significant"] = table["significant"].astype(bool)
    return table


# ------------------------------------------------------------------ CLI

def _name(df: pd.DataFrame, path: str) -> str:
    return str(df["scenario"].iloc[0]) if "scenario" in df.columns else Path(path).stem


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Média e IC 95% dos KPIs de uma experiência.")
    parser.add_argument("results", help="CSV de uma experiência (experiments/results/<nome>.csv)")
    parser.add_argument("--compare", help="CSV de referência A; mostra a diferença results − A")
    parser.add_argument("--all", action="store_true", help="mostrar todos os KPIs (não só os principais)")
    parser.add_argument("--alpha", type=float, default=0.05)
    args = parser.parse_args(argv)

    b = pd.read_csv(args.results)
    kpis = None if args.all else [k for k in MAIN_KPIS if k in b.columns]
    level = int(round(100 * (1 - args.alpha)))

    with pd.option_context("display.float_format", "{:.3f}".format, "display.width", 160, "display.max_columns", None):
        print(f"\n== {_name(b, args.results)}: média e IC {level}% ==")
        print(summarize(b, kpis, args.alpha))
        if args.compare:
            a = pd.read_csv(args.compare)
            print(f"\n== {_name(b, args.results)} − {_name(a, args.compare)}"
                  f" (emparelhado por semente, IC {level}%) ==")
            print(compare(a, b, kpis, args.alpha))


if __name__ == "__main__":
    main()
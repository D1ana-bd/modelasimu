"""Gráficos e tabelas para o relatório (a partir dos CSV do experiments/run.py).

Gera, em report/figures/:
    waiting_<A>_vs_<B>.png   pessoas à espera ao longo do tempo (evento e cidade),
                             média das replicações com banda do IC 95%
    kpis_<A>_vs_<B>.png      desistências e espera média por zona, com IC 95%
    kpis_<A>_vs_<B>.csv/.md  tabela de KPIs (média [IC 95%]) por experiência

Funciona para qualquer número de experiências (até 4), por isso serve também
para a Fase 2 (E1 vs. E2) e para a Fase 3 da colega.

Uso (a partir da raiz do repositório):
    python -m analysis.plots e0_normal_day e1_baseline --labels "E0 dia normal" "E1 baseline"
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # sem janela: só grava ficheiros
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats as st

from analysis.stats import mean_ci

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "experiments" / "results"
FIGURES_DIR = ROOT / "report" / "figures"

# Paleta categórica validada para daltonismo (ordem fixa: a cor segue a
# experiência, nunca a posição). Texto sempre em cinzento-escuro, nunca na cor.
SERIES_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
TEXT = "#0b0b0b"
TEXT_2 = "#52514e"
GRID = "#e4e3df"
SURFACE = "#fcfcfb"

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "font.size": 10, "axes.titlesize": 11, "axes.labelsize": 10,
    "axes.edgecolor": GRID, "axes.labelcolor": TEXT_2, "axes.titlecolor": TEXT,
    "xtick.color": TEXT_2, "ytick.color": TEXT_2,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "legend.frameon": False,
})

# KPIs da tabela e do gráfico de barras: (coluna, rótulo, unidade)
TABLE_KPIS = [
    ("pct_abandoned_event", "Desistências – evento", "%"),
    ("pct_abandoned_city", "Desistências – cidade", "%"),
    ("wait_mean_event_min", "Espera média – evento", "min"),
    ("wait_p90_event_min", "Espera P90 – evento", "min"),
    ("wait_mean_city_min", "Espera média – cidade", "min"),
    ("wait_p90_city_min", "Espera P90 – cidade", "min"),
    ("utilization", "Utilização da frota", "fração"),
    ("pct_km_empty", "Km vazios", "%"),
    ("emissions_kg_co2", "Emissões", "kg CO2"),
]


# ------------------------------------------------------------ dados

def kpi_values(df: pd.DataFrame, col: str) -> pd.Series:
    """Valores de um KPI por replicação; NaN onde o KPI não tem sentido.

    Os KPIs do evento numa replicação sem pedidos do evento (E0) ficam NaN:
    "0% de desistências no evento" num dia sem evento seria enganador.
    """
    if col not in df:
        return pd.Series(np.nan, index=df.index)
    values = df[col].astype(float)
    if col.endswith("_event") or "_event_" in col:
        values = values.where(df["n_requests_event"] > 0)
    return values


def _markdown(table: pd.DataFrame) -> str:
    """Tabela em Markdown (sem depender do pacote `tabulate`)."""
    cols = [table.index.name or ""] + list(table.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for idx, row in table.iterrows():
        lines.append("| " + " | ".join([str(idx)] + [str(v) for v in row]) + " |")
    return "\n".join(lines) + "\n"


def load(name: str, results_dir: Path | str = RESULTS_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lê os KPIs e a série temporal de uma experiência."""
    results_dir = Path(results_dir)
    return (pd.read_csv(results_dir / f"{name}.csv"),
            pd.read_csv(results_dir / f"{name}_timeseries.csv"))


def timeseries_ci(ts: pd.DataFrame, column: str, alpha: float = 0.05) -> pd.DataFrame:
    """Média e IC (t de Student) de uma coluna, minuto a minuto, entre replicações."""
    g = ts.groupby("Minute")[column]
    n, mean, std = g.count(), g.mean(), g.std(ddof=1).fillna(0.0)
    half = st.t.ppf(1 - alpha / 2, np.maximum(n - 1, 1)) * std / np.sqrt(n)
    return pd.DataFrame({"mean": mean, "ci_low": mean - half, "ci_high": mean + half})


def kpi_table(runs: dict[str, pd.DataFrame], alpha: float = 0.05) -> pd.DataFrame:
    """Tabela "média [IC]" com 1 linha por KPI e 1 coluna por experiência."""
    rows = {}
    for col, label, unit in TABLE_KPIS:
        row = {}
        for exp, df in runs.items():
            r = mean_ci(kpi_values(df, col), alpha)
            row[exp] = ("–" if r["n"] == 0
                        else f"{r['mean']:.2f} [{r['ci_low']:.2f}; {r['ci_high']:.2f}]")
        rows[f"{label} ({unit})"] = row
    table = pd.DataFrame(rows).T
    table.index.name = "KPI"
    return table


# --------------------------------------------------------- gráficos

def plot_waiting(series: dict[str, pd.DataFrame], path: Path, alpha: float = 0.05) -> Path:
    """Pessoas à espera de match ao longo do tempo: evento (esq.) e cidade (dir.)."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharex=True)
    panels = [("Waiting (event)", "Zona do evento (estádio)"), ("Waiting (city)", "Resto da cidade")]

    for ax, (col, title) in zip(axes, panels):
        for i, (exp, ts) in enumerate(series.items()):
            c = timeseries_ci(ts, col, alpha)
            color = SERIES_COLORS[i]
            ax.fill_between(c.index, c["ci_low"].clip(lower=0), c["ci_high"],
                            color=color, alpha=0.18, linewidth=0)
            ax.plot(c.index, c["mean"], color=color, linewidth=2, label=exp)
        ax.axvline(0, color=TEXT_2, linewidth=1, linestyle=(0, (4, 3)))
        ax.text(1.5, 1.0, "fim do jogo", transform=ax.get_xaxis_transform(),
                color=TEXT_2, fontsize=9, va="top")
        ax.set_title(title, loc="left")
        ax.set_xlabel("Minutos em relação ao fim do jogo")
        ax.set_ylim(bottom=0)
    axes[0].set_ylabel("Passageiros à espera de carro")

    level = int(round(100 * (1 - alpha)))
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=len(labels), fontsize=9)
    fig.suptitle(f"Pessoas à espera ao longo do tempo (média de "
                 f"{series[next(iter(series))]['seed'].nunique()} replicações, banda = IC {level}%)",
                 x=0.01, ha="left", fontsize=11, color=TEXT)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def plot_kpis(runs: dict[str, pd.DataFrame], path: Path, alpha: float = 0.05) -> Path:
    """Barras com IC: desistências (%) e espera média (min), por zona.

    Dois painéis (um por unidade) em vez de dois eixos no mesmo gráfico.
    """
    panels = [
        ("Desistências (%)", [("pct_abandoned_event", "Evento"), ("pct_abandoned_city", "Cidade")], "{:.1f}%"),
        ("Espera média até à recolha (min)", [("wait_mean_event_min", "Evento"),
                                              ("wait_mean_city_min", "Cidade")], "{:.1f}"),
    ]
    k = len(runs)
    width = 0.8 / k
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))

    for ax, (title, cols, fmt) in zip(axes, panels):
        x = np.arange(len(cols))
        for i, (exp, df) in enumerate(runs.items()):
            stats = [mean_ci(kpi_values(df, c), alpha) for c, _ in cols]
            means = np.array([s["mean"] for s in stats], dtype=float)
            half = np.array([s["half_width"] for s in stats], dtype=float)
            pos = x - 0.4 + width * (i + 0.5)
            ok = ~np.isnan(means)
            ax.bar(pos[ok], means[ok], width * 0.92, color=SERIES_COLORS[i], label=exp,
                   edgecolor=SURFACE, linewidth=1)
            ax.errorbar(pos[ok], means[ok], yerr=np.nan_to_num(half[ok]), fmt="none",
                        ecolor=TEXT, elinewidth=1.2, capsize=4)
            for p, m, h, valid in zip(pos, means, np.nan_to_num(half), ok):
                if valid:
                    ax.text(p, m + h, fmt.format(m), ha="center", va="bottom",
                            fontsize=9, color=TEXT)
                else:   # sem dados (ex.: espera do evento num dia sem evento)
                    ax.text(p, 0, "n/a", ha="center", va="bottom", fontsize=9, color=TEXT_2)
        ax.set_xticks(x, [lab for _, lab in cols])
        ax.set_xlim(-0.5, len(cols) - 0.5)
        ax.set_title(title, loc="left")
        ax.grid(axis="x", visible=False)
        ax.margins(y=0.15)

    level = int(round(100 * (1 - alpha)))
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=len(labels), fontsize=9)
    fig.suptitle(f"KPIs por zona (média ± IC {level}%)", x=0.01, ha="left", fontsize=11, color=TEXT)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


# ------------------------------------------------------------------ CLI

def make_all(names: list[str], labels: list[str] | None = None,
             results_dir: Path | str = RESULTS_DIR, out_dir: Path | str = FIGURES_DIR) -> list[Path]:
    """Gera os gráficos e a tabela para as experiências indicadas."""
    if not 1 <= len(names) <= len(SERIES_COLORS):
        raise ValueError(f"Entre 1 e {len(SERIES_COLORS)} experiências (recebi {len(names)}).")
    labels = labels or names
    if len(labels) != len(names):
        raise ValueError("--labels tem de ter um rótulo por experiência.")

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    runs, series = {}, {}
    for name, label in zip(names, labels):
        runs[label], series[label] = load(name, results_dir)

    tag = "_vs_".join(names)
    table = kpi_table(runs)
    table.to_csv(out_dir / f"kpis_{tag}.csv")
    (out_dir / f"kpis_{tag}.md").write_text(_markdown(table))
    return [
        plot_waiting(series, out_dir / f"waiting_{tag}.png"),
        plot_kpis(runs, out_dir / f"kpis_{tag}.png"),
        out_dir / f"kpis_{tag}.csv",
        out_dir / f"kpis_{tag}.md",
    ]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Gráficos e tabela de KPIs para o relatório.")
    parser.add_argument("names", nargs="+", help="nomes das experiências (ex.: e0_normal_day e1_baseline)")
    parser.add_argument("--labels", nargs="+", help="rótulos para a legenda (um por experiência)")
    parser.add_argument("--results", default=str(RESULTS_DIR))
    parser.add_argument("--out", default=str(FIGURES_DIR))
    args = parser.parse_args(argv)
    for path in make_all(args.names, args.labels, args.results, args.out):
        print(f"  → {path}")


if __name__ == "__main__":
    main()
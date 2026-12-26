"""Gráfico principal do trade-off do reposicionamento (Fase 3: E1, E4 e E3).

Compara o efeito do limite máximo `X%` da frota no reposicionamento preventivo
(`0%` = E1 baseline, `10%..50%` = E4, `Sem limite` = E3), usando como referência
o dia normal sem evento (`E0`) para o teto do critério de otimização (+2 p.p.
nas desistências da cidade).

Gera, em report/figures/:
    tradeoff_e4_relocation.png  painel 2×2 (desistências, diferença emparelhada
                                face a E1, espera média e km vazios, com IC 95%)
    tradeoff_e4_relocation.csv  tabela resumo por limite X
    tradeoff_e4_relocation.md   tabela resumo em Markdown para o relatório

Uso (a partir da raiz do repositório):
    python -m experiments.tradeoff_plot
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis.plots import FIGURES_DIR, GRID, RESULTS_DIR, SURFACE, TEXT, TEXT_2
from analysis.stats import mean_ci, paired_diff

# Cores consistentes com viz/app.py e analysis/plots.py (validadas para daltonismo)
EVENT_COLOR = "#eb6834"
CITY_COLOR = "#2a78d6"
OPTIMUM_COLOR = "#1baf7a"
EMPTY_KM_COLOR = "#eda100"

CRITERION_DELTA_PP = 2.0

# (nome do cenário, rótulo no eixo X, posição no eixo X)
# 0%..50% em escala linear (0..5); E3 (sem limite) separado à direita (6.35)
SWEEP_SPECS: list[tuple[str, str, float]] = [
    ("e1_baseline", "0%\n(E1)", 0.0),
    ("e4_relocation_cap10", "10%", 1.0),
    ("e4_relocation_cap20", "20%", 2.0),
    ("e4_relocation_cap30", "30%", 3.0),
    ("e4_relocation_cap40", "40%", 4.0),
    ("e4_relocation_cap50", "50%", 5.0),
    ("e3_relocation", "Sem lim.\n(E3)", 6.35),
]


# ------------------------------------------------------------ dados e tabela

def load_sweep(results_dir: Path | str = RESULTS_DIR) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Carrega E0 e todas as variantes do varrimento do reposicionamento."""
    results_dir = Path(results_dir)
    e0 = pd.read_csv(results_dir / "e0_normal_day.csv")
    runs = {name: pd.read_csv(results_dir / f"{name}.csv") for name, _, _ in SWEEP_SPECS}
    return e0, runs


def _fmt_ci(stats: dict, decimals: int = 2) -> str:
    return (
        f"{stats['mean']:.{decimals}f} "
        f"[{stats['ci_low']:.{decimals}f}; {stats['ci_high']:.{decimals}f}]"
    )


def _fmt_diff(diff_stats: dict, decimals: int = 2) -> str:
    sig = "*" if diff_stats["significant"] else "n.s."
    return (
        f"{diff_stats['diff']:+.{decimals}f} "
        f"[{diff_stats['ci_low']:+.{decimals}f}; {diff_stats['ci_high']:+.{decimals}f}] ({sig})"
    )


def build_tradeoff_table(
    e0: pd.DataFrame, runs: dict[str, pd.DataFrame], alpha: float = 0.05
) -> pd.DataFrame:
    """Constrói a tabela resumo (média [IC 95%] e diferenças emparelhadas face a E1)."""
    e1 = runs["e1_baseline"]
    ceiling = mean_ci(e0["pct_abandoned_city"], alpha)["mean"] + CRITERION_DELTA_PP

    rows = []
    for name, label, _ in SWEEP_SPECS:
        df = runs[name]
        clean_label = label.replace("\n", " ")
        ev_ab = mean_ci(df["pct_abandoned_event"], alpha)
        ci_ab = mean_ci(df["pct_abandoned_city"], alpha)
        ev_w = mean_ci(df["wait_mean_event_min"], alpha)
        ci_w = mean_ci(df["wait_mean_city_min"], alpha)
        km_e = mean_ci(df["km_empty"], alpha)

        if name == "e1_baseline":
            d_ev, d_ci = "–", "–"
        else:
            d_ev = _fmt_diff(paired_diff(e1, df, "pct_abandoned_event", alpha))
            d_ci = _fmt_diff(paired_diff(e1, df, "pct_abandoned_city", alpha))

        rows.append({
            "Limite X": clean_label,
            "Desist. evento (%)": _fmt_ci(ev_ab),
            "Dif. evento vs. E1 (p.p.)": d_ev,
            "Desist. cidade (%)": _fmt_ci(ci_ab),
            "Dif. cidade vs. E1 (p.p.)": d_ci,
            "Espera evento (min)": _fmt_ci(ev_w),
            "Espera cidade (min)": _fmt_ci(ci_w),
            "Km vazios (km)": _fmt_ci(km_e, decimals=0),
            "Cumpre critério (≤ E0+2 p.p.)": "Sim" if ci_ab["mean"] <= ceiling else "Não",
        })
    return pd.DataFrame(rows).set_index("Limite X")


def _to_markdown(table: pd.DataFrame) -> str:
    cols = [table.index.name or ""] + list(table.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for idx, row in table.iterrows():
        lines.append("| " + " | ".join([str(idx)] + [str(v) for v in row]) + " |")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------- gráfico 2×2

def _extract_curve(runs: dict[str, pd.DataFrame], kpi: str, alpha: float = 0.05):
    xs = np.array([x for _, _, x in SWEEP_SPECS], dtype=float)
    stats = [mean_ci(runs[name][kpi], alpha) for name, _, _ in SWEEP_SPECS]
    means = np.array([s["mean"] for s in stats], dtype=float)
    halfs = np.array([s["half_width"] for s in stats], dtype=float)
    return xs, means, halfs


def _extract_diff_curve(runs: dict[str, pd.DataFrame], kpi: str, alpha: float = 0.05):
    e1 = runs["e1_baseline"]
    xs = np.array([x for _, _, x in SWEEP_SPECS], dtype=float)
    means, halfs = [0.0], [0.0]
    for name, _, _ in SWEEP_SPECS[1:]:
        d = paired_diff(e1, runs[name], kpi, alpha)
        means.append(d["diff"])
        halfs.append((d["ci_high"] - d["ci_low"]) / 2.0)
    return xs, np.array(means, dtype=float), np.array(halfs, dtype=float)


def _plot_curve_with_break(ax, xs, means, halfs, color: str, label: str, marker: str = "o") -> None:
    """Desenha linha contínua em 0%..50% e tracejada na transição para 'Sem limite (E3)'."""
    # Parte contínua: 0%..50% (índices 0..5)
    ax.fill_between(
        xs[:6], means[:6] - halfs[:6], means[:6] + halfs[:6],
        color=color, alpha=0.16, linewidth=0,
    )
    ax.plot(xs[:6], means[:6], color=color, lw=2.0, marker=marker, ms=5.5, label=label, zorder=3)
    # Ligação tracejada até E3 (sem limite) + barra de erro em E3
    ax.plot(xs[5:], means[5:], color=color, lw=1.5, ls=(0, (3, 3)), zorder=2)
    ax.errorbar(
        xs[6:], means[6:], yerr=halfs[6:], fmt=marker, ms=6.0,
        color=color, ecolor=color, elinewidth=1.4, capsize=3.5, zorder=3,
    )


def _style_axis(ax, xs, labels, divider_x: float = 5.68) -> None:
    ax.axvline(divider_x, color=GRID, lw=1.1, ls="--", zorder=1)
    ax.set_xticks(xs, labels)
    ax.set_xlim(-0.4, xs[-1] + 0.45)
    ax.grid(axis="x", visible=False)


def plot_tradeoff(
    e0: pd.DataFrame,
    runs: dict[str, pd.DataFrame],
    path: Path,
    alpha: float = 0.05,
) -> Path:
    """Desenha o painel 2×2 do trade-off do reposicionamento e grava em `path`."""
    xs = np.array([x for _, _, x in SWEEP_SPECS], dtype=float)
    xlabels = [lab for _, lab, _ in SWEEP_SPECS]
    e0_city_ab = mean_ci(e0["pct_abandoned_city"], alpha)["mean"]
    ceiling = e0_city_ab + CRITERION_DELTA_PP

    # Melhor X em E4 que minimiza desistências no evento
    e4_specs = SWEEP_SPECS[1:6]
    best_idx = 1 + int(np.argmin([runs[n]["pct_abandoned_event"].mean() for n, _, _ in e4_specs]))
    best_x = xs[best_idx]

    fig, axes = plt.subplots(2, 2, figsize=(11.0, 7.4))
    ax_ab, ax_dab = axes[0]
    ax_wait, ax_km = axes[1]

    # (a) Nível absoluto das desistências + linha do critério (E0 + 2 p.p.)
    _, ev_ab, ev_ab_h = _extract_curve(runs, "pct_abandoned_event", alpha)
    _, ci_ab, ci_ab_h = _extract_curve(runs, "pct_abandoned_city", alpha)
    _plot_curve_with_break(ax_ab, xs, ev_ab, ev_ab_h, EVENT_COLOR, "Evento (estádio)", "o")
    _plot_curve_with_break(ax_ab, xs, ci_ab, ci_ab_h, CITY_COLOR, "Resto da cidade", "s")
    ax_ab.axhline(ceiling, color=OPTIMUM_COLOR, lw=1.4, ls=(0, (5, 3)),
                  label=f"Teto cidade (E0 + 2 p.p. = {ceiling:.1f}%)")
    ax_ab.axvline(best_x, color=OPTIMUM_COLOR, lw=1.0, alpha=0.45, ls=":")
    ax_ab.set_ylim(0, max(ev_ab + ev_ab_h) * 1.14)
    ax_ab.set_ylabel("Desistências (%)")
    ax_ab.set_title("(a) Desistências por zona vs. critério de otimização", loc="left", fontweight="bold")
    ax_ab.legend(loc="center right", fontsize=8.5)
    _style_axis(ax_ab, xs, xlabels)

    # (b) Diferença emparelhada face a E1 (mostra com nitidez a curva em U!)
    _, d_ev, d_ev_h = _extract_diff_curve(runs, "pct_abandoned_event", alpha)
    _, d_ci, d_ci_h = _extract_diff_curve(runs, "pct_abandoned_city", alpha)
    ax_dab.axhline(0, color=TEXT_2, lw=1.0, ls=(0, (4, 3)))
    _plot_curve_with_break(ax_dab, xs, d_ev, d_ev_h, EVENT_COLOR, "Evento − E1", "o")
    _plot_curve_with_break(ax_dab, xs, d_ci, d_ci_h, CITY_COLOR, "Cidade − E1", "s")
    ax_dab.axvline(best_x, color=OPTIMUM_COLOR, lw=1.1, alpha=0.55, ls=":")
    ax_dab.scatter([best_x], [d_ev[best_idx]], s=95, facecolors="none",
                   edgecolors=OPTIMUM_COLOR, linewidths=2.0, zorder=5)
    y_min = float(min(np.min(d_ev - d_ev_h), np.min(d_ci - d_ci_h)))
    y_max = float(max(np.max(d_ev + d_ev_h), np.max(d_ci + d_ci_h)))
    ax_dab.set_ylim(y_min - 0.75, y_max + 0.45)
    ax_dab.annotate(
        f"Ótimo X = 20% ({d_ev[best_idx]:+.2f} p.p.)",
        xy=(best_x, d_ev[best_idx] - 0.06),
        xytext=(best_x, y_min - 0.52),
        ha="center",
        fontsize=8.5,
        fontweight="bold",
        color=OPTIMUM_COLOR,
        arrowprops=dict(arrowstyle="->", color=OPTIMUM_COLOR, lw=1.1),
    )
    ax_dab.set_ylabel("Diferença face a E1 (p.p.)")
    ax_dab.set_title("(b) Efeito emparelhado nas desistências (E4/E3 − E1)", loc="left", fontweight="bold")
    ax_dab.legend(loc="upper left", fontsize=8.5)
    _style_axis(ax_dab, xs, xlabels)

    # (c) Tempo médio de espera até à recolha por zona
    _, ev_w, ev_w_h = _extract_curve(runs, "wait_mean_event_min", alpha)
    _, ci_w, ci_w_h = _extract_curve(runs, "wait_mean_city_min", alpha)
    _plot_curve_with_break(ax_wait, xs, ev_w, ev_w_h, EVENT_COLOR, "Evento (estádio)", "o")
    _plot_curve_with_break(ax_wait, xs, ci_w, ci_w_h, CITY_COLOR, "Resto da cidade", "s")
    ax_wait.axvline(best_x, color=OPTIMUM_COLOR, lw=1.0, alpha=0.45, ls=":")
    ax_wait.set_xlabel("Limite máximo da frota a reposicionar (X%)")
    ax_wait.set_ylabel("Espera média até recolha (min)")
    ax_wait.set_title("(c) Tempo médio de espera por zona", loc="left", fontweight="bold")
    ax_wait.legend(loc="center right", fontsize=8.5)
    ax_wait.margins(y=0.15)
    _style_axis(ax_wait, xs, xlabels)

    # (d) Quilómetros vazios totais (custo operacional do reposicionamento)
    _, km_e, km_e_h = _extract_curve(runs, "km_empty", alpha)
    e0_km = mean_ci(e0["km_empty"], alpha)["mean"]
    _plot_curve_with_break(ax_km, xs, km_e, km_e_h, EMPTY_KM_COLOR, "Com evento (E1/E4/E3)", "D")
    ax_km.axhline(e0_km, color=TEXT_2, lw=1.1, ls=(0, (4, 3)),
                  label=f"Dia normal E0 ({e0_km:.0f} km)")
    ax_km.axvline(best_x, color=OPTIMUM_COLOR, lw=1.0, alpha=0.45, ls=":")
    ax_km.set_xlabel("Limite máximo da frota a reposicionar (X%)")
    ax_km.set_ylabel("Quilómetros vazios (km)")
    ax_km.set_title("(d) Custo em quilómetros vazios (recolhas + reposic.)", loc="left", fontweight="bold")
    ax_km.legend(loc="center right", fontsize=8.5)
    ax_km.set_ylim(0, max(km_e + km_e_h) * 1.12)
    _style_axis(ax_km, xs, xlabels)

    n_reps = runs["e1_baseline"]["seed"].nunique()
    level = int(round(100 * (1 - alpha)))
    fig.suptitle(
        f"Fase 3 – Trade-off do reposicionamento preventivo por limite X% "
        f"({n_reps} replicações CRN, banda = IC {level}%)",
        x=0.01, ha="left", fontsize=11.5, fontweight="bold", color=TEXT,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def make_tradeoff(
    results_dir: Path | str = RESULTS_DIR,
    out_dir: Path | str = FIGURES_DIR,
    alpha: float = 0.05,
) -> list[Path]:
    """Gera o gráfico e as tabelas (.csv e .md) do trade-off de E4/E3."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    e0, runs = load_sweep(results_dir)

    table = build_tradeoff_table(e0, runs, alpha)
    csv_path = out_dir / "tradeoff_e4_relocation.csv"
    md_path = out_dir / "tradeoff_e4_relocation.md"
    png_path = out_dir / "tradeoff_e4_relocation.png"

    table.to_csv(csv_path, encoding="utf-8")
    md_path.write_text(_to_markdown(table), encoding="utf-8")
    plot_tradeoff(e0, runs, png_path, alpha)
    return [png_path, csv_path, md_path]


# ------------------------------------------------------------------ CLI

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Gera o gráfico principal do trade-off do reposicionamento (E1, E4 e E3)."
    )
    parser.add_argument("--results", default=str(RESULTS_DIR), help="pasta dos CSVs das experiências")
    parser.add_argument("--out", default=str(FIGURES_DIR), help="pasta de saída das figuras e tabelas")
    parser.add_argument("--alpha", type=float, default=0.05)
    args = parser.parse_args(argv)

    for p in make_tradeoff(args.results, args.out, args.alpha):
        print(f"  -> {p}")


if __name__ == "__main__":
    main()

"""Análise de sensibilidade da Fase 4 (frota, paciência e antecedência).

Estuda a robustez da política recomendada `E4b` (matching em lote a cada 30 s +
reposicionamento preventivo até 20% da frota) face ao baseline `E1` (matching
imediato, sem reposicionamento) ao variar três parâmetros críticos:
    1. Tamanho da frota:       n_vehicles in {120, 150, 180, 210, 250}
    2. Paciência média:        patience_mean_min in {5, 10, 15, 20} min
    3. Antecedência (lead):    lead_min in {5, 10, 15, 25, 35} min (em E4b)

Os CSVs intermédios ficam em `experiments/results/sensitivity/` (ignorados pelo
git, sem poluir `config/scenarios/`). Quando o ponto nominal (`150` carros,
`10 min` de paciência, `15 min` de antecedência) já existe em `experiments/results/`,
é reutilizado diretamente.

Gera, em `report/figures/`:
    sensitivity_phase4.png  painel 3×2 com IC 95%
    sensitivity_phase4.csv  tabela resumo completa
    sensitivity_phase4.md   tabela resumo em Markdown

Uso (a partir da raiz do repositório):
    python -m experiments.sensitivity
    python -m experiments.sensitivity --plot-only
"""

from __future__ import annotations

import argparse
import copy
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis.plots import FIGURES_DIR, GRID, RESULTS_DIR, SURFACE, TEXT, TEXT_2
from analysis.stats import mean_ci, paired_diff

FLEET_VALUES = [120, 150, 180, 210, 250]
PATIENCE_VALUES = [5, 10, 15, 20]
LEAD_VALUES = [5, 10, 15, 25, 35]

BASELINE_COLOR = "#52514e"
POLICY_EVENT_COLOR = "#eb6834"
POLICY_CITY_COLOR = "#2a78d6"
CRITERION_COLOR = "#1baf7a"
EMPTY_KM_COLOR = "#eda100"

CRITERION_DELTA_PP = 2.0


# ------------------------------------------------ configuração das variantes

def _policy_overrides(mode: str, lead_min: int = 15) -> dict:
    if mode == "e0":
        return {
            "demand": {"event": {"enabled": False}},
            "policy": {"matching": "immediate", "relocation": {"enabled": False}},
        }
    if mode == "e1":
        return {
            "demand": {"event": {"enabled": True}},
            "policy": {"matching": "immediate", "relocation": {"enabled": False}},
        }
    if mode == "e4b":
        return {
            "demand": {"event": {"enabled": True}},
            "policy": {
                "matching": "batch",
                "batch_window_ticks": 1,
                "relocation": {"enabled": True, "cap_pct": 20, "lead_min": lead_min},
            },
        }
    raise ValueError(f"Modo desconhecido: {mode!r}")


def _nominal_csv(tag: str, results_dir: Path) -> Path | None:
    """Reutiliza CSV nominal já corrido em experiments/results/, se existir."""
    mapping = {
        "fleet_150_e0": "e0_normal_day.csv",
        "fleet_150_e1": "e1_baseline.csv",
        "fleet_150_e4b": "e4b_batch30s_reloc20.csv",
        "patience_10_e1": "e1_baseline.csv",
        "patience_10_e4b": "e4b_batch30s_reloc20.csv",
        "lead_15_e4b": "e4b_batch30s_reloc20.csv",
    }
    fname = mapping.get(tag)
    if fname and (results_dir / fname).exists():
        return results_dir / fname
    return None


def _load_or_run(
    tag: str,
    params: dict,
    reps: int,
    results_dir: Path,
    sens_dir: Path,
    rerun: bool = False,
) -> pd.DataFrame:
    if not rerun:
        nom = _nominal_csv(tag, results_dir)
        if nom is not None:
            return pd.read_csv(nom)
        target = sens_dir / f"{tag}.csv"
        if target.exists():
            return pd.read_csv(target)

    from experiments.run import run_experiment

    return run_experiment(tag, params, reps=reps, out_dir=sens_dir)


def run_all_sweeps(
    results_dir: Path | str = RESULTS_DIR,
    reps: int | None = None,
    rerun: bool = False,
    plot_only: bool = False,
) -> dict[str, dict]:
    """Carrega (ou corre) os 3 varrimentos de sensibilidade."""
    results_dir = Path(results_dir)
    sens_dir = results_dir / "sensitivity"
    sens_dir.mkdir(parents=True, exist_ok=True)

    base_params = None
    if not plot_only:
        from experiments.run import deep_merge
        from rideshare_sim.model import load_params

        base_params = load_params()
        reps = reps if reps is not None else int(base_params["replications"])

    def get_df(tag: str, overrides: dict) -> pd.DataFrame:
        if plot_only:
            nom = _nominal_csv(tag, results_dir)
            if nom is not None:
                return pd.read_csv(nom)
            return pd.read_csv(sens_dir / f"{tag}.csv")
        from experiments.run import deep_merge

        p = deep_merge(copy.deepcopy(base_params), overrides)
        return _load_or_run(tag, p, reps, results_dir, sens_dir, rerun=rerun)

    # 1. Frota
    fleet_data: dict[int, dict[str, pd.DataFrame]] = {}
    for n_veh in FLEET_VALUES:
        fleet_data[n_veh] = {}
        for mode in ("e0", "e1", "e4b"):
            ov = _policy_overrides(mode)
            ov["supply"] = {"n_vehicles": n_veh}
            fleet_data[n_veh][mode] = get_df(f"fleet_{n_veh}_{mode}", ov)

    # 2. Paciência
    patience_data: dict[int, dict[str, pd.DataFrame]] = {}
    for pat in PATIENCE_VALUES:
        patience_data[pat] = {}
        for mode in ("e1", "e4b"):
            ov = _policy_overrides(mode)
            ov["demand"]["patience_mean_min"] = pat
            patience_data[pat][mode] = get_df(f"patience_{pat}_{mode}", ov)

    # 3. Antecedência (lead_min) + referência E2b (sem reposicionamento)
    lead_data: dict[int, pd.DataFrame] = {}
    for lead in LEAD_VALUES:
        ov = _policy_overrides("e4b", lead_min=lead)
        lead_data[lead] = get_df(f"lead_{lead}_e4b", ov)
    e2b_ref = pd.read_csv(results_dir / "e2b_batch_30s.csv")

    return {"fleet": fleet_data, "patience": patience_data, "lead": lead_data, "e2b": e2b_ref}


# ------------------------------------------------------------ tabela

def _fmt_ci(stats: dict, decimals: int = 2) -> str:
    return (
        f"{stats['mean']:.{decimals}f} "
        f"[{stats['ci_low']:.{decimals}f}; {stats['ci_high']:.{decimals}f}]"
    )


def build_sensitivity_table(sweeps: dict, alpha: float = 0.05) -> pd.DataFrame:
    """Tabela consolidada dos 3 varrimentos de sensibilidade."""
    rows = []

    for n_veh, modes in sweeps["fleet"].items():
        e0_ab = mean_ci(modes["e0"]["pct_abandoned_city"], alpha)["mean"]
        ceiling = e0_ab + CRITERION_DELTA_PP
        e1_ev = mean_ci(modes["e1"]["pct_abandoned_event"], alpha)
        e1_ci = mean_ci(modes["e1"]["pct_abandoned_city"], alpha)
        p_ev = mean_ci(modes["e4b"]["pct_abandoned_event"], alpha)
        p_ci = mean_ci(modes["e4b"]["pct_abandoned_city"], alpha)
        p_tot = mean_ci(modes["e4b"]["pct_abandoned"], alpha)
        rows.append({
            "Fator": "Frota (n_vehicles)",
            "Valor": f"{n_veh} carros",
            "E1 Evento (%)": _fmt_ci(e1_ev),
            "E1 Cidade (%)": _fmt_ci(e1_ci),
            "E4b Evento (%)": _fmt_ci(p_ev),
            "E4b Cidade (%)": _fmt_ci(p_ci),
            "E4b Total (%)": _fmt_ci(p_tot),
            "Cumpre cidade <= E0+2 p.p.": "Sim" if p_ci["ci_high"] <= ceiling else (
                "Média <= teto" if p_ci["mean"] <= ceiling else "Não"
            ),
        })

    for pat, modes in sweeps["patience"].items():
        e1_ev = mean_ci(modes["e1"]["pct_abandoned_event"], alpha)
        e1_ci = mean_ci(modes["e1"]["pct_abandoned_city"], alpha)
        p_ev = mean_ci(modes["e4b"]["pct_abandoned_event"], alpha)
        p_ci = mean_ci(modes["e4b"]["pct_abandoned_city"], alpha)
        p_tot = mean_ci(modes["e4b"]["pct_abandoned"], alpha)
        rows.append({
            "Fator": "Paciência média",
            "Valor": f"{pat} min",
            "E1 Evento (%)": _fmt_ci(e1_ev),
            "E1 Cidade (%)": _fmt_ci(e1_ci),
            "E4b Evento (%)": _fmt_ci(p_ev),
            "E4b Cidade (%)": _fmt_ci(p_ci),
            "E4b Total (%)": _fmt_ci(p_tot),
            "Cumpre cidade <= E0+2 p.p.": "Sim" if p_ci["ci_high"] <= 2.0 else (
                "Média <= teto" if p_ci["mean"] <= 2.0 else "Não"
            ),
        })

    e2b = sweeps["e2b"]
    for lead, df in sweeps["lead"].items():
        p_ev = mean_ci(df["pct_abandoned_event"], alpha)
        p_ci = mean_ci(df["pct_abandoned_city"], alpha)
        p_tot = mean_ci(df["pct_abandoned"], alpha)
        d_ev = paired_diff(e2b, df, "pct_abandoned_event", alpha)
        km_e = mean_ci(df["km_empty"], alpha)
        rows.append({
            "Fator": "Antecedência (lead_min)",
            "Valor": f"{lead} min (ΔEv vs E2b: {d_ev['diff']:+.2f} p.p., Km vazios: {km_e['mean']:.0f})",
            "E1 Evento (%)": "–",
            "E1 Cidade (%)": "–",
            "E4b Evento (%)": _fmt_ci(p_ev),
            "E4b Cidade (%)": _fmt_ci(p_ci),
            "E4b Total (%)": _fmt_ci(p_tot),
            "Cumpre cidade <= E0+2 p.p.": "Sim" if p_ci["ci_high"] <= 2.0 else (
                "Média <= teto" if p_ci["mean"] <= 2.0 else "Não"
            ),
        })

    return pd.DataFrame(rows)


def _to_markdown(table: pd.DataFrame) -> str:
    cols = list(table.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, row in table.iterrows():
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------- gráfico 3×2

def _band_line(ax, xs, dfs: list[pd.DataFrame], kpi: str, color: str, label: str,
               marker: str = "o", ls: str = "-", alpha: float = 0.05) -> np.ndarray:
    xs_arr = np.asarray(xs, dtype=float)
    stats = [mean_ci(d[kpi], alpha) for d in dfs]
    means = np.array([s["mean"] for s in stats], dtype=float)
    halfs = np.array([s["half_width"] for s in stats], dtype=float)
    ax.fill_between(xs_arr, means - halfs, means + halfs, color=color, alpha=0.16, lw=0)
    ax.plot(xs_arr, means, color=color, lw=2.0, ls=ls, marker=marker, ms=5.5, label=label, zorder=3)
    return means


def plot_sensitivity(sweeps: dict, path: Path, alpha: float = 0.05) -> Path:
    """Desenha o painel 3×2 da análise de sensibilidade e grava em `path`."""
    fig, axes = plt.subplots(3, 2, figsize=(11.2, 10.4))

    # --- Linha 1: Tamanho da frota ---
    ax_f_ev, ax_f_ci = axes[0]
    f_xs = FLEET_VALUES
    f_e1 = [sweeps["fleet"][n]["e1"] for n in f_xs]
    f_e4b = [sweeps["fleet"][n]["e4b"] for n in f_xs]
    f_ceil = [
        mean_ci(sweeps["fleet"][n]["e0"]["pct_abandoned_city"], alpha)["mean"] + CRITERION_DELTA_PP
        for n in f_xs
    ]

    _band_line(ax_f_ev, f_xs, f_e1, "pct_abandoned_event", BASELINE_COLOR, "E1 Baseline (imediato)", "o", "--", alpha)
    _band_line(ax_f_ev, f_xs, f_e4b, "pct_abandoned_event", POLICY_EVENT_COLOR, "E4b (Lote 30 s + Reposic. 20%)", "o", "-", alpha)
    ax_f_ev.axvline(150, color=TEXT_2, lw=0.9, ls=":", alpha=0.6)
    ax_f_ev.set_title("(a) Frota vs. desistências na zona do evento", loc="left", fontweight="bold")
    ax_f_ev.set_xlabel("Tamanho da frota (veículos)")
    ax_f_ev.set_ylabel("Desistências evento (%)")
    ax_f_ev.set_xticks(f_xs)
    ax_f_ev.legend(loc="upper right", fontsize=8.5)

    _band_line(ax_f_ci, f_xs, f_e1, "pct_abandoned_city", BASELINE_COLOR, "E1 Baseline (imediato)", "s", "--", alpha)
    _band_line(ax_f_ci, f_xs, f_e4b, "pct_abandoned_city", POLICY_CITY_COLOR, "E4b (Lote 30 s + Reposic. 20%)", "s", "-", alpha)
    ax_f_ci.plot(f_xs, f_ceil, color=CRITERION_COLOR, lw=1.5, ls=(0, (5, 3)),
                 label="Teto critério (E0 + 2 p.p.)")
    ax_f_ci.axvline(150, color=TEXT_2, lw=0.9, ls=":", alpha=0.6)
    ax_f_ci.set_title("(b) Frota vs. desistências no resto da cidade", loc="left", fontweight="bold")
    ax_f_ci.set_xlabel("Tamanho da frota (veículos)")
    ax_f_ci.set_ylabel("Desistências cidade (%)")
    ax_f_ci.set_xticks(f_xs)
    ax_f_ci.legend(loc="upper right", fontsize=8.5)

    # --- Linha 2: Paciência média ---
    ax_p_ev, ax_p_ci = axes[1]
    p_xs = PATIENCE_VALUES
    p_e1 = [sweeps["patience"][p]["e1"] for p in p_xs]
    p_e4b = [sweeps["patience"][p]["e4b"] for p in p_xs]

    _band_line(ax_p_ev, p_xs, p_e1, "pct_abandoned_event", BASELINE_COLOR, "E1 Baseline — Evento", "o", "--", alpha)
    _band_line(ax_p_ev, p_xs, p_e4b, "pct_abandoned_event", POLICY_EVENT_COLOR, "E4b Combinada — Evento", "o", "-", alpha)
    _band_line(ax_p_ev, p_xs, p_e1, "pct_abandoned", "#9a9992", "E1 Baseline — Total sistema", "^", ":", alpha)
    _band_line(ax_p_ev, p_xs, p_e4b, "pct_abandoned", CRITERION_COLOR, "E4b Combinada — Total sistema", "^", "-", alpha)
    ax_p_ev.axvline(10, color=TEXT_2, lw=0.9, ls=":", alpha=0.6)
    ax_p_ev.set_title("(c) Paciência média vs. desistências (evento e total)", loc="left", fontweight="bold")
    ax_p_ev.set_xlabel("Paciência média dos passageiros (min)")
    ax_p_ev.set_ylabel("Desistências (%)")
    ax_p_ev.set_xticks(p_xs)
    ax_p_ev.legend(loc="center left", bbox_to_anchor=(0.02, 0.43), fontsize=7.8)

    _band_line(ax_p_ci, p_xs, p_e1, "pct_abandoned_city", BASELINE_COLOR, "E1 Baseline (imediato)", "s", "--", alpha)
    _band_line(ax_p_ci, p_xs, p_e4b, "pct_abandoned_city", POLICY_CITY_COLOR, "E4b (Lote 30 s + Reposic. 20%)", "s", "-", alpha)
    ax_p_ci.axhline(CRITERION_DELTA_PP, color=CRITERION_COLOR, lw=1.4, ls=(0, (5, 3)), label="Referência 2,0%")
    ax_p_ci.axvline(10, color=TEXT_2, lw=0.9, ls=":", alpha=0.6)
    ax_p_ci.set_title("(d) Paciência média vs. desistências no resto da cidade", loc="left", fontweight="bold")
    ax_p_ci.set_xlabel("Paciência média dos passageiros (min)")
    ax_p_ci.set_ylabel("Desistências cidade (%)")
    ax_p_ci.set_xticks(p_xs)
    ax_p_ci.legend(loc="center right", fontsize=8.5)

    # --- Linha 3: Antecedência do reposicionamento (lead_min) ---
    ax_l_ev, ax_l_km = axes[2]
    l_xs = np.array(LEAD_VALUES, dtype=float)
    l_dfs = [sweeps["lead"][l] for l in LEAD_VALUES]
    e2b = sweeps["e2b"]

    diffs = [paired_diff(e2b, d, "pct_abandoned_event", alpha) for d in l_dfs]
    d_means = np.array([d["diff"] for d in diffs], dtype=float)
    d_halfs = np.array([(d["ci_high"] - d["ci_low"]) / 2.0 for d in diffs], dtype=float)
    ax_l_ev.axhline(0, color=TEXT_2, lw=1.0, ls=(0, (4, 3)), label="Sem reposic. (E2b)")
    ax_l_ev.fill_between(l_xs, d_means - d_halfs, d_means + d_halfs, color=POLICY_EVENT_COLOR, alpha=0.18, lw=0)
    ax_l_ev.plot(l_xs, d_means, color=POLICY_EVENT_COLOR, lw=2.0, marker="o", ms=5.5,
                 label="E4b − E2b (evento)", zorder=3)
    ax_l_ev.axvline(15, color=TEXT_2, lw=0.9, ls=":", alpha=0.6)
    ax_l_ev.set_title("(e) Antecedência (lead_min) vs. ganho no evento face a E2b", loc="left", fontweight="bold")
    ax_l_ev.set_xlabel("Antecedência do reposicionamento antes do fim do jogo (min)")
    ax_l_ev.set_ylabel("Δ Desistências evento (p.p.)")
    ax_l_ev.set_xticks(LEAD_VALUES)
    ax_l_ev.legend(loc="lower right", fontsize=8.5)
    ax_l_ev.margins(y=0.18)

    _band_line(ax_l_km, LEAD_VALUES, l_dfs, "km_empty", EMPTY_KM_COLOR, "E4b (Lote 30 s + Reposic. 20%)", "D", "-", alpha)
    e2b_km = mean_ci(e2b["km_empty"], alpha)["mean"]
    ax_l_km.axhline(e2b_km, color=TEXT_2, lw=1.1, ls=(0, (4, 3)), label=f"Sem reposic. E2b ({e2b_km:.0f} km)")
    ax_l_km.axvline(15, color=TEXT_2, lw=0.9, ls=":", alpha=0.6)
    ax_l_km.set_title("(f) Antecedência (lead_min) vs. quilómetros vazios", loc="left", fontweight="bold")
    ax_l_km.set_xlabel("Antecedência do reposicionamento antes do fim do jogo (min)")
    ax_l_km.set_ylabel("Quilómetros vazios (km)")
    ax_l_km.set_xticks(LEAD_VALUES)
    ax_l_km.legend(loc="upper left", fontsize=8.5)
    ax_l_km.set_ylim(min(e2b_km * 0.985, 2295), 2585)

    for ax in axes.flat:
        ax.grid(axis="x", visible=False)

    level = int(round(100 * (1 - alpha)))
    fig.suptitle(
        f"Fase 4 – Análise de sensibilidade da política combinada E4b vs. E1 "
        f"(30 replicações CRN, banda = IC {level}%)",
        x=0.01, ha="left", fontsize=11.5, fontweight="bold", color=TEXT,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.965))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def make_sensitivity(
    results_dir: Path | str = RESULTS_DIR,
    out_dir: Path | str = FIGURES_DIR,
    reps: int | None = None,
    rerun: bool = False,
    plot_only: bool = False,
    alpha: float = 0.05,
) -> list[Path]:
    """Executa os varrimentos (se necessário) e grava o gráfico e tabelas."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sweeps = run_all_sweeps(results_dir=results_dir, reps=reps, rerun=rerun, plot_only=plot_only)

    table = build_sensitivity_table(sweeps, alpha)
    csv_path = out_dir / "sensitivity_phase4.csv"
    md_path = out_dir / "sensitivity_phase4.md"
    png_path = out_dir / "sensitivity_phase4.png"

    table.to_csv(csv_path, index=False, encoding="utf-8")
    md_path.write_text(_to_markdown(table), encoding="utf-8")
    plot_sensitivity(sweeps, png_path, alpha)
    return [png_path, csv_path, md_path]


# ------------------------------------------------------------------ CLI

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Análise de sensibilidade da Fase 4 (frota, paciência, lead_min).")
    parser.add_argument("--results", default=str(RESULTS_DIR), help="pasta raiz dos resultados")
    parser.add_argument("--out", default=str(FIGURES_DIR), help="pasta de saída das figuras e tabelas")
    parser.add_argument("--reps", type=int, default=None, help="nº de replicações (omissão: base.yaml)")
    parser.add_argument("--rerun", action="store_true", help="forçar nova execução mesmo que os CSVs existam")
    parser.add_argument("--plot-only", action="store_true", help="apenas gerar gráficos a partir de CSVs existentes")
    parser.add_argument("--alpha", type=float, default=0.05)
    args = parser.parse_args(argv)

    for p in make_sensitivity(args.results, args.out, args.reps, args.rerun, args.plot_only, args.alpha):
        print(f"  -> {p}")


if __name__ == "__main__":
    main()

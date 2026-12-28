# HOWTO – Installing and running the simulation

**Project:** Ride-Sharing Matching and Fleet Management during a Localised Demand Peak (Topic 14)
**Course:** Modelling and Simulation 2026/27
**Authors:** Diana and Catarina
**Repository (public, no account needed):** https://github.com/D1ana-bd/modelasimu

Works on macOS, Windows and Linux. You need **Python 3.12**, an internet connection for the installation and about 1.5 GB of free disk space.

---

## Quick start

```bash
conda create -n modelasimu python=3.12 -y
conda activate modelasimu
python -m pip install -r requirements.txt
python -m pip install -e .
solara run viz/app.py
```

The steps below explain each command.

---

## 1. Get the code

**Option A – from the submitted ZIP:** unzip it and open the code folder.

**Option B – from GitHub:**

```bash
git clone https://github.com/D1ana-bd/modelasimu.git
cd modelasimu
```

## 2. Open a terminal in the right folder

- **macOS / Linux:** the Terminal application.
- **Windows:** Anaconda Prompt (with conda) or PowerShell (without conda).

Use `cd` to enter the project folder. It is the folder that contains the files `pyproject.toml` and `requirements.txt`. **Run every command in this guide from there.**

## 3. Install

### With conda (recommended)

```bash
conda create -n modelasimu python=3.12 -y
conda activate modelasimu
python -m pip install -r requirements.txt
python -m pip install -e .
```

### Without conda

Python 3.12 must already be installed (https://www.python.org/downloads/).

macOS / Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
```

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e .
```

> You only need to install once. Each time you open a new terminal, activate the environment again (`conda activate modelasimu`, or the `.venv` activation command).

## 4. Check the installation

```bash
python -m pytest
```

This takes less than a minute. At the end, all tests should be reported as `passed`.

## 5. Watch the simulation

The interface text is in Portuguese.

### In the browser (Solara)

```bash
solara run viz/app.py
```

The browser opens automatically. If it does not, go to http://localhost:8765. The buttons control the simulation and the sliders change the parameters (number of cars, demand, patience). To stop it, press `Ctrl + C` in the terminal.

### In a desktop window (Pygame)

```bash
python viz/pygame_app.py
```

| Situation | Command |
|---|---|
| Baseline, with the event (E1) | `python viz/pygame_app.py` |
| Normal day, no event (E0) | `python viz/pygame_app.py --no-event` |
| Unlimited relocation (E3) | `python viz/pygame_app.py --relocate` |
| Relocation of up to 20% of the fleet (E4) | `python viz/pygame_app.py --cap 20` |

Keys: `Space` pause · `+` / `-` speed · `R` restart · `Esc` quit.

## 6. Run the experiments

Each experiment is a file in `config/scenarios/`. One command runs its 30 replications (a few seconds per experiment):

```bash
python -m experiments.run config/scenarios/e1_baseline.yaml
```

| Experiment | File in `config/scenarios/` | What it tests |
|---|---|---|
| E0 | `e0_normal_day.yaml` | Normal day, no event |
| E0b | `e0b_batch_normal_day.yaml` | Normal day, batch matching |
| E1 | `e1_baseline.yaml` | Event, no special policy (baseline) |
| E2 | `e2_batch.yaml` | Event, batch matching (1 min window) |
| E2b | `e2b_batch_30s.yaml` | Event, batch matching (30 s window) |
| E3 | `e3_relocation.yaml` | Event, unlimited relocation |
| E4 | `e4_relocation_cap10.yaml`, `cap20`, `cap30`, `cap40`, `cap50` | Event, relocation limited to 10% to 50% of the fleet |

For a quick test with fewer replications, use a separate results folder: `--reps 5 --out experiments/results/test`.

Results are saved in `experiments/results/`:

- `<experiment>.csv` – KPIs, one row per replication;
- `<experiment>_timeseries.csv` – evolution over time;
- `<experiment>_params.yaml` – parameters used.

## 7. View statistics and charts

First run the experiments you want to compare. Example with E0 and E1:

```bash
python -m experiments.run config/scenarios/e0_normal_day.yaml
python -m experiments.run config/scenarios/e1_baseline.yaml
```

Means, 95% confidence intervals and the difference between the two:

```bash
python -m analysis.stats experiments/results/e1_baseline.csv --compare experiments/results/e0_normal_day.csv
```

Charts and KPI table:

```bash
python -m analysis.plots e0_normal_day e1_baseline --labels "E0 normal day" "E1 baseline" --out experiments/results/figures
```

**Expected result:** in E1, about 49.4% of event passengers and 15.2% of city passengers abandon their request (`pct_abandoned_event` and `pct_abandoned_city`). The seeds are fixed (0 to 29), so the values should be reproducible.

The final figures are already in `report/figures/` and the full analysis is in `notebooks/`. To open the notebooks: `jupyter notebook`.

## 8. Change the parameters

The model parameters are in `config/base.yaml`, with comments in Portuguese (number of cars, demand, patience, policies). Each scenario file only lists what changes from that file.

## 9. Troubleshooting

| Problem | Solution |
|---|---|
| `ModuleNotFoundError` | Activate the environment and run `python -m pip install -e .` again in the project folder |
| `conda: command not found` | Install Miniconda or follow the "Without conda" option |
| `No such file or directory` | The terminal is not in the project folder (see step 2) |
| Python version error | Check with `python --version`: it must be 3.12 |
| Solara reports that the port is in use | `solara run viz/app.py --port 8766` |
| Windows: PowerShell refuses to activate `.venv` | Run `Set-ExecutionPolicy -Scope Process RemoteSigned` and activate again |
| Windows: garbled accented characters or `UnicodeDecodeError` | Run `$env:PYTHONUTF8=1` (PowerShell) or `set PYTHONUTF8=1` (Anaconda Prompt) and repeat the command |
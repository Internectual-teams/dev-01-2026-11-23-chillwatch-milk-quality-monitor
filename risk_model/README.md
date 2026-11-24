# ChillWatch rejection-risk model

This module trains a model to estimate whether a milk batch will be rejected at the plant. It also selects an alert threshold using the cost of missed rejections and supervisor visits.

## Set up the project

If this is your first time working on ChillWatch, accept the private repository invitation, then clone the project:

```powershell
git clone https://github.com/Internectual-teams/dev-01-2026-11-23-chillwatch-milk-quality-monitor.git chillwatch
cd chillwatch
```

If you already have the repository, open it in VS Code. Run all commands below from the **repository root**, where `pyproject.toml` and `uv.lock` are located.

On Windows, check whether `uv` is installed:

```powershell
uv --version
```

If PowerShell cannot find `uv`, run `winget install --id astral-sh.uv -e` and reopen the terminal.

## Install the team's dependencies

```powershell
uv sync --locked
```

`pyproject.toml` lists the project’s dependencies. `uv.lock` records the resolved versions. The command above creates or updates your local `.venv` using those versions. Run it again after pulling changes to the dependency files.

To use this environment in the VS Code editor, open **Ctrl+Shift+P → Python: Select Interpreter** and select `.venv\Scripts\python.exe`. The `uv run` commands below work without manually activating the environment.

## Reproduce the training run

```powershell
uv run --locked python risk_model/make_training_data.py
uv run --locked python risk_model/train.py
```

The first command generates 600 synthetic batches using NumPy seed 42, including 72 labelled `REJECTED`. The second trains the baseline, compares three models using five-fold stratified cross-validation on the training split, and evaluates alert thresholds on 120 test batches. Running these commands regenerates the dataset, model, threshold, and reports.

## Find the outputs

| File | What it contains |
| --- | --- |
| `risk_model/data/training_batches.csv` | Synthetic batch features and plant results |
| `risk_model/model.joblib` | Fitted model selected by mean cross-validation average precision |
| `risk_model/threshold.json` | Selected alert threshold for the fitted model |
| `risk_model/reports/baseline.md` | Logistic regression results for the REJECTED class |
| `risk_model/reports/model_report.md` | Model comparison and threshold evaluation |
| `risk_model/reports/cost_vs_threshold.png` | Total cost at each tested threshold |

## Use the model for scoring

Use `model.joblib` and `threshold.json` from the same training run. Prepare input columns in the same order as `train.py`, including the PM indicator. When a batch has never reached 4°C by the end of the 180-minute observation window, encode its missing `minutes_to_4c` as `195` and retain `never_reached_4c = 1`.

Read the model’s probability for the `REJECTED` class. A score at or above the value in `threshold.json` triggers an alert.

## Interpret the sprint results

Histogram gradient boosting achieved the highest mean cross-validation average precision (0.644). The training script evaluated thresholds from 0.05 to 0.95 in steps of 0.01. It charged ₹38 per litre in each missed rejected batch and ₹250 per false alert. The lowest observed cost was ₹77,446 at a threshold of 0.05.

These results use synthetic data and readings through minute 180. Earlier alerts need evaluation with only the readings available at the intended alert time. The dashboard’s proposed MEDIUM band starts at 0.35, so the team needs to agree on the risk bands before mapping the 0.05 alert threshold to HIGH.
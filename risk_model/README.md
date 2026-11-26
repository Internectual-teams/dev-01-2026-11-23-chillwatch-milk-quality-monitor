# ChillWatch rejection-risk model

ChillWatch estimates the risk that a milk batch will be rejected at the processing plant. The scorer produces a risk level and up to three plain-language reasons that a route supervisor can read on the dashboard.

## Set up the project

Accept the invitation to the private team repository, then clone it:

```powershell
git clone https://github.com/Internectual-teams/dev-01-2026-11-23-chillwatch-milk-quality-monitor.git chillwatch
cd chillwatch
```

If you already have a checkout, open it in VS Code. Run the commands below from the repository root, where `pyproject.toml` and `uv.lock` are located.

Check that `uv` is available:

```powershell
uv --version
```

If PowerShell cannot find `uv`, install it with `winget install --id astral-sh.uv -e` and reopen the terminal.

Install the locked dependencies:

```powershell
uv sync --locked
```

This creates the project’s `.venv` using the versions recorded in `uv.lock`. Run the same command after pulling dependency updates. In VS Code, use **Ctrl+Shift+P → Python: Select Interpreter** and select `.venv\Scripts\python.exe`.

## Score milk batches

To score the synthetic sample with the saved model, run:

```powershell
uv run --locked python risk_model/score.py --features features/sample/batch_features.csv --out shared/batch_risk.json
```

When the features team supplies `shared/batch_features.csv`, run:

```powershell
uv run --locked python risk_model/score.py --features shared/batch_features.csv --out shared/batch_risk.json
```

The input CSV contains one row per batch. A batch can be scored while its `plant_result` is blank. The scorer uses `risk_model/model.joblib` and reads `risk_model/data/training_batches.csv` to calculate typical values for accepted batches.

### Risk levels

The scorer assigns `risk_level` using the full model score, then rounds `risk_score` to three decimal places for the JSON output. The dashboard should display the supplied `risk_level`.

| Risk level | Full model score |
| --- | --- |
| LOW | Below 0.35 |
| MEDIUM | At least 0.35 and below 0.70 |
| HIGH | At least 0.70 |

For example, `0.349` is LOW, `0.350` is MEDIUM, and `0.700` is HIGH.

The separate **cost-based alert threshold** in `risk_model/threshold.json` is **0.05**. It records the cutoff selected during the supervisor-visit cost analysis. A batch with a score of `0.349` meets that alert cutoff and receives a LOW risk label.

### Output and explanations

`shared/batch_risk.json` contains one record per input batch with these fields:

| Field | Meaning |
| --- | --- |
| `batch_id`, `centre_id`, `shift` | Identify the batch, collection centre, and AM or PM shift |
| `risk_score` | Estimated rejection probability, rounded to three decimal places |
| `risk_level` | LOW, MEDIUM, or HIGH |
| `top_reasons` | Up to three observations that raised this batch’s score |
| `scored_at` | UTC timestamp for the scoring run |

To generate reasons, the scorer replaces each measurement with its median among accepted training batches and recalculates the score. The largest decreases show which observations contributed most to the original score. Cooling time and the flag indicating whether the batch reached 4°C are evaluated together.

A supervisor might see “The milk stayed above 6°C for 90 minutes.” If no comparison lowers the score, `top_reasons` is empty.

## Reproduce training

Run these commands to regenerate the synthetic data and train the models:

```powershell
uv run --locked python risk_model/make_training_data.py
uv run --locked python risk_model/train.py
```

The generator uses NumPy seed 42 and creates 600 batches, including 72 labelled `REJECTED`. Training uses a stratified split of 480 training batches and 120 test batches. The training script compares models using five-fold stratified cross-validation on the training split.

| Model | Mean cross-validation average precision |
| --- | ---: |
| Logistic regression | 0.630 |
| Histogram gradient boosting | 0.644 |
| Random forest | 0.629 |

Histogram gradient boosting achieved the highest mean average precision. To select the alert cutoff, the script evaluated thresholds from 0.05 to 0.95 in steps of 0.01. Each litre in a missed rejected batch cost ₹38, and each false supervisor visit cost ₹250. The lowest observed cost was **₹77,446 at 0.05** on the 120 synthetic test batches.

## Run the scoring tests

```powershell
uv run --locked python -m pytest risk_model/tests/test_score.py -v
```

The tests check the JSON fields, the exact risk-level boundaries, and whether the saved model assigns a higher score to the slow-cooling example than to the quickly cooled example.

## Files

| Path | Purpose |
| --- | --- |
| `features/sample/batch_features.csv` | Synthetic input for trying the scorer |
| `risk_model/data/training_batches.csv` | Generated batch history and lab labels |
| `risk_model/model.joblib` | Saved rejection-risk model |
| `risk_model/threshold.json` | Cost-based alert cutoff |
| `risk_model/MODEL_CARD.md` | Training data, evaluation, explanations, and limitations |
| `risk_model/reports/baseline.md` | Logistic regression results |
| `risk_model/reports/model_report.md` | Model comparison and cost analysis |
| `risk_model/reports/cost_vs_threshold.png` | Cost across tested alert thresholds |
| `shared/batch_risk.json` | Scores and reasons consumed by alerts, the assistant, and the dashboard |

## Interpretation limits

The reported results use synthetic measurements through minute 180. Earlier warnings need evaluation using only readings available at the intended warning time. The reported cost was measured on the same batches used to choose the cutoff, so estimating future cost requires fresh batches.

When a batch has not reached 4°C by minute 180, the scorer encodes its missing cooling time as `195`. This value represents an unmet target at the end of observation. The supervisor-facing reason reports that the milk had not reached 4°C during the observation period.
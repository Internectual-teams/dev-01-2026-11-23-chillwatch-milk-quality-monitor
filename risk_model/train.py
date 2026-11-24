from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parent
data = pd.read_csv(ROOT / "data" / "training_batches.csv")

# X contains only information available from the batch and its cooling history.
X = data[[
    "litres",
    "max_temp_c",
    "minutes_to_4c",
    "never_reached_4c",
    "minutes_above_6c",
    "avg_temp_first_hour",
]].copy()
X["is_pm"] = data["shift"].map({"AM": 0, "PM": 1})

# 195 is one reading beyond the 180-minute observation window.
# It represents "still hasn't reached 4°C" for the model.
missed_target = X["minutes_to_4c"].isna() & X["never_reached_4c"].eq(1)
X.loc[missed_target, "minutes_to_4c"] = 195

# REJECTED is the positive class we want to detect.
y = data["plant_result"].map({"ACCEPTED": 0, "REJECTED": 1})

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.20, stratify=y, random_state=42
)

model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
model.fit(X_train, y_train)

predictions = model.predict(X_test)
rejection_scores = model.predict_proba(X_test)[:, 1]

precision, recall, f1, _ = precision_recall_fscore_support(
    y_test, predictions, average="binary", pos_label=1, zero_division=0
)
pr_auc = average_precision_score(y_test, rejection_scores)
tn, fp, fn, tp = confusion_matrix(y_test, predictions, labels=[0, 1]).ravel()

report = f"""# ChillWatch baseline model

Trained StandardScaler + LogisticRegression on {len(X_train)} synthetic batches.
The stratified test set contained {len(X_test)} batches, including {y_test.sum()} rejected batches.

| Metric for REJECTED | Test result |
| --- | ---: |
| Precision | {precision:.3f} |
| Recall | {recall:.3f} |
| F1 | {f1:.3f} |
| PR-AUC (average precision) | {pr_auc:.3f} |

At the default 0.5 threshold, the model caught {tp} rejected batches,
missed {fn}, and raised {fp} false alarms.

These results use synthetic data and cooling readings through minute 180.
Performance at earlier warning times still needs to be evaluated.
"""

report_path = ROOT / "reports" / "baseline.md"
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text(report, encoding="utf-8")
print(report)
print(f"Saved report to {report_path}")





import json

import joblib
import matplotlib.pyplot as plt
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_score


# 1. Compare models using only the 480 training batches.
folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

candidates = {
    "Logistic regression": model,
    "Histogram gradient boosting": HistGradientBoostingClassifier(
        max_iter=100,
        max_leaf_nodes=7,
        class_weight="balanced",
        random_state=42,
    ),
    "Random forest": RandomForestClassifier(
        n_estimators=300,
        min_samples_leaf=4,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    ),
}

cv_results = {}
for name, candidate in candidates.items():
    fold_scores = cross_val_score(
        candidate, X_train, y_train, cv=folds, scoring="average_precision"
    )
    cv_results[name] = fold_scores
    print(f"{name}: mean CV PR-AUC = {fold_scores.mean():.3f}")

best_name = max(cv_results, key=lambda name: cv_results[name].mean())
best_model = candidates[best_name]
best_model.fit(X_train, y_train)

# REJECTED was encoded as 1 in the baseline code.
rejected_column = list(best_model.classes_).index(1)
test_scores = best_model.predict_proba(X_test)[:, rejected_column]


# 2. Calculate the cost of each threshold on the 120 test batches.
# A missed rejection costs Rs 38 for each litre in that specific batch.
# A false alert costs Rs 250 for the visit.
cost_rows = []
for percent in range(5, 96):
    threshold = percent / 100
    alert = pd.Series(test_scores >= threshold, index=X_test.index)

    missed = y_test.eq(1) & ~alert
    false_alert = y_test.eq(0) & alert

    missed_litres = int(X_test.loc[missed, "litres"].sum())
    false_alerts = int(false_alert.sum())
    total_cost = 38 * missed_litres + 250 * false_alerts

    cost_rows.append({
        "threshold": threshold,
        "missed_batches": int(missed.sum()),
        "missed_litres": missed_litres,
        "false_alerts": false_alerts,
        "total_cost_rs": total_cost,
    })

costs = pd.DataFrame(cost_rows)

# If several thresholds have the same lowest cost, prefer fewer false visits.
chosen = costs.sort_values(
    ["total_cost_rs", "false_alerts", "threshold"],
    ascending=[True, True, False],
).iloc[0]
chosen_threshold = float(chosen["threshold"])


# 3. Save the fitted model and its decision threshold.
joblib.dump(best_model, ROOT / "model.joblib")

threshold_config = {
    "threshold": chosen_threshold,
    "positive_class": "REJECTED",
    "model": best_name,
}
(ROOT / "threshold.json").write_text(
    json.dumps(threshold_config, indent=2) + "\n", encoding="utf-8"
)


# 4. Create the cost chart and Markdown report.
reports = ROOT / "reports"
reports.mkdir(parents=True, exist_ok=True)

fig, ax = plt.subplots(figsize=(8, 4.5))
ax.plot(costs["threshold"], costs["total_cost_rs"], color="steelblue")
ax.scatter(
    chosen_threshold, chosen["total_cost_rs"],
    color="darkred", label=f"Selected threshold {chosen_threshold:.2f}", zorder=3,
)
ax.set(
    title="Supervisor alert cost by threshold",
    xlabel="Alert threshold",
    ylabel="Total cost on 120 test batches (Rs)",
)
ax.ticklabel_format(style="plain", axis="y")
ax.legend()
fig.tight_layout()
fig.savefig(reports / "cost_vs_threshold.png", dpi=150)
plt.close(fig)

comparison_rows = "\n".join(
    f"| {name} | {scores.mean():.3f} | {scores.std():.3f} |"
    for name, scores in cv_results.items()
)
default_cost = int(costs.loc[costs["threshold"].eq(0.50), "total_cost_rs"].iloc[0])

model_report = f"""# ChillWatch cost-aware model

Five-fold stratified cross-validation used the 480 training batches.
PR-AUC is reported as average precision for the REJECTED class.

| Model | Mean CV PR-AUC | Fold standard deviation |
| --- | ---: | ---: |
{comparison_rows}

Selected model: **{best_name}**.

## Alert threshold

We evaluated 91 thresholds from 0.05 to 0.95 on 120 synthetic test batches.
Each missed litre costs Rs 38 and each false supervisor visit costs Rs 250.

| Result | Value |
| --- | ---: |
| Selected threshold | {chosen_threshold:.2f} |
| Total cost at selected threshold | Rs {int(chosen["total_cost_rs"]):,} |
| Total cost at threshold 0.50 | Rs {default_cost:,} |
| Missed rejected batches | {int(chosen["missed_batches"])} |
| Litres in missed batches | {int(chosen["missed_litres"]):,} |
| False supervisor visits | {int(chosen["false_alerts"])} |

![Total alert cost by threshold](cost_vs_threshold.png)

The selected cost is the minimum observed on the same test batches used to
choose the threshold. A fresh set of batches is needed to estimate future cost.
"""

(reports / "model_report.md").write_text(model_report, encoding="utf-8")
print(f"Selected model: {best_name}")
print(f"Selected threshold: {chosen_threshold:.2f}")
print(f"Test-set cost: Rs {int(chosen['total_cost_rs']):,}")
print(f"Saved report to {reports / 'model_report.md'}")
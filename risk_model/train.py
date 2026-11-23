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
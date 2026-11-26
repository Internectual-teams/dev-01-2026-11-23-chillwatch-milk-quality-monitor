"""Score ChillWatch batches and explain which measurements raised each score."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split


DEFAULT_MODEL = "risk_model/model.joblib"
MODEL_COLUMNS = [
    "litres",
    "max_temp_c",
    "minutes_to_4c",
    "never_reached_4c",
    "minutes_above_6c",
    "avg_temp_first_hour",
    "is_pm",
]

# Cooling time and its missing-target flag describe the same event.
# Replace them together so the explanation uses a consistent pair.
GROUPS = {
    "cooling": ["minutes_to_4c", "never_reached_4c"],
    "warm_time": ["minutes_above_6c"],
    "first_hour": ["avg_temp_first_hour"],
    "peak": ["max_temp_c"],
    "volume": ["litres"],
    "shift": ["is_pm"],
}


def model_inputs(features):
    """Reproduce the feature order and encodings used in train.py."""
    data = features.copy()
    data["is_pm"] = data["shift"].map({"AM": 0, "PM": 1})
    if data["is_pm"].isna().any():
        raise ValueError("Each shift must be AM or PM.")

    data = data[MODEL_COLUMNS].apply(pd.to_numeric, errors="raise")
    if not data["never_reached_4c"].isin([0, 1]).all():
        raise ValueError("never_reached_4c must be 0 or 1.")

    missing_time = data["minutes_to_4c"].isna() & data["never_reached_4c"].eq(1)
    data.loc[missing_time, "minutes_to_4c"] = 195

    if not np.isfinite(data.to_numpy(dtype=float)).all():
        raise ValueError("A required cooling or volume measurement is missing or invalid.")
    return data


def risk_level(score: float) -> str:
    if score >= 0.70:
        return "HIGH"
    if score >= 0.35:
        return "MEDIUM"
    return "LOW"


def accepted_reference(history_path):
    """Use accepted rows from the original training split for the comparison."""
    history = pd.read_csv(history_path)
    labels = history["plant_result"].map({"ACCEPTED": 0, "REJECTED": 1})
    training, _ = train_test_split(
        history, test_size=0.20, stratify=labels, random_state=42
    )
    accepted = training.loc[training["plant_result"].eq("ACCEPTED")]
    return model_inputs(accepted).median()


def reason_text(group, row):
    if group == "cooling":
        if row["never_reached_4c"] == 1:
            return "The milk never reached 4°C during the observation period."
        return f"The milk first reached 4°C after {row['minutes_to_4c']:g} minutes."
    if group == "warm_time":
        return f"The milk stayed above 6°C for {row['minutes_above_6c']:g} minutes."
    if group == "first_hour":
        return f"The milk averaged {row['avg_temp_first_hour']:.1f}°C in the first hour."
    if group == "peak":
        return f"The highest recorded milk temperature was {row['max_temp_c']:.1f}°C."
    if group == "volume":
        return f"The tank held {row['litres']:g} litres."
    shift_name = "evening" if row["is_pm"] else "morning"
    return f"This batch came from the {shift_name} collection."


def score_batches(features: pd.DataFrame, model_path=DEFAULT_MODEL) -> list[dict]:
    """Return one JSON-ready risk record per batch, in input order."""
    if features.empty:
        return []
    if features["batch_id"].isna().any() or features["batch_id"].duplicated().any():
        raise ValueError("Expected one row per batch with a unique batch_id.")

    path = Path(model_path)
    model = joblib.load(path)
    config = json.loads(path.with_name("threshold.json").read_text(encoding="utf-8"))
    high_threshold = float(config["threshold"])
    reference = accepted_reference(path.parent / "data" / "training_batches.csv")

    batch_rows = features.reset_index(drop=True)
    inputs = model_inputs(batch_rows)
    rejected_column = list(model.classes_).index(1)
    scores = model.predict_proba(inputs)[:, rejected_column]

    # Positive differences mean the actual observation raised the model score.
    increases = {}
    for group, columns in GROUPS.items():
        typical = inputs.copy()
        for column in columns:
            typical[column] = reference[column]
        typical_scores = model.predict_proba(typical)[:, rejected_column]
        increases[group] = scores - typical_scores

    scored_at = datetime.now(timezone.utc).isoformat()
    results = []
    for i, score in enumerate(scores):
        ranked = sorted(GROUPS, key=lambda group: increases[group][i], reverse=True)
        positive = [group for group in ranked if increases[group][i] > 1e-10]
        reasons = [reason_text(group, inputs.iloc[i]) for group in positive[:3]]
        batch = batch_rows.iloc[i]
        results.append({
            "batch_id": str(batch["batch_id"]),
            "centre_id": str(batch["centre_id"]),
            "shift": str(batch["shift"]),
            "risk_score": round(float(score), 3),
            "risk_level": risk_level(float(score)),
            "top_reasons": reasons,
            "scored_at": scored_at,
        })
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=Path("shared/batch_features.csv"))
    parser.add_argument("--out", type=Path, default=Path("shared/batch_risk.json"))
    parser.add_argument("--model", type=Path, default=Path(DEFAULT_MODEL))
    args = parser.parse_args()

    records = score_batches(pd.read_csv(args.features), args.model)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(records, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"Scored {len(records)} batches and saved {args.out}")
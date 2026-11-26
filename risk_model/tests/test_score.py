import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from risk_model.score import risk_level, score_batches


MODEL = Path(__file__).resolve().parents[1] / "model.joblib"


@pytest.fixture(scope="module")
def scored_pair():
    common = {
        "centre_id": "KC-07",
        "shift": "AM",
        "litres": 1200,
        "max_temp_c": 30.0,
        "plant_result": "",
    }
    quick = {
        **common,
        "batch_id": "KC-07-20261124-AM",
        "minutes_to_4c": 105,
        "never_reached_4c": 0,
        "minutes_above_6c": 75,
        "avg_temp_first_hour": 15.5,
    }
    slow = {
        **common,
        "batch_id": "KC-07-20261125-AM",
        "minutes_to_4c": None,
        "never_reached_4c": 1,
        "minutes_above_6c": 180,
        "avg_temp_first_hour": 23.0,
    }
    return score_batches(pd.DataFrame([quick, slow]), MODEL)


def test_output_schema(scored_pair):
    expected = {
        "batch_id", "centre_id", "shift", "risk_score",
        "risk_level", "top_reasons", "scored_at",
    }
    assert len(scored_pair) == 2
    assert [row["batch_id"] for row in scored_pair] == [
        "KC-07-20261124-AM", "KC-07-20261125-AM"
    ]
    json.dumps(scored_pair, allow_nan=False)
    for row in scored_pair:
        assert set(row) == expected
        assert row["centre_id"] == "KC-07"
        assert row["shift"] == "AM"
        assert 0 <= row["risk_score"] <= 1
        assert row["risk_score"] == round(row["risk_score"], 3)
        assert row["risk_level"] in {"LOW", "MEDIUM", "HIGH"}
        assert datetime.fromisoformat(row["scored_at"]).utcoffset() is not None
        assert isinstance(row["top_reasons"], list)
        assert len(row["top_reasons"]) <= 3
        assert all(text.endswith(".") and "_" not in text for text in row["top_reasons"])


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (0.05, "LOW"),
        (0.3499, "LOW"),
        (0.35, "MEDIUM"),
        (0.6999, "MEDIUM"),
        (0.70, "HIGH"),
        (1.0, "HIGH"),
    ],
)
def test_threshold_boundaries(score, expected):
    assert risk_level(score) == expected
    
def test_slow_batch_scores_higher(scored_pair):
    quick, slow = scored_pair
    assert slow["risk_score"] > quick["risk_score"]
    assert slow["top_reasons"]
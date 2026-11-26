"""Tests for chiller log cleaning (clean_readings) and batch register (build_batches)."""

from pathlib import Path

import pandas as pd

from ingest.batches import (
    BATCHES_COLUMNS,
    build_batches,
    build_batches_with_summary,
    run_pipeline as run_batches_pipeline,
)
from ingest.clean_logs import (
    CONTRACT_COLUMNS,
    clean_readings,
    run_pipeline as run_clean_pipeline,
)


def test_clean_readings_normalizes_valid_and_rejects_bad_rows() -> None:
    raw = pd.DataFrame(
        [
            {
                "centre_id": "KC-01",
                "chiller_id": "CHL-01",
                "batch_id": "KC01-AM-01",
                "shift": "AM",
                "reading_at": "23/11/2026 05:30",
                "temp_c": "'4,5'",
                "litres_in_tank": "420",
            },
            {
                "centre_id": "KC-01",
                "chiller_id": "CHL-01",
                "batch_id": "KC01-AM-01",
                "shift": "AM",
                "reading_at": "23/11/2026 05:30",
                "temp_c": "'4,5'",
                "litres_in_tank": "420",
            },
            {
                "centre_id": "KC-02",
                "chiller_id": "CHL-02",
                "batch_id": "KC02-PM-01",
                "shift": "PM",
                "reading_at": "2026-11-23T18:15:00",
                "temp_c": "85.0",
                "litres_in_tank": "465",
            },
            {
                "centre_id": "KC-03",
                "chiller_id": "",
                "batch_id": "KC03-AM-01",
                "shift": "AM",
                "reading_at": "bad-ts",
                "temp_c": "NA",
                "litres_in_tank": "390",
            },
        ]
    )

    clean_df, rejected_df = clean_readings(raw)

    assert list(clean_df.columns) == CONTRACT_COLUMNS
    assert len(clean_df) == 1
    assert clean_df.loc[0, "reading_at"] == "2026-11-23T05:30:00"
    assert clean_df.loc[0, "temp_c"] == 4.5
    assert len(rejected_df) == 3
    assert "duplicate_row" in rejected_df.loc[0, "reason"]
    assert "out_of_range_temperature" in rejected_df.loc[1, "reason"]
    assert "invalid_timestamp" in rejected_df.loc[2, "reason"]


def test_clean_logs_pipeline_writes_outputs(tmp_path: Path) -> None:
    clean_out = tmp_path / "chiller_readings_clean.csv"
    rejected_out = tmp_path / "rejected_rows.csv"

    clean_df, rejected_df = run_clean_pipeline(
        clean_path=clean_out,
        rejected_path=rejected_out,
    )

    assert clean_out.exists()
    assert rejected_out.exists()
    assert len(clean_df) == 41
    assert len(rejected_df) == 7


def test_build_batches_parses_comma_litres_and_writes_contract_csv(tmp_path: Path) -> None:
    register = pd.DataFrame(
        [
            {
                "batch_id": "KC01-AM-01",
                "centre_id": "KC-01",
                "shift": "am",
                "collected_at": "2026-11-23T05:30:00",
                "litres": "1,200",
                "plant_result": "ACCEPTED",
            },
            {
                "batch_id": "KC02-PM-01",
                "centre_id": "KC-02",
                "shift": "PM",
                "collected_at": "2026-11-23T17:30:00",
                "litres": 465,
                "plant_result": "REJECTED",
            },
            {
                "batch_id": "KC08-PM-01",
                "centre_id": "KC-08",
                "shift": "PM",
                "collected_at": "2026-11-26T17:45:00",
                "litres": "1,050",
                "plant_result": "",
            },
        ]
    )
    readings = pd.DataFrame(
        [
            {"batch_id": "KC01-AM-01", "centre_id": "KC-01"},
            {"batch_id": "KC02-PM-01", "centre_id": "KC-02"},
        ]
    )
    out_file = tmp_path / "batches.csv"

    batches = build_batches(register, readings, output_path=out_file)

    assert isinstance(batches, pd.DataFrame)
    assert list(batches.columns) == BATCHES_COLUMNS
    assert str(batches["litres"].dtype) == "int64"
    assert batches["litres"].tolist() == [1200, 465, 1050]
    assert batches["plant_result"].tolist() == ["ACCEPTED", "REJECTED", ""]
    assert batches["has_readings"].tolist() == [True, True, False]

    assert out_file.exists()
    written = pd.read_csv(out_file, keep_default_na=False)
    assert list(written.columns) == BATCHES_COLUMNS
    assert written.loc[0, "litres"] == 1200
    assert written.loc[2, "plant_result"] == ""


def test_build_batches_rejects_invalid_rows_by_reason(tmp_path: Path) -> None:
    register = pd.DataFrame(
        [
            {"batch_id": "B1", "centre_id": "KC-01", "shift": "AM", "collected_at": "2026-11-26T05:30:00", "litres": "500", "plant_result": "ACCEPTED"},
            {"batch_id": "B1", "centre_id": "KC-01", "shift": "AM", "collected_at": "2026-11-26T05:30:00", "litres": "500", "plant_result": "ACCEPTED"},
            {"batch_id": "B2", "centre_id": "KC-01", "shift": "AM", "collected_at": "2026-11-26T05:30:00", "litres": "0", "plant_result": ""},
            {"batch_id": "B3", "centre_id": "KC-01", "shift": "AM", "collected_at": "2026-11-26T05:30:00", "litres": "12.5", "plant_result": ""},
            {"batch_id": "B4", "centre_id": "KC-01", "shift": "AM", "collected_at": "2026-11-26T05:30:00", "litres": "1,20", "plant_result": ""},
            {"batch_id": "B5", "centre_id": "KC-01", "shift": "AM", "collected_at": "2026-11-26T05:30:00", "litres": "700", "plant_result": "PENDING"},
            {"batch_id": "B6", "centre_id": "KC-01", "shift": "NOON", "collected_at": "2026-11-26T05:30:00", "litres": "700", "plant_result": ""},
            {"batch_id": "B7", "centre_id": "KC-01", "shift": "PM", "collected_at": "bad-ts", "litres": "700", "plant_result": ""},
        ]
    )
    readings = pd.DataFrame(columns=["batch_id"])

    batches, summary = build_batches_with_summary(
        register, readings, output_path=tmp_path / "batches.csv"
    )

    assert len(batches) == 1
    assert summary["rows_read"] == 8
    assert summary["rows_cleaned"] == 1
    assert summary["rows_rejected"] == {
        "duplicate_batch_id": 1,
        "invalid_litres": 3,
        "invalid_plant_result": 1,
        "invalid_shift": 1,
        "invalid_collected_at": 1,
    }
    assert summary["batches_without_readings"] == ["B1"]


def test_batches_cli_prints_data_quality_summary(tmp_path: Path, capsys) -> None:
    clean_df, batches_df = run_batches_pipeline(
        clean_logs_path=tmp_path / "chiller_readings_clean.csv",
        rejected_logs_path=tmp_path / "rejected_rows.csv",
        batches_out=tmp_path / "batches.csv",
    )

    output = capsys.readouterr().out
    assert "ChillWatch Data Quality Summary" in output
    assert "rows_read=" in output
    assert "rows_cleaned=" in output
    assert "rows_rejected=" in output
    assert "duplicate_row=" in output
    assert "Batches without readings:" in output

    assert not clean_df.empty
    assert len(batches_df) == 20
    assert (batches_df["plant_result"] == "").sum() >= 1
    assert (~batches_df["has_readings"]).sum() >= 1
    assert batches_df["has_readings"].sum() == 6
    assert str(batches_df["litres"].dtype) == "int64"

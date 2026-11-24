"""Generate 600 synthetic ChillWatch batches using NumPy seed 42.

Each batch has simulated temperature readings every 15 minutes for 3 hours.
Larger tanks cool more slowly. Warmer milk takes longer to reach 4°C.
For this simulation, April and May are the summer months, and PM collections
in those months start warmer.

Batches that never reach 4°C during the observation window have higher
rejection risk. Random variation in cooling and lab outcomes creates overlap
between accepted and rejected batches. Exactly 12% are labelled REJECTED.
"""

from pathlib import Path

import numpy as np
import pandas as pd


OUTPUT_FILE = Path(__file__).resolve().parent / "data" / "training_batches.csv"


def make_training_data() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    dates = pd.date_range("2026-04-01", "2026-09-30")
    minutes = np.arange(0, 181, 15)

    # Each date has 80 possible batches: 40 centres × 2 shifts.
    # Sampling without replacement keeps every batch ID unique.
    slots = rng.choice(len(dates) * 80, size=600, replace=False)

    rows = []
    rejection_risks = []

    for slot in sorted(slots):
        day_index, centre_shift = divmod(int(slot), 80)
        date = dates[day_index]
        centre_id = f"KC-{centre_shift // 2 + 1:02d}"
        shift = ("AM", "PM")[centre_shift % 2]
        litres = int(rng.integers(350, 2101))

        # Summer evening batches start about 3°C warmer on average.
        summer_pm = shift == "PM" and date.month in (4, 5)
        start_temp = rng.normal(29 + 3 * summer_pm, 1.7)

        # A larger cooling time constant means slower cooling.
        cooling_time = (28 + litres / 100) * rng.lognormal(0, 0.18)
        if rng.random() < 0.13:
            cooling_time *= 1.7  # Simulate an underperforming chiller.

        temps = 2.2 + (start_temp - 2.2) * np.exp(-minutes / cooling_time)
        temps = np.round(temps + rng.normal(0, 0.12, len(minutes)), 2)

        # Convert the readings into the features required by the team contract.
        target_hits = minutes[temps <= 4]
        never_reached = int(target_hits.size == 0)
        minutes_to_4c = int(target_hits[0]) if target_hits.size else None

        # Each reading represents the next 15 minutes. The last has no interval.
        minutes_above_6c = int(15 * np.count_nonzero(temps[:-1] > 6))
        first_hour_avg = round(float(temps[minutes <= 60].mean()), 2)

        rows.append({
            "batch_id": f"{centre_id}-{date:%Y%m%d}-{shift}",
            "centre_id": centre_id,
            "shift": shift,
            "litres": litres,
            "max_temp_c": float(temps.max()),
            "minutes_to_4c": minutes_to_4c,
            "never_reached_4c": never_reached,
            "minutes_above_6c": minutes_above_6c,
            "avg_temp_first_hour": first_hour_avg,
        })

        # Noise allows some slow-cooling batches to pass and others to fail.
        risk = (
            2.2 * never_reached
            + 0.023 * minutes_above_6c
            + 0.10 * first_hour_avg
            + rng.logistic()
        )
        rejection_risks.append(risk)

    batches = pd.DataFrame(rows)
    batches["minutes_to_4c"] = batches["minutes_to_4c"].astype("Int64")

    # Assign the simulated lab result to match the ticket's 12% rejection rate.
    batches["plant_result"] = "ACCEPTED"
    rejection_count = round(len(batches) * 0.12)
    rejected_rows = np.argsort(rejection_risks)[-rejection_count:]
    batches.loc[rejected_rows, "plant_result"] = "REJECTED"

    return batches


if __name__ == "__main__":
    dataset = make_training_data()
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    dataset.to_csv(OUTPUT_FILE, index=False)

    print(f"Saved {len(dataset)} batches to {OUTPUT_FILE}")
    print(dataset["plant_result"].value_counts())
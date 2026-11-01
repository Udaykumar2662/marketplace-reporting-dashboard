"""Generate a sample feed, so the dashboard can be tried without a pipeline.

Invented data. Four fictional channels with deliberately different rhythms:
one reports every day, one is two days behind, one uploads in bursts, one
went quiet mid-month. That spread is the point -- it is what makes a single
calendar-based run rate wrong, and what the per-channel pacing in
``metrics.py`` exists to handle.
"""

from __future__ import annotations

import random
from pathlib import Path

import pandas as pd

SEED = 20261102

CHANNELS = [
    # name,        daily?,  lag days, scale
    ("Northwind", "daily", 0, 1.00),
    ("Kestrel", "daily", 2, 0.72),
    ("Larkmart", "bursty", 1, 0.41),
    ("Brightbay", "stalled", 9, 0.55),
]


def make(outdir: Path, month: str = "2026-10") -> tuple[Path, Path]:
    rng = random.Random(SEED)
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    start = pd.Timestamp(f"{month}-01")
    end = start + pd.offsets.MonthEnd(1)
    as_of = start + pd.Timedelta(days=21)  # a mid-month pack
    all_days = pd.date_range(start, as_of, freq="D")

    rows = []
    for name, rhythm, lag, scale in CHANNELS:
        last_day = as_of - pd.Timedelta(days=lag)
        for day in all_days:
            if day > last_day:
                continue
            if rhythm == "bursty" and rng.random() < 0.45:
                continue
            weekend = 1.25 if day.dayofweek >= 5 else 1.0
            units = max(1, int(rng.gauss(58, 14) * scale * weekend))
            value = round(units * rng.uniform(820, 1450), 2)
            rows.append(
                {
                    "date": day.strftime("%Y-%m-%d"),
                    "channel": name,
                    "units": units,
                    "net_value": value,
                }
            )

    feed = pd.DataFrame(rows)
    feed_path = outdir / "sku_daily.csv"
    feed.to_csv(feed_path, index=False)

    # Full-month targets, roughly 8% above the pace each channel is running at.
    days_so_far = feed.groupby("channel")["date"].nunique()
    totals = feed.groupby("channel")["net_value"].sum()
    days_in_month = (end - start).days + 1
    targets = pd.DataFrame(
        {
            "channel": totals.index,
            "target": (totals / days_so_far * days_in_month * 1.08).round(0).values,
        }
    )
    targets_path = outdir / "targets.csv"
    targets.to_csv(targets_path, index=False)

    return feed_path, targets_path


if __name__ == "__main__":
    import sys

    target_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("sample_data")
    for path in make(target_dir, sys.argv[2] if len(sys.argv) > 2 else "2026-10"):
        print(path)

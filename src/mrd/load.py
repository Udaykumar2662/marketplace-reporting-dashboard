"""Reading the input feed.

The feed contract is deliberately small, because a reporting layer that
demands a wide bespoke schema can only ever read one upstream:

    date, channel, units, net_value   [, sku, gross]

Any pipeline that emits those columns can drive this dashboard. It is the
same shape as ``sku_daily`` from the ecom-analytics-pipeline project, which
is where the contract comes from, but nothing here depends on that project.

Targets are optional and equally small: ``channel, target``.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

REQUIRED = ["date", "channel", "units"]


class FeedError(Exception):
    """Raised when the feed does not meet the contract."""


def read_feed(path: str | Path, value_col: str = "net_value") -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FeedError(f"Feed not found: {path}")

    frame = pd.read_csv(path)
    missing = [c for c in REQUIRED if c not in frame.columns]
    if missing:
        raise FeedError(
            f"{path.name}: missing required column(s) {missing}. "
            f"The feed contract is: date, channel, units, {value_col}. "
            f"Columns present: {list(frame.columns)}"
        )
    if value_col not in frame.columns:
        raise FeedError(
            f"{path.name}: no value column {value_col!r}. "
            f"Pass --value-col to name the one this feed uses. "
            f"Columns present: {list(frame.columns)}"
        )

    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    if frame["date"].isna().any():
        bad = int(frame["date"].isna().sum())
        raise FeedError(
            f"{path.name}: {bad} row(s) have an unreadable date. The dashboard "
            f"will not silently drop them -- fix the feed."
        )

    frame["units"] = pd.to_numeric(frame["units"], errors="coerce").fillna(0).astype("int64")
    frame[value_col] = pd.to_numeric(frame[value_col], errors="coerce").fillna(0.0)
    frame["channel"] = frame["channel"].astype("string").str.strip()
    return frame


def read_targets(path: str | Path | None) -> pd.DataFrame | None:
    if path is None:
        return None
    path = Path(path)
    if not path.exists():
        raise FeedError(f"Targets file not found: {path}")
    frame = pd.read_csv(path)
    for column in ("channel", "target"):
        if column not in frame.columns:
            raise FeedError(
                f"{path.name}: targets need columns 'channel' and 'target'. "
                f"Columns present: {list(frame.columns)}"
            )
    frame["channel"] = frame["channel"].astype("string").str.strip()
    frame["target"] = pd.to_numeric(frame["target"], errors="coerce").fillna(0.0)
    return frame

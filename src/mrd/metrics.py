"""Reporting measures: MTD, run rate, projection and achievement.

The hard part of a month-to-date pack is not the arithmetic, it is deciding
*what each channel's month-to-date actually means*. Channels do not all
report daily. One sells every day, one uploads twice a week, one went quiet
on the 9th because an export broke.

Dividing every channel's total by the same elapsed-day count gets all three
wrong, and the error is invisible: the numbers look reasonable and the quiet
channel's run rate silently collapses.

So pace is taken from **each channel's own last day with data**, never from
the calendar. A cut that crosses channels then sums the per-channel figures
rather than recomputing from its own combined window -- which is also why the
channel grid and the date grid agree to the rupee rather than approximately.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

DRR_WINDOW_DAYS = 7


@dataclass(frozen=True)
class Period:
    """The reporting window and where we are inside it."""

    month: str
    start: pd.Timestamp
    end: pd.Timestamp
    as_of: pd.Timestamp

    @property
    def days_elapsed(self) -> int:
        return int((self.as_of - self.start).days) + 1

    @property
    def days_total(self) -> int:
        return int((self.end - self.start).days) + 1

    @property
    def days_left(self) -> int:
        return max(self.days_total - self.days_elapsed, 0)


def period_from(feed: pd.DataFrame, month: str | None = None) -> Period:
    """Derive the reporting period from the data itself."""
    dates = pd.to_datetime(feed["date"])
    as_of = dates.max().normalize()
    resolved = month or as_of.strftime("%Y-%m")
    start = pd.Timestamp(f"{resolved}-01")
    end = start + pd.offsets.MonthEnd(1)
    return Period(month=resolved, start=start, end=end.normalize(), as_of=as_of)


def _drr_for(group: pd.DataFrame, value_col: str) -> float:
    """Daily run rate from a channel's own trailing window.

    The window ends at that channel's last day with data, not at the period's
    as-of date. A channel three days behind should report the run rate it was
    actually achieving, not that rate diluted by three empty days.
    """
    if group.empty:
        return 0.0
    last = pd.to_datetime(group["date"]).max()
    window_start = last - pd.Timedelta(days=DRR_WINDOW_DAYS - 1)
    window = group[pd.to_datetime(group["date"]) >= window_start]
    if window.empty:
        return 0.0
    return float(window[value_col].sum()) / DRR_WINDOW_DAYS


def channel_table(
    feed: pd.DataFrame,
    period: Period,
    targets: pd.DataFrame | None = None,
    value_col: str = "net_value",
) -> pd.DataFrame:
    """One row per channel: MTD, run rate, projection, achievement, share."""
    if feed.empty:
        return pd.DataFrame(
            columns=[
                "channel", "units", "mtd", "drr", "projection",
                "last_data_day", "days_behind", "target", "achievement_pct", "share_pct",
            ]
        )

    frame = feed.copy()
    frame["date"] = pd.to_datetime(frame["date"])

    rows = []
    for channel, group in frame.groupby("channel"):
        last = group["date"].max()
        drr = _drr_for(group, value_col)
        mtd = float(group[value_col].sum())
        # Days left is measured from the period end, but the gap a lagging
        # channel has to make up is counted too.
        days_behind = int((period.as_of - last).days)
        projection = mtd + drr * (period.days_left + days_behind)
        rows.append(
            {
                "channel": channel,
                "units": int(group["units"].sum()),
                "mtd": round(mtd, 2),
                "drr": round(drr, 2),
                "projection": round(projection, 2),
                "last_data_day": last.strftime("%Y-%m-%d"),
                "days_behind": days_behind,
            }
        )

    table = pd.DataFrame(rows)

    if targets is not None and not targets.empty:
        tgt = targets.groupby("channel", as_index=False)["target"].sum()
        table = table.merge(tgt, on="channel", how="left")
        pro_rata = table["target"] * (period.days_elapsed / period.days_total)
        table["achievement_pct"] = (
            (table["mtd"] / pro_rata.replace(0, pd.NA)) * 100
        ).round(1)
    else:
        table["target"] = pd.NA
        table["achievement_pct"] = pd.NA

    total = table["mtd"].sum()
    table["share_pct"] = ((table["mtd"] / total) * 100).round(1) if total else 0.0
    return table.sort_values("mtd", ascending=False).reset_index(drop=True)


def date_table(feed: pd.DataFrame, value_col: str = "net_value") -> pd.DataFrame:
    """One row per day, with both readings of every measure.

    Per-day *and* running total, for each measure. They differ on every row
    in between, and a grid that carries only one of them answers half the
    questions anyone actually asks of it.
    """
    if feed.empty:
        return pd.DataFrame(columns=["date", "units", "value", "units_cum", "value_cum"])
    frame = feed.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    out = (
        frame.groupby("date", as_index=False)
        .agg(units=("units", "sum"), value=(value_col, "sum"))
        .sort_values("date")
    )
    out["units_cum"] = out["units"].cumsum()
    out["value_cum"] = out["value"].round(2).cumsum().round(2)
    out["value"] = out["value"].round(2)
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    return out.reset_index(drop=True)


def headline(channels: pd.DataFrame, period: Period) -> dict:
    """The KPI row. Every figure here is summed from the channel grid.

    Deliberately not recomputed from the raw feed: a headline that is derived
    independently of the grid beneath it is a headline that can disagree with
    it, and then nobody trusts either.
    """
    return {
        "month": period.month,
        "as_of": period.as_of.strftime("%d %b %Y"),
        "days_elapsed": period.days_elapsed,
        "days_total": period.days_total,
        "days_left": period.days_left,
        "units": int(channels["units"].sum()) if not channels.empty else 0,
        "mtd": round(float(channels["mtd"].sum()), 2) if not channels.empty else 0.0,
        "drr": round(float(channels["drr"].sum()), 2) if not channels.empty else 0.0,
        "projection": round(float(channels["projection"].sum()), 2) if not channels.empty else 0.0,
        "target": (
            round(float(channels["target"].sum()), 2)
            if not channels.empty and channels["target"].notna().any()
            else None
        ),
    }

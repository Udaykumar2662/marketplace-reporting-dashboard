"""One set of values, everywhere.

The governing rule of this repository, and the reason it exists as something
separate from a charting script:

> A figure on any grid must equal the same figure on every other grid.

The failure mode it prevents is specific and costly. A dashboard shows a
headline of one number; the channel grid underneath sums to a slightly
different one; someone in the review adds up the column and finds the gap.
From that moment the entire pack is suspect -- including every figure that
was right -- and the credibility is far harder to get back than the bug is
to fix.

Two consequences, both enforced here:

**Dropping the column that exposed the gap is not a fix.** The answer to two
numbers is one number, not one number and a blank space.

**The page proves it about itself.** Totals are recomputed from each grid at
build time and compared. If they disagree, nothing is written. A missing
dashboard is a question somebody can answer; a dashboard with two sets of
numbers is an argument that gets lost.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

TOLERANCE = 0.01  # one paisa


@dataclass
class TieOut:
    checks: list[dict] = field(default_factory=list)

    def compare(
        self,
        measure: str,
        left_name: str,
        left,
        right_name: str,
        right,
        tolerance: float = TOLERANCE,
    ) -> None:
        """Compare two independently computed figures.

        ``tolerance`` is widened only where a difference is arithmetically
        unavoidable -- a column of percentages rounded to one decimal cannot
        sum to exactly 100. It is never widened to make a real gap pass.
        """
        delta = round(float(left) - float(right), 4)
        self.checks.append(
            {
                "measure": measure,
                "left": f"{left_name} = {float(left):,.2f}",
                "right": f"{right_name} = {float(right):,.2f}",
                "delta": delta,
                "ok": abs(delta) <= tolerance,
            }
        )

    @property
    def ok(self) -> bool:
        return all(c["ok"] for c in self.checks)

    @property
    def failures(self) -> list[dict]:
        return [c for c in self.checks if not c["ok"]]

    def banner(self) -> str:
        if self.ok:
            return f"All {len(self.checks)} grids agree."
        names = ", ".join(sorted({c["measure"] for c in self.failures}))
        return f"{len(self.failures)} grid(s) disagree on: {names}"

    def render(self) -> str:
        lines = []
        for c in self.checks:
            mark = "  ok " if c["ok"] else "FAIL"
            lines.append(f"{mark}  {c['measure']:<18} {c['left']}  vs  {c['right']}")
            if not c["ok"]:
                lines.append(f"        delta {c['delta']:,.4f}")
        lines.append(f"\n{self.banner()}")
        return "\n".join(lines)


def verify(
    feed: pd.DataFrame,
    channels: pd.DataFrame,
    dates: pd.DataFrame,
    head: dict,
    value_col: str = "net_value",
) -> TieOut:
    """Recompute every headline figure from each grid and compare them."""
    tie = TieOut()

    feed_value = float(feed[value_col].sum()) if not feed.empty else 0.0
    feed_units = int(feed["units"].sum()) if not feed.empty else 0

    tie.compare("value", "source feed", feed_value, "channel grid", channels["mtd"].sum())
    tie.compare("value", "channel grid", channels["mtd"].sum(), "date grid", dates["value"].sum())
    tie.compare("value", "date grid", dates["value"].sum(), "KPI headline", head["mtd"])

    tie.compare("units", "source feed", feed_units, "channel grid", channels["units"].sum())
    tie.compare("units", "channel grid", channels["units"].sum(), "date grid", dates["units"].sum())
    tie.compare("units", "date grid", dates["units"].sum(), "KPI headline", head["units"])

    if not dates.empty:
        tie.compare(
            "running total",
            "date grid cumulative",
            dates["value_cum"].iloc[-1],
            "date grid sum",
            dates["value"].sum(),
        )

    if not channels.empty:
        # Shares are published to one decimal, so the column can legitimately
        # sum to 99.9 or 100.1. Half a point of slack, no more -- enough for
        # rounding, not enough to hide a missing channel.
        tie.compare(
            "share",
            "channel shares",
            channels["share_pct"].sum(),
            "100",
            100.0,
            tolerance=0.5,
        )

    return tie

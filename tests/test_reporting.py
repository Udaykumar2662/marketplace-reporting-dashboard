"""Tests for the reporting pack.

The emphasis is on the two things that make this repository worth having:
pacing taken from each channel's own last data day, and a tie-out that
actually refuses to publish.
"""

from __future__ import annotations

import pandas as pd
import pytest

from mrd import load, metrics, render, tieout


def feed_frame(rows):
    return pd.DataFrame(rows, columns=["date", "channel", "units", "net_value"]).assign(
        date=lambda d: pd.to_datetime(d["date"])
    )


@pytest.fixture
def feed():
    rows = []
    # Northwind reports every day for 14 days.
    for day in pd.date_range("2026-10-01", "2026-10-14"):
        rows.append([day, "Northwind", 10, 1000.0])
    # Kestrel stopped after the 7th -- it is a week behind.
    for day in pd.date_range("2026-10-01", "2026-10-07"):
        rows.append([day, "Kestrel", 5, 500.0])
    return feed_frame(rows)


@pytest.fixture
def period(feed):
    return metrics.period_from(feed)


# ------------------------------------------------------------------ pacing


def test_period_is_derived_from_the_data_not_the_clock(period):
    assert period.month == "2026-10"
    assert period.as_of == pd.Timestamp("2026-10-14")
    assert period.days_elapsed == 14
    assert period.days_total == 31


def test_run_rate_uses_each_channels_own_last_day(feed, period):
    """A stalled channel reports the rate it was achieving, not a diluted one.

    Kestrel sold 500/day for seven days then went quiet. Measured against the
    calendar its run rate would read 500*7/14 = 250. Measured from its own
    last data day it reads 500, which is the truth about that channel.
    """
    table = metrics.channel_table(feed, period).set_index("channel")
    assert table.loc["Kestrel", "drr"] == pytest.approx(500.0)
    assert table.loc["Northwind", "drr"] == pytest.approx(1000.0)


def test_days_behind_is_reported_per_channel(feed, period):
    table = metrics.channel_table(feed, period).set_index("channel")
    assert table.loc["Northwind", "days_behind"] == 0
    assert table.loc["Kestrel", "days_behind"] == 7


def test_projection_covers_the_gap_a_lagging_channel_must_make_up(feed, period):
    """Kestrel owes 7 missing days plus the 17 still to come."""
    table = metrics.channel_table(feed, period).set_index("channel")
    expected = 3500.0 + 500.0 * (period.days_left + 7)
    assert table.loc["Kestrel", "projection"] == pytest.approx(expected)


def test_shares_sum_to_one_hundred(feed, period):
    table = metrics.channel_table(feed, period)
    assert table["share_pct"].sum() == pytest.approx(100.0, abs=0.5)


def test_achievement_is_measured_against_a_pro_rata_target(feed, period):
    targets = pd.DataFrame({"channel": ["Northwind"], "target": [31000.0]})
    table = metrics.channel_table(feed, period, targets).set_index("channel")
    # 14,000 earned against 14/31 of 31,000 = 14,000. Exactly on pace.
    assert table.loc["Northwind", "achievement_pct"] == pytest.approx(100.0, abs=0.5)


def test_date_table_carries_both_readings_of_every_measure(feed):
    table = metrics.date_table(feed)
    assert list(table.columns) == ["date", "units", "value", "units_cum", "value_cum"]
    assert table["value_cum"].iloc[-1] == pytest.approx(table["value"].sum())


def test_headline_is_summed_from_the_channel_grid(feed, period):
    table = metrics.channel_table(feed, period)
    head = metrics.headline(table, period)
    assert head["mtd"] == pytest.approx(table["mtd"].sum())
    assert head["units"] == table["units"].sum()


# ----------------------------------------------------------------- tie-out


def test_tieout_passes_when_every_grid_agrees(feed, period):
    channels = metrics.channel_table(feed, period)
    dates = metrics.date_table(feed)
    head = metrics.headline(channels, period)
    assert tieout.verify(feed, channels, dates, head).ok


def test_tieout_catches_a_grid_that_has_drifted(feed, period):
    """The whole point: a planted discrepancy must be caught, not rounded away."""
    channels = metrics.channel_table(feed, period)
    dates = metrics.date_table(feed)
    head = metrics.headline(channels, period)
    dates.loc[0, "value"] += 250.0  # someone's filter silently changed a grid
    result = tieout.verify(feed, channels, dates, head)
    assert not result.ok
    assert any(c["measure"] == "value" for c in result.failures)


def test_tieout_tolerance_is_a_paisa_not_a_rupee(feed, period):
    channels = metrics.channel_table(feed, period)
    dates = metrics.date_table(feed)
    head = metrics.headline(channels, period)
    dates.loc[0, "value"] += 0.5
    assert not tieout.verify(feed, channels, dates, head).ok


def test_banner_names_the_measure_that_disagrees(feed, period):
    channels = metrics.channel_table(feed, period)
    dates = metrics.date_table(feed)
    head = metrics.headline(channels, period)
    dates.loc[0, "units"] += 3
    result = tieout.verify(feed, channels, dates, head)
    assert "units" in result.banner()


# -------------------------------------------------------------------- load


def test_feed_missing_a_required_column_is_rejected_with_the_columns_it_has(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("date,channel\n2026-10-01,Northwind\n", encoding="utf-8")
    with pytest.raises(load.FeedError) as err:
        load.read_feed(path)
    assert "units" in str(err.value)


def test_unreadable_dates_are_refused_rather_than_dropped(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text(
        "date,channel,units,net_value\nnope,Northwind,1,10\n", encoding="utf-8"
    )
    with pytest.raises(load.FeedError, match="unreadable date"):
        load.read_feed(path)


def test_a_differently_named_value_column_is_supported(tmp_path):
    path = tmp_path / "ok.csv"
    path.write_text(
        "date,channel,units,revenue\n2026-10-01,Northwind,2,99.5\n", encoding="utf-8"
    )
    frame = load.read_feed(path, value_col="revenue")
    assert frame["revenue"].iloc[0] == 99.5


# ------------------------------------------------------------------ render


def test_page_is_self_contained(feed, period):
    """No CDN, no external anything. It has to open on a locked-down laptop."""
    channels = metrics.channel_table(feed, period)
    dates = metrics.date_table(feed)
    head = metrics.headline(channels, period)
    tie = tieout.verify(feed, channels, dates, head)
    page = render.render(feed, channels, dates, head, tie, "Test Pack")

    assert "<!doctype html>" in page.lower()
    for forbidden in ("http://", "https://", "<link", "src="):
        assert forbidden not in page, f"page reaches outside itself: {forbidden}"


def test_page_states_whether_the_grids_agree(feed, period):
    channels = metrics.channel_table(feed, period)
    dates = metrics.date_table(feed)
    head = metrics.headline(channels, period)
    tie = tieout.verify(feed, channels, dates, head)
    page = render.render(feed, channels, dates, head, tie, "Test Pack")
    assert "grids agree" in page


def test_channel_names_are_escaped(period):
    """A channel named by someone else must not be able to inject markup."""
    hostile = feed_frame(
        [[pd.Timestamp("2026-10-01"), "<script>alert(1)</script>", 1, 10.0]]
    )
    p = metrics.period_from(hostile)
    channels = metrics.channel_table(hostile, p)
    dates = metrics.date_table(hostile)
    head = metrics.headline(channels, p)
    tie = tieout.verify(hostile, channels, dates, head)
    page = render.render(hostile, channels, dates, head, tie, "Test Pack")
    assert "<script>alert(1)</script>" not in page

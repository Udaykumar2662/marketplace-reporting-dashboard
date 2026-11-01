# marketplace-reporting-dashboard

Turns a daily marketplace sales feed into a self-contained HTML reporting pack —
and refuses to write the page if its own grids disagree.

One file out. No CDN, no server, no build step. It opens from a shared drive or an
email attachment on a locked-down laptop, which is where reporting packs actually get
read.

---

## Run it

```bash
pip install -e ".[dev]"
mrd sample                                        # invent a feed to try it against
mrd build --feed sample_data/sku_daily.csv \
          --targets sample_data/targets.csv
```

```
================================================================
Marketplace Reporting Pack
================================================================
  period        2026-10, data to 22 Oct 2026
  channels      4
  net MTD       3,415,175.38
  run rate      200,774.95/day
  projection    5,706,766.11

  tie-out
      ok   value          source feed = 3,415,175.38  vs  channel grid = 3,415,175.38
      ok   value          channel grid = 3,415,175.38  vs  date grid = 3,415,175.38
      ok   value          date grid = 3,415,175.38  vs  KPI headline = 3,415,175.38
      ok   units          source feed = 2,949.00  vs  channel grid = 2,949.00
      ok   units          channel grid = 2,949.00  vs  date grid = 2,949.00
      ok   units          date grid = 2,949.00  vs  KPI headline = 2,949.00
      ok   running total  date grid cumulative = 3,415,175.38  vs  date grid sum = 3,415,175.38
      ok   share          channel shares = 100.00  vs  100 = 100.00

    All 8 grids agree.

  written out/reporting_pack.html  (15 KB, self-contained)
```

The pack carries a KPI row, a daily chart with a cumulative line, a channel grid with
run rate, projection, share and achievement, and a date grid showing every measure both
per-day and as a running total. Channel chips filter all of it.

---

## The two ideas worth the repository

### 1. One set of values, everywhere

> A figure on any grid must equal the same figure on every other grid.

The failure this prevents is specific. A dashboard shows a headline; the channel grid
beneath sums to something slightly different; someone in the review adds up the column
and finds the gap. From that moment the whole pack is suspect — including every figure
that was right — and the credibility costs far more to rebuild than the bug did to fix.

Two consequences, both enforced in [`tieout.py`](src/mrd/tieout.py):

**Dropping the column that exposed the gap is not a fix.** The answer to two numbers is
one number, not one number and a blank space.

**The page proves it about itself.** Before anything is written, every headline figure
is recomputed independently from the source feed, the channel grid, the date grid and
the KPI row, and compared at one-paisa tolerance. If they disagree, `mrd build` exits
`1` and writes nothing. A missing dashboard is a question somebody can answer; a
dashboard with two sets of numbers is an argument that gets lost.

Tolerance is widened in exactly one place — a column of percentages rounded to one
decimal cannot sum to precisely 100 — and never to make a real gap pass.

The same discipline applies in the browser. Every view is computed from one embedded
array of `{date, channel, units, value}` rows, so a filtered view cannot drift from an
unfiltered one. It is correct by construction rather than by checking afterwards.

### 2. Pace comes from each channel's own last day

Channels do not all report daily. One sells every day, one uploads twice a week, one
went quiet on the 9th because an export broke.

Dividing every channel's total by the same elapsed-day count gets all three wrong, and
the error is invisible — the numbers look reasonable while the quiet channel's run rate
silently collapses.

So the run-rate window ends at **that channel's own last day with data**, and the
projection adds back the days it has to make up:

```
projection = MTD + run_rate × (days_left_in_month + days_behind)
```

A channel that sold 500/day for seven days and then went quiet reports a run rate of
500, which is the truth about that channel. Measured against the calendar it would read
250, which is the truth about nothing.

Lag is also shown, not buried: each row carries a `current` / `2d behind` / `9d behind`
chip. A reader who sees 92% achievement without being told two channels are a week
behind is being misled by a page that is technically accurate.

---

## The feed contract

Deliberately small, because a reporting layer that demands a wide bespoke schema can
only ever read one upstream:

```
date, channel, units, net_value
```

Plus, optionally, `channel, target`.

Any pipeline emitting those columns can drive this. It is the same shape as `sku_daily`
from [ecom-analytics-pipeline](https://github.com/Udaykumar2662/ecom-analytics-pipeline),
which is where the contract comes from — but nothing here depends on that project.
`--value-col` names a differently titled value column.

Bad input is refused rather than absorbed: a missing column names the columns that *are*
present, and a row with an unreadable date stops the build instead of being quietly
dropped.

---

## Commands

| Command | Does |
|---|---|
| `mrd sample` | generate a feed to try it against |
| `mrd build` | run the tie-out, then write the pack |
| `mrd check` | tie-out only, writes nothing |

Exit codes: `0` success, `1` the grids disagree, `2` bad input.

---

## Tests

```bash
python -m pytest
```

18 tests, aimed at what breaks quietly: that a stalled channel's run rate is not diluted
by its empty days, that a planted one-rupee discrepancy is caught rather than rounded
away, that a feed with an unreadable date is refused, and that the page reaches outside
itself for nothing.

One of them is a security test. The dataset is embedded inside a `<script>` block, so a
channel named `</script>` would close the tag early and execute whatever followed —
channel names come from an upstream feed and are not trustworthy. The payload escapes
`</`, and names are HTML-escaped wherever they reach `innerHTML`. The test exists
because the bug did.

---

## Layout

```
src/mrd/
    load.py      the feed contract, enforced at the door
    metrics.py   MTD, per-channel run rate, projection, achievement, share
    tieout.py    the rule, and the refusal
    render.py    one self-contained HTML file
    cli.py       three commands
scripts/
    make_sample_feed.py
tests/
```

All sample data is invented. No real company, product, customer or figure appears
anywhere in this repository.

---

**Uday Kumar Vadicharla** — Data Analyst & MIS, Hyderabad
[LinkedIn](https://www.linkedin.com/in/udaykumarvadicharla) ·
[GitHub](https://github.com/Udaykumar2662)

MIT licensed.

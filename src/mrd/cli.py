"""Command line interface.

    mrd build --feed sku_daily.csv [--targets targets.csv] [-o out/pack.html]
    mrd check --feed sku_daily.csv          tie-out only, writes nothing
    mrd sample                              generate a feed to try it against

Exit codes: 0 success, 1 the grids disagree, 2 bad input.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import load, metrics, render, tieout

BAR = "=" * 64


def _prepare(args):
    feed = load.read_feed(args.feed, args.value_col)
    targets = load.read_targets(args.targets)
    period = metrics.period_from(feed, args.month)
    channels = metrics.channel_table(feed, period, targets, args.value_col)
    dates = metrics.date_table(feed, args.value_col)
    head = metrics.headline(channels, period)
    tie = tieout.verify(feed, channels, dates, head, args.value_col)
    return feed, channels, dates, head, tie


def _cmd_build(args) -> int:
    feed, channels, dates, head, tie = _prepare(args)

    print(f"\n{BAR}\n{args.title}\n{BAR}")
    print(f"  period        {head['month']}, data to {head['as_of']}")
    print(f"  channels      {len(channels)}")
    print(f"  net MTD       {head['mtd']:,.2f}")
    print(f"  run rate      {head['drr']:,.2f}/day")
    print(f"  projection    {head['projection']:,.2f}")

    print("\n  tie-out")
    for line in tie.render().splitlines():
        print(f"    {line}")

    if not tie.ok:
        print(
            "\n  NOT WRITTEN. The grids disagree, so there is no page to trust.\n"
            "  A missing dashboard is a question somebody can answer; a dashboard\n"
            "  with two sets of numbers is an argument that gets lost."
        )
        return 1

    page = render.render(
        feed, channels, dates, head, tie, args.title, args.value_col
    )
    out = render.write(page, args.output)
    print(f"\n  written {out}  ({out.stat().st_size / 1024:.0f} KB, self-contained)")
    return 0


def _cmd_check(args) -> int:
    _, _, _, _, tie = _prepare(args)
    print(tie.render())
    return 0 if tie.ok else 1


def _cmd_sample(args) -> int:
    import importlib.util  # noqa: PLC0415

    script = Path(__file__).resolve().parents[2] / "scripts" / "make_sample_feed.py"
    spec = importlib.util.spec_from_file_location("make_sample_feed", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    feed_path, targets_path = module.make(Path(args.outdir), args.month or "2026-10")
    print(f"\n  feed     {feed_path}")
    print(f"  targets  {targets_path}")
    print(f"\n  Now run:  mrd build --feed {feed_path} --targets {targets_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mrd",
        description="Turn a daily marketplace sales feed into a self-contained "
        "HTML reporting pack that proves its own totals agree.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--feed", required=True, help="CSV: date, channel, units, <value>")
        p.add_argument("--targets", default=None, help="CSV: channel, target")
        p.add_argument("--value-col", default="net_value", help="value column name")
        p.add_argument("--month", default=None, help="override the period, YYYY-MM")

    p_build = sub.add_parser("build", help="write the reporting pack")
    common(p_build)
    p_build.add_argument("-o", "--output", default="out/reporting_pack.html")
    p_build.add_argument("--title", default="Marketplace Reporting Pack")

    p_check = sub.add_parser("check", help="run the tie-out only; write nothing")
    common(p_check)

    p_sample = sub.add_parser("sample", help="generate a feed to try this against")
    p_sample.add_argument("--outdir", default="sample_data")
    p_sample.add_argument("--month", default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {"build": _cmd_build, "check": _cmd_check, "sample": _cmd_sample}
    try:
        return handlers[args.command](args)
    except load.FeedError as exc:
        print(f"\n  error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

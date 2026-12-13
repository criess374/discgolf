"""Command line interface: ``udisc-stats EXPORT.csv``."""

from __future__ import annotations

import argparse
import logging
import sys

from . import __version__
from .data import default_player, layout_counts, load_scorecards
from .report import make_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="udisc-stats", description="Plots from a UDisc scorecard export (CSV)."
    )
    parser.add_argument("export", help="UDisc scorecard CSV")
    parser.add_argument("-o", "--output-dir", default=".", help="where the PNGs go (default .)")
    parser.add_argument("--player", help="player name (default: the one with most rounds)")
    parser.add_argument("--layout", help="layout name (default: most played in the last 12 months)")
    parser.add_argument("--course", help="course name, if the layout name exists on several courses")
    parser.add_argument("--window", type=int, default=10, help="rounds in the rolling mean (default 10)")
    parser.add_argument("--list-layouts", action="store_true", help="list the player's layouts and exit")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    level = logging.WARNING if args.verbose == 0 else logging.INFO if args.verbose == 1 else logging.DEBUG
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")
    try:
        if args.list_layouts:
            rounds = load_scorecards(args.export)
            player = args.player or default_player(rounds)
            print(f"layouts of {player}:")
            print(layout_counts(rounds, player).to_string(index=False))
            return 0
        report = make_report(
            args.export, args.output_dir, player=args.player, layout=args.layout,
            course=args.course, window=args.window,
        )
    except (ValueError, FileNotFoundError) as exc:
        if args.verbose >= 2:
            raise
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"{report.summary()}\nlayout: {report.layout.label}")
    for name, path in report.outputs.items():
        print(f"{name}: {path}")
    for name, reason in report.skipped.items():
        print(f"skipped {name}: {reason}", file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

"""Make all plots for one export in one call: what the CLI does."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from . import plots
from .data import (
    Layout,
    default_player,
    find_layout,
    layout_rounds,
    load_scorecards,
    pick_layout,
)

log = logging.getLogger(__name__)


@dataclass
class Report:
    player: str
    layout: Layout
    rounds: pd.DataFrame  # all rounds of the player
    outputs: dict[str, Path] = field(default_factory=dict)
    skipped: dict[str, str] = field(default_factory=dict)

    def summary(self) -> str:
        """One-line description of the latest round."""
        last = self.rounds.iloc[-1]
        score = "" if pd.isna(last["Score"]) else f" {int(last['Score']):+d}"
        return (
            f"{len(self.rounds)} rounds by {self.player}; last: {last['Date']:%d.%m.%Y} "
            f"{last['CourseName']} – {last['LayoutName']}{score}"
        )


def make_report(
    export: str | Path,
    output_dir: str | Path,
    *,
    player: str | None = None,
    layout: str | None = None,
    course: str | None = None,
    today: date | datetime | None = None,
    window: int = 10,
) -> Report:
    """Write all plots for ``export`` (a UDisc scorecard CSV) into ``output_dir``.

    ``player`` defaults to the player with most rounds; ``layout`` to the
    layout that player played most in the last 12 months. Plots without data
    are skipped and listed in ``Report.skipped``.
    """
    rounds = load_scorecards(export)
    player = player or default_player(rounds)
    own = rounds[rounds["PlayerName"] == player].reset_index(drop=True)
    if own.empty:
        raise ValueError(f"no rounds for player {player!r} in {export}")
    chosen = find_layout(own, layout, course) if layout else pick_layout(rounds, player, today)
    selected = layout_rounds(rounds, player, chosen)
    complete = selected[selected["Complete"]].reset_index(drop=True)
    log.info("player %s, layout %s: %d rounds (%d complete)", player, chosen.label,
             len(selected), len(complete))

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    report = Report(player=player, layout=chosen, rounds=own)
    jobs = {
        "score_vs_date": lambda: plots.score_vs_date(complete, chosen, out / "score_vs_date.png", window),
        "score_vs_round": lambda: plots.score_vs_round(complete, chosen, out / "score_vs_round.png", window),
        "boxplot_yearly": lambda: plots.boxplot_yearly(complete, chosen, out / "boxplot_yearly.png"),
        "boxplot_season": lambda: plots.boxplot_season(complete, chosen, out / "boxplot_season.png"),
        "rating": lambda: plots.rating(own, out / "udisc_rating.png"),
        "all_rounds": lambda: plots.all_rounds(own, player, out / "allrounds.png"),
        "cumulative": lambda: plots.cumulative_holes(own, out / "cumulative.png", today),
    }
    for name, job in jobs.items():
        try:
            report.outputs[name] = job()
        except ValueError as exc:
            log.warning("skipping %s: %s", name, exc)
            report.skipped[name] = str(exc)
    for path in plots.holes(selected, chosen, out, window):
        report.outputs[path.stem] = path
    return report

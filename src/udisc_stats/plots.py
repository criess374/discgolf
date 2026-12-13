"""Plots of a player's UDisc rounds. Each function writes one PNG and returns its path."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime
from importlib import resources
from pathlib import Path

import matplotlib.style as mstyle
import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from .data import Layout, layout_holes
from .marker import basket_marker

STYLE = str(resources.files("udisc_stats").joinpath("styles/paper.mplstyle"))
SEASONS = {12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring", 5: "Spring",
           6: "Summer", 7: "Summer", 8: "Summer", 9: "Fall", 10: "Fall", 11: "Fall"}
SEASON_ORDER = ["Spring", "Summer", "Fall", "Winter"]


def _marker_style() -> dict:
    return {"marker": basket_marker(), "markersize": 15, "markeredgewidth": 0.1, "linewidth": 1}


@contextmanager
def _figure(path: str | Path, figsize=(8, 5)):
    """Figure with the bundled style; saved to ``path`` when the block ends."""
    with mstyle.context(STYLE):
        fig = Figure(figsize=figsize)  # no pyplot: headless, no global state
        yield fig, fig.subplots()
        fig.savefig(path)


def _require(frame: pd.DataFrame, what: str) -> None:
    if frame.empty:
        raise ValueError(f"no rounds to plot for {what}")


def _trend(ax, x: np.ndarray, y: np.ndarray, color: str) -> None:
    if len(x) >= 2 and np.ptp(x) > 0:
        slope, intercept = np.polyfit(x, y, deg=1)
        ax.plot(x, intercept + slope * x, color=color, lw=2.5, label="linear trend")


def score_vs_date(complete: pd.DataFrame, layout: Layout, path, window: int = 10) -> Path:
    """Score (+/- par) of every complete round on the layout over time, with rolling mean."""
    _require(complete, layout.label)
    rolling = complete["Score"].rolling(window, center=True).mean()
    with _figure(path) as (fig, ax):
        ax.plot(complete["Date"], complete["Score"], label="single rounds", **_marker_style())
        ax.plot(complete["Date"], rolling, label="rolling mean", **_marker_style())
        ax.axhline(0)
        ax.legend()
        ax.set_ylabel("Score")
        ax.set_title(layout.label)
    return Path(path)


def score_vs_round(complete: pd.DataFrame, layout: Layout, path, window: int = 10) -> Path:
    """Score per round number: bars (orange over par, blue under), rolling mean, linear trend."""
    _require(complete, layout.label)
    x = np.arange(len(complete))
    score = complete["Score"].to_numpy(dtype=float)
    rolling = complete["Score"].rolling(window, center=True).mean()
    with _figure(path) as (fig, ax):
        ax.bar(x, score, color=np.where(score > 0, "C1", "C0"), alpha=0.5, width=0.8)
        ax.plot(x, score, label="single round", **_marker_style())
        ax.plot(x, rolling, c="C2", label="rolling mean", **_marker_style())
        ax.axhline(0)
        _trend(ax, x, score, "C3")
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.legend()
        ax.set_ylabel("Score")
        ax.set_xlabel("# rounds")
        ax.set_title(layout.label)
    return Path(path)


def holes(selected: pd.DataFrame, layout: Layout, output_dir, window: int = 10) -> list[Path]:
    """One plot per hole: strokes in every round the hole was played (``score_hole<N>.png``)."""
    _require(selected, layout.label)
    paths = []
    for hole in layout_holes(selected):
        played = selected[selected[hole] > 0].reset_index(drop=True)
        if played.empty:
            continue
        x = np.arange(len(played))
        strokes = played[hole].to_numpy(dtype=float)
        number = hole.removeprefix("Hole")
        path = Path(output_dir) / f"score_hole{number}.png"
        with _figure(path) as (fig, ax):
            ax.plot(x, strokes, label="single rounds", **_marker_style())
            ax.plot(x, played[hole].rolling(window, center=True).mean(), label="rolling mean",
                    **_marker_style())
            _trend(ax, x, strokes, "C2")
            ax.legend()
            ax.set_ylabel("Score")
            ax.set_xlabel("round")
            ax.set_title(f"{layout.label} Hole {number}")
        paths.append(path)
    return paths


def _boxplot(ax, groups: dict, color: str | None = None) -> None:
    positions = np.arange(1, len(groups) + 1)
    parts = ax.boxplot(list(groups.values()), positions=positions, patch_artist=True)
    for box in parts["boxes"]:
        box.set_facecolor(color or "C0")
        box.set_alpha(0.6)
    ax.set_xticks(positions, [str(k) for k in groups])


def boxplot_yearly(complete: pd.DataFrame, layout: Layout, path) -> Path:
    """Distribution of complete-round scores on the layout per year."""
    _require(complete, layout.label)
    groups = {year: g["Score"].dropna().to_numpy() for year, g in complete.groupby(complete["Date"].dt.year)}
    with _figure(path) as (fig, ax):
        _boxplot(ax, groups)
        ax.set_ylabel("Score")
        ax.set_xlabel("year")
        ax.set_title(layout.label)
    return Path(path)


def boxplot_season(complete: pd.DataFrame, layout: Layout, path) -> Path:
    """Distribution of complete-round scores on the layout per meteorological season."""
    _require(complete, layout.label)
    season = complete["Date"].dt.month.map(SEASONS)
    groups = {s: complete.loc[season == s, "Score"].dropna().to_numpy()
              for s in SEASON_ORDER if (season == s).any()}
    with _figure(path) as (fig, ax):
        _boxplot(ax, groups)
        ax.set_ylabel("Score")
        ax.set_xlabel("season")
        ax.set_title(layout.label)
    return Path(path)


def rating(player_rounds: pd.DataFrame, path) -> Path:
    """UDisc round ratings per year, all courses."""
    rated = player_rounds[player_rounds["RoundRating"].notna()]
    _require(rated, "round ratings")
    groups = {year: g["RoundRating"].to_numpy() for year, g in rated.groupby(rated["Date"].dt.year)}
    with _figure(path) as (fig, ax):
        _boxplot(ax, groups, color="C2")
        ax.set_ylabel("RoundRating")
        ax.set_xlabel("year")
    return Path(path)


def all_rounds(player_rounds: pd.DataFrame, player: str, path, min_rounds: int = 3) -> Path:
    """Score over time on every layout with at least ``min_rounds`` complete rounds."""
    complete = player_rounds[player_rounds["Complete"]]
    groups = [g for _, g in complete.groupby(["CourseName", "LayoutName"]) if len(g) >= min_rounds]
    if not groups:
        raise ValueError(f"no layout with at least {min_rounds} complete rounds")
    with _figure(path) as (fig, ax):
        for g in sorted(groups, key=len, reverse=True):
            label = f"{g['CourseName'].iloc[0]}  {g['LayoutName'].iloc[0]}"
            ax.plot(g["Date"], g["Score"], label=label, **_marker_style())
        ax.axhline(0)
        ax.legend()
        ax.set_ylabel("Score")
        ax.set_title(f"All rounds by {player}")
    return Path(path)


def cumulative_holes(player_rounds: pd.DataFrame, path, today: date | datetime | None = None) -> Path:
    """Holes played per year, accumulated over the day of the year (all courses)."""
    _require(player_rounds, "cumulative holes")
    current_year = (pd.Timestamp(today) if today else pd.Timestamp.now()).year
    with _figure(path, figsize=(4, 4)) as (fig, ax):
        for year, g in player_rounds.groupby(player_rounds["Date"].dt.year):
            day = g["Date"].dt.dayofyear.to_numpy()
            total = g["Played"].cumsum().to_numpy()
            line = ax.step(day, total, label=year, where="post")[0]
            if year != current_year:
                ax.step([day[-1], 365], [total[-1], total[-1]], color=line.get_color())
        ax.set_xlabel("Day of year")
        ax.set_ylabel("Cumulative holes played")
        ax.legend()
        ax.set_xlim([0, 366])
        ax.set_ylim([0, ax.get_ylim()[1]])
        fig.tight_layout()
    return Path(path)

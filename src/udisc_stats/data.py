"""Read a UDisc scorecard export and pick the player and layout to analyse."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

PAR = "Par"
MAX_HOLES = 27
HOLES = [f"Hole{i}" for i in range(1, MAX_HOLES + 1)]
KEY = ["CourseName", "LayoutName", "Date"]


@dataclass(frozen=True)
class Layout:
    course: str
    layout: str

    @property
    def label(self) -> str:
        return f"{self.course} – {self.layout}"


def _parse_dates(values: pd.Series) -> pd.Series:
    """UDisc writes ``2026-10-18 1757+0200`` (new) or ``2023-03-26 10:32`` (old).

    The offset is dropped: what matters is the local time the round was played.
    """
    text = values.astype(str).str.strip()
    new = pd.to_datetime(text.str[:15], format="%Y-%m-%d %H%M", errors="coerce")
    old = pd.to_datetime(text.str[:16], format="%Y-%m-%d %H:%M", errors="coerce")
    parsed = new.fillna(old)
    bad = text[parsed.isna()]
    if not bad.empty:
        raise ValueError(f"unrecognised round dates, e.g. {bad.iloc[0]!r}")
    return parsed


def load_scorecards(path: str | Path) -> pd.DataFrame:
    """One row per player and round, sorted by date.

    Columns: ``PlayerName, CourseName, LayoutName, Date, Total, Score`` (the
    ``+/-`` column), ``RoundRating`` (NaN if the export has none), ``Hole1``
    ... ``Hole27`` (NaN = hole not on the layout, 0 = not played),
    ``Holes`` (holes on the layout, from the round's Par row), ``Played``
    (holes with a score) and ``Complete`` (every hole of the layout played).
    """
    frame = pd.read_csv(path, encoding="utf-8-sig")
    date_column = "StartDate" if "StartDate" in frame.columns else "Date"
    required = ["PlayerName", "CourseName", "LayoutName", date_column, "Total", "+/-"]
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise ValueError(f"{path}: not a UDisc scorecard export, missing {missing}")

    frame["Date"] = _parse_dates(frame[date_column])
    for hole in HOLES:
        frame[hole] = pd.to_numeric(frame[hole], errors="coerce") if hole in frame else np.nan
    if "RoundRating" not in frame.columns:
        frame["RoundRating"] = np.nan
    frame = frame.rename(columns={"+/-": "Score"})
    for column in ("PlayerName", "CourseName", "LayoutName"):
        frame[column] = frame[column].astype(str).str.strip()

    is_par = frame["PlayerName"] == PAR
    pars = frame.loc[is_par, KEY + HOLES].drop_duplicates(KEY)
    rounds = frame.loc[~is_par].merge(pars, on=KEY, how="left", suffixes=("", "_par"))

    par_cols = [f"{h}_par" for h in HOLES]
    on_layout = rounds[par_cols].notna().to_numpy()
    no_par_row = ~on_layout.any(axis=1)
    # Without a Par row, fall back to the holes that have any entry.
    on_layout[no_par_row] = rounds.loc[no_par_row, HOLES].notna().to_numpy()
    scores = rounds[HOLES].to_numpy(dtype=float)
    played = on_layout & (np.nan_to_num(scores) > 0)

    rounds["Holes"] = on_layout.sum(axis=1)
    rounds["Played"] = played.sum(axis=1)
    rounds["Complete"] = (rounds["Holes"] > 0) & (rounds["Played"] == rounds["Holes"])
    rounds["Score"] = pd.to_numeric(rounds["Score"], errors="coerce")
    rounds["Total"] = pd.to_numeric(rounds["Total"], errors="coerce")
    rounds["RoundRating"] = pd.to_numeric(rounds["RoundRating"], errors="coerce")

    columns = ["PlayerName", "CourseName", "LayoutName", "Date", "Total", "Score", "RoundRating",
               *HOLES, "Holes", "Played", "Complete"]
    return rounds[columns].sort_values("Date", kind="mergesort").reset_index(drop=True)


def default_player(rounds: pd.DataFrame) -> str:
    """The player with the most rounds: in a personal export, its owner."""
    if rounds.empty:
        raise ValueError("the export contains no rounds")
    return rounds["PlayerName"].value_counts().index[0]


def layout_counts(rounds: pd.DataFrame, player: str) -> pd.DataFrame:
    """Rounds and last round date per layout for one player, most played first."""
    own = rounds[rounds["PlayerName"] == player]
    counts = own.groupby(["CourseName", "LayoutName"]).agg(
        rounds=("Date", "size"), complete=("Complete", "sum"), last=("Date", "max")
    )
    return counts.sort_values(["rounds", "last"], ascending=False).reset_index()


def pick_layout(
    rounds: pd.DataFrame,
    player: str,
    today: date | datetime | None = None,
    months: int = 12,
) -> Layout:
    """Layout the player played most in the last ``months`` months.

    Ties go to the most recently played layout. Without rounds in that
    period, the most played layout overall is used.
    """
    own = rounds[rounds["PlayerName"] == player]
    if own.empty:
        raise ValueError(f"no rounds for player {player!r}")
    since = pd.Timestamp(today or date.today()) - pd.DateOffset(months=months)
    recent = own[own["Date"] >= since]
    if recent.empty:
        log.info("no rounds since %s, using the most played layout overall", since.date())
        recent = own
    top = layout_counts(recent, player).iloc[0]
    return Layout(top["CourseName"], top["LayoutName"])


def find_layout(rounds: pd.DataFrame, layout: str, course: str | None = None) -> Layout:
    """Resolve a layout name (and optional course name) as given by the user."""
    matches = rounds[["CourseName", "LayoutName"]].drop_duplicates()
    matches = matches[matches["LayoutName"].str.casefold() == layout.casefold()]
    if course is not None:
        matches = matches[matches["CourseName"].str.casefold() == course.casefold()]
    if matches.empty:
        raise ValueError(f"no layout {layout!r}" + (f" on course {course!r}" if course else ""))
    if len(matches) > 1:
        courses = ", ".join(matches["CourseName"])
        raise ValueError(f"layout {layout!r} exists on several courses ({courses}); give the course too")
    row = matches.iloc[0]
    return Layout(row["CourseName"], row["LayoutName"])


def layout_rounds(rounds: pd.DataFrame, player: str, layout: Layout) -> pd.DataFrame:
    """All rounds of one player on one layout, in date order."""
    selected = rounds[
        (rounds["PlayerName"] == player)
        & (rounds["CourseName"] == layout.course)
        & (rounds["LayoutName"] == layout.layout)
    ]
    return selected.reset_index(drop=True)


def layout_holes(selected: pd.DataFrame) -> list[str]:
    """Hole columns that belong to the layout (have a par in any of its rounds)."""
    return [h for h in HOLES if selected[h].notna().any()]

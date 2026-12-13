"""Generate tests/fixtures/scorecards.csv: a made-up UDisc export.

    python tests/fixtures/make_scorecards.py

Fictional players and courses, current UDisc column format (StartDate like
``2026-05-03 1405+0200``, a Par row per round, 0 = hole not played).
"""

from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
MAX_HOLES = 27
COURSES = {
    ("Lakeside Park", "Main"): [3, 3, 4, 3, 3, 3, 4, 3, 3],  # 9 holes, par 29
    ("Hill Top", "Short"): [3, 3, 3, 3, 3, 3],  # 6 holes, par 18
    ("Old Mill", "Main"): [3, 4, 3, 3, 3, 3],  # same layout name as Lakeside Park
}
HEADER = ["PlayerName", "CourseName", "LayoutName", "StartDate", "EndDate", "Total", "+/-",
          "RoundRating"] + [f"Hole{i}" for i in range(1, MAX_HOLES + 1)]


def stamp(moment: datetime) -> str:
    offset = "+0200" if 4 <= moment.month <= 10 else "+0100"
    return moment.strftime("%Y-%m-%d %H%M") + offset


def round_rows(rng, course, layout, start, players, incomplete=False):
    pars = COURSES[(course, layout)]
    end = start + timedelta(minutes=12 * len(pars))
    blank = [""] * (MAX_HOLES - len(pars))
    rows = [["Par", course, layout, stamp(start), stamp(end), sum(pars), "", "", *pars, *blank]]
    for name, skill in players:
        scores = [max(2, p + rng.choice([-1, 0, 0, 0, 1, 1]) - (skill if rng.random() < 0.2 else 0))
                  for p in pars]
        if incomplete:
            scores[-1] = 0
        total = sum(scores)
        diff = total - sum(p for p, s in zip(pars, scores, strict=True) if s > 0)
        rating = rng.randint(150, 260) if layout != "Short" else ""
        rows.append([name, course, layout, stamp(start), stamp(end), total, diff, rating, *scores, *blank])
    return rows


def main() -> None:
    rng = random.Random(42)
    rows = [HEADER]
    start = datetime(2024, 3, 2, 10, 0)
    for week in range(40):  # 2024-03 .. 2024-12: mostly Lakeside Park
        day = start + timedelta(days=7 * week)
        course = ("Lakeside Park", "Main") if week % 4 else ("Old Mill", "Main")
        players = [("Alex", 1)] + ([("Sam", 0)] if week % 3 == 0 else [])
        rows += round_rows(rng, *course, day, players, incomplete=(week == 5))
    for i, month in enumerate([2, 4, 5, 6, 7]):  # 2025-2026: few rounds, a tie in the last year
        rows += round_rows(rng, "Hill Top", "Short", datetime(2025, month, 10, 17, 30), [("Alex", 1)])
        if i < 3:
            rows += round_rows(rng, "Lakeside Park", "Main", datetime(2026, month, 3, 14, 5), [("Alex", 1)])
    with open(HERE / "scorecards.csv", "w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(rows)


if __name__ == "__main__":
    main()

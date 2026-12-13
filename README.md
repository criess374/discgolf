# udisc-stats

Plots and statistics from a [UDisc](https://udisc.com) scorecard export: how your
scores develop on a course, hole by hole, per year and season, your UDisc round
ratings, and how many holes you play per year.

## Install

```bash
pip install git+https://github.com/criess374/discgolf.git   # or, from a checkout:
pip install -e ".[dev]"                                       # includes pytest and ruff
```

Requires Python 3.10 or newer.

## Get your data

In the UDisc app, export your scorecards as CSV and copy the file to your
computer. The exact menu depends on the app version; look for an export
option under your scorecards or account settings. Both the current format
(`StartDate`, `RoundRating`) and older exports (`Date`) work.

## Usage

```bash
udisc-stats "UDisc Scorecards.csv" -o plots/
```

By default:

- the **player** is the one with the most rounds in the export, which is usually you;
- the **layout** for the course plots is the one that player played most in
  the last 12 months. Ties go to the more recently played layout. If there
  were no rounds in the last 12 months, the most played layout overall is used.

To choose them yourself:

```bash
udisc-stats export.csv --list-layouts                 # what's in the export
udisc-stats export.csv --player Kim --layout "Main" --course "Lakeside Park"
```

`--course` is only needed when several courses have a layout with that name.
`--window` sets how many rounds the rolling mean spans (default 10).

## Plots

| File | Shows |
|---|---|
| `score_vs_date.png` | Score against par for each complete round on the layout, over time, with rolling mean |
| `score_vs_round.png` | The same by round number, with bars and a linear trend |
| `score_hole<N>.png` | Strokes on each hole of the layout, in every round where you played it |
| `boxplot_yearly.png`, `boxplot_season.png` | Score distribution on the layout per year and per meteorological season |
| `udisc_rating.png` | UDisc round ratings per year, across all courses |
| `allrounds.png` | Score over time on every layout with at least 3 complete rounds |
| `cumulative.png` | Holes played per year, accumulated over the day of the year |

A round is **complete** when every hole of the layout has a score. UDisc
stores holes you skipped as 0, and the holes of the layout are taken from the
round's `Par` row. Plots without enough data are skipped with a note, for
example when the export has no round ratings.

## Python API

```python
from udisc_stats import load_scorecards, make_report

rounds = load_scorecards("export.csv")        # one row per player and round
report = make_report("export.csv", "plots/")  # same defaults as the CLI
report.layout, report.outputs, report.summary()
```

`load_scorecards` returns a DataFrame with `PlayerName, CourseName,
LayoutName, Date, Total, Score, RoundRating, Hole1..Hole27, Holes, Played,
Complete`. The plot functions are in `udisc_stats.plots`.

## Development

```bash
pip install -e ".[dev]"
ruff check .
pytest
```

The tests use a made-up export in `tests/fixtures/scorecards.csv`, with
fictional players and courses, created by `tests/fixtures/make_scorecards.py`.
CI (GitHub Actions) runs lint and tests on Python 3.10–3.13.

## License

© 2026 criess ([criess374](https://github.com/criess374)).
Licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/):
you may use, share and adapt this code for non-commercial purposes, with
attribution, and adaptations must be shared under the same license. See
[LICENSE](LICENSE). Commercial use requires the author's permission.

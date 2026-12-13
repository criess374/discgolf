from pathlib import Path

import matplotlib.image as mpimg
import pandas as pd
import pytest

from udisc_stats import (
    Layout,
    default_player,
    find_layout,
    layout_counts,
    layout_rounds,
    load_scorecards,
    make_report,
    pick_layout,
)
from udisc_stats import cli as cli_module

EXPORT = Path(__file__).parent / "fixtures" / "scorecards.csv"
LAKESIDE = Layout("Lakeside Park", "Main")


@pytest.fixture(scope="module")
def rounds():
    return load_scorecards(EXPORT)


# --- loading --------------------------------------------------------------------------------


def test_load_excludes_par_rows_and_sorts(rounds):
    assert "Par" not in set(rounds["PlayerName"])
    assert rounds["Date"].is_monotonic_increasing
    assert len(rounds) == 62


def test_dates_keep_local_time_and_ignore_offset(rounds):
    # "2026-05-03 1405+0200" -> 14:05 local
    assert pd.Timestamp("2026-05-03 14:05") in set(rounds["Date"])


def test_holes_and_completeness_come_from_the_par_row(rounds):
    lakeside = layout_rounds(rounds, "Alex", LAKESIDE)
    assert (lakeside["Holes"] == 9).all()
    hill_top = layout_rounds(rounds, "Alex", Layout("Hill Top", "Short"))
    assert (hill_top["Holes"] == 6).all()
    incomplete = rounds[~rounds["Complete"]]
    assert len(incomplete) == 1
    assert incomplete.iloc[0]["Played"] == incomplete.iloc[0]["Holes"] - 1


def test_old_export_format(tmp_path):
    path = tmp_path / "old.csv"
    path.write_text(
        "PlayerName,CourseName,LayoutName,Date,Total,+/-,Hole1,Hole2,Hole3\n"
        "Par,Park,Main,2023-03-26 10:32,9,,3,3,3\n"
        "Kim,Park,Main,2023-03-26 10:32,8,-1,3,2,3\n"
    )
    loaded = load_scorecards(path)
    assert loaded.iloc[0]["Date"] == pd.Timestamp("2023-03-26 10:32")
    assert loaded.iloc[0]["Complete"]
    assert loaded["RoundRating"].isna().all()


def test_not_a_udisc_export(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="not a UDisc"):
        load_scorecards(path)


# --- choosing player and layout -------------------------------------------------------------


def test_default_player_is_the_one_with_most_rounds(rounds):
    assert default_player(rounds) == "Alex"


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        ("2026-12-01", LAKESIDE),  # 3 rounds in 2026, nothing else
        ("2026-03-01", Layout("Hill Top", "Short")),  # 4 recent rounds beat the all-time favourite
        ("2030-01-01", LAKESIDE),  # nothing in the last year: most played overall
    ],
)
def test_pick_layout_most_played_in_last_12_months(rounds, today, expected):
    assert pick_layout(rounds, "Alex", today) == expected


def test_pick_layout_tie_goes_to_most_recent():
    frame = pd.DataFrame({
        "PlayerName": ["A"] * 4,
        "CourseName": ["X", "X", "Y", "Y"],
        "LayoutName": ["L"] * 4,
        "Date": pd.to_datetime(["2026-01-01", "2026-02-01", "2026-03-01", "2026-01-15"]),
        "Complete": [True] * 4,
    })
    assert pick_layout(frame, "A", "2026-06-01") == Layout("Y", "L")


def test_find_layout_needs_course_when_ambiguous(rounds):
    with pytest.raises(ValueError, match="several courses"):
        find_layout(rounds, "Main")
    assert find_layout(rounds, "main", "old mill") == Layout("Old Mill", "Main")
    assert find_layout(rounds, "Short") == Layout("Hill Top", "Short")


def test_layout_counts(rounds):
    counts = layout_counts(rounds, "Alex")
    assert counts.iloc[0]["LayoutName"] == "Main" and counts.iloc[0]["rounds"] == 33


# --- report ----------------------------------------------------------------------------------


def test_report_writes_all_plots(tmp_path):
    report = make_report(EXPORT, tmp_path, today="2026-12-01")
    assert report.player == "Alex"
    assert report.layout == LAKESIDE
    expected = {"score_vs_date", "score_vs_round", "boxplot_yearly", "boxplot_season", "rating",
                "all_rounds", "cumulative"} | {f"score_hole{i}" for i in range(1, 10)}
    assert set(report.outputs) == expected
    assert not report.skipped
    for path in report.outputs.values():
        assert path.exists() and path.stat().st_size > 10_000
    height, width = mpimg.imread(report.outputs["score_vs_round"]).shape[:2]
    assert width > height
    assert report.summary().startswith("48 rounds by Alex; last: 03.05.2026 Lakeside Park – Main")


def test_report_for_other_player_and_explicit_layout(tmp_path):
    report = make_report(EXPORT, tmp_path, player="Sam", layout="Main", course="Old Mill")
    assert report.layout == Layout("Old Mill", "Main")
    assert {f"score_hole{i}" for i in range(1, 7)} <= set(report.outputs)
    assert "score_hole7" not in report.outputs  # Old Mill has 6 holes


def test_report_skips_plots_without_data(tmp_path):
    path = tmp_path / "one_round.csv"
    path.write_text(
        "PlayerName,CourseName,LayoutName,StartDate,EndDate,Total,+/-,RoundRating,Hole1,Hole2\n"
        "Par,Park,Main,2026-05-01 1000+0200,2026-05-01 1030+0200,6,,,3,3\n"
        "Kim,Park,Main,2026-05-01 1000+0200,2026-05-01 1030+0200,5,-1,,2,3\n"
    )
    report = make_report(path, tmp_path / "out", today="2026-06-01")
    assert set(report.skipped) == {"rating", "all_rounds"}  # no ratings, < 3 rounds per layout
    assert "score_vs_round" in report.outputs


def test_unknown_player(tmp_path):
    with pytest.raises(ValueError, match="Nobody"):
        make_report(EXPORT, tmp_path, player="Nobody")


# --- CLI -------------------------------------------------------------------------------------


def test_cli_end_to_end(tmp_path, capsys):
    assert cli_module.main([str(EXPORT), "-o", str(tmp_path), "--layout", "Short"]) == 0
    out = capsys.readouterr().out
    assert "layout: Hill Top – Short" in out
    assert (tmp_path / "score_vs_round.png").exists()


def test_cli_list_layouts(capsys):
    assert cli_module.main([str(EXPORT), "--list-layouts"]) == 0
    assert "Lakeside Park" in capsys.readouterr().out


def test_cli_error_without_traceback(tmp_path, capsys):
    assert cli_module.main([str(EXPORT), "--layout", "Main"]) == 1
    assert "several courses" in capsys.readouterr().err

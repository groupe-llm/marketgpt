from datetime import UTC, date, datetime

import pandas as pd
import pytest
from marketgpt_market_data import collect
from marketgpt_market_data.api import _load_series

SESSIONS = [date(2025, 11, d) for d in (24, 25, 26, 28)]  # 27 = Thanksgiving, 28 = séance écourtée


def frame(sessions=SESSIONS):
    rows = [[100.0 + i, 102.0 + i, 99.0 + i, 101.0 + i, 101.0 + i, 1000] for i in range(4)]
    rows = rows[: len(sessions)]
    df = pd.DataFrame(rows, index=sessions, columns=collect.COLUMNS)
    df.index.name = "session"
    return df


def test_clean_frame_has_no_problem():
    assert collect.check(frame()) == []


def test_missing_session_is_reported():
    problems = collect.check(frame([SESSIONS[0], SESSIONS[2], SESSIONS[3]]))
    assert any("absentes" in p for p in problems)


def test_inconsistent_high_is_reported():
    df = frame()
    df.loc[SESSIONS[1], "High"] = 50.0
    assert any("High/Low" in p for p in collect.check(df))


def test_available_at_follows_early_close():
    assert collect.available_at(SESSIONS[3]).hour == 13  # lendemain de Thanksgiving
    assert collect.available_at(SESSIONS[0]).isoformat() == "2025-11-24T16:10:00-05:00"


def test_live_bar_is_dropped_before_close():
    now = datetime(2025, 11, 28, 17, 0, tzinfo=UTC)  # 12h à New York
    assert list(collect.drop_incomplete(frame(), now).index) == SESSIONS[:3]


def test_tape_matches_lab_format():
    tape_module = pytest.importorskip("marketgpt_eval.tape")
    feed = tape_module.Tape.model_validate(
        collect.to_tape(frame(), SESSIONS[0], SESSIONS[-1], version="test")
    )
    assert [b.session for b in feed.bars] == SESSIONS
    assert feed.snapshot(SESSIONS[-1])["history"][-1]["close"] == 104.0


def test_real_series_reads_csv(tmp_path, monkeypatch):
    path = tmp_path / "spy.csv"
    frame().to_csv(path)
    monkeypatch.setenv("MARKETGPT_SPY_CSV", str(path))
    assert _load_series("SPY", date(2025, 11, 26)) == [
        (SESSIONS[0], 101.0),
        (SESSIONS[1], 102.0),
        (SESSIONS[2], 103.0),
    ]


def test_market_data_reads_the_collected_csv(tmp_path, monkeypatch):
    from marketgpt_market_data.api import get_market_data

    path = tmp_path / "spy.csv"
    frame().to_csv(path)
    monkeypatch.setenv("MARKETGPT_SPY_CSV", str(path))
    with pytest.raises(ValueError, match="au moins"):  # lit bien ce CSV : 4 séances < 51
        get_market_data("SPY", SESSIONS[-1])


def test_missing_csv_explains_how_to_collect(tmp_path, monkeypatch):
    from marketgpt_market_data.api import get_market_data

    monkeypatch.setenv("MARKETGPT_SPY_CSV", str(tmp_path / "absent.csv"))
    with pytest.raises(FileNotFoundError, match="marketgpt_market_data.collect"):
        get_market_data("SPY", SESSIONS[-1])


def test_archive_rejects_truncated_edges_and_splits():
    with pytest.raises(ValueError, match="Couverture"):
        collect.to_tape(frame().iloc[1:], SESSIONS[0], SESSIONS[-1], "test")
    df = frame()
    df["Stock Splits"] = [0, 0, 2, 0]
    with pytest.raises(ValueError, match="Split"):
        collect.to_tape(df, SESSIONS[0], SESSIONS[-1], "test")

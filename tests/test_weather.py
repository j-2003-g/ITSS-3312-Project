# test_weather.py
# Tests for src/weather.py.
# The rule tests use a few hand-written rows only to check each rule (day types,
# date matching, the comparison and what-if arithmetic). The full-run test uses
# only the real data files and is skipped when they haven't been built yet.

import pandas as pd
import pytest
from src.predict import CASE_DB
from src.weather import (WEATHER_FILE, build_daily, by_band, by_threshold, compare, compare_days,
                         load_weather, merge_weather, rate_per_day, what_if)


def weather_file(tmp_path, rows):
    file = tmp_path / "weather.csv"
    file.write_text('"STATION","DATE","PRCP","TMAX","TMIN"\n' + "\n".join(rows) + "\n")
    return file


def test_day_types_use_the_preregistered_thresholds(tmp_path):
    w = load_weather(weather_file(tmp_path, [
        '"X","2020-01-01","0.10","95","70"',      # Exactly at both thresholds: rainy and hot
        '"X","2020-01-02","0.09","94","70"',      # Just under both: dry, not hot
        '"X","2020-01-03","","80","60"']))        # Rain unknown: neither rainy nor dry
    assert w["rainy"].tolist()[:2] == [1, 0] and pd.isna(w["rainy"].iloc[2])
    assert w["hot"].tolist() == [1, 0, 0]


def test_murders_matched_by_offense_date(tmp_path):
    w = load_weather(weather_file(tmp_path, ['"X","2020-03-02","0.50","70","50"']))
    cases = pd.DataFrame({"date1": ["2020-03-02 00:00:00.0000000", "2019-01-01 00:00:00.0000000"],
                          "unsolved": [1, 0]})
    merged, no_weather = merge_weather(cases, w)
    assert len(merged) == 1 and no_weather == 1
    assert merged["rainy"].iloc[0] == 1


def test_comparison_and_what_if_arithmetic():
    rows = pd.DataFrame({"rainy": [1] * 10 + [0] * 10,
                         "unsolved": [1] * 6 + [0] * 4 + [1] * 4 + [0] * 6})
    result = compare(rows, "rainy")
    assert (result["n_group"], result["n_rest"]) == (10, 10)
    assert result["difference"] == pytest.approx(0.2)                 # 60% vs 40% unsolved
    assert result["ci_low"] < result["difference"] < result["ci_high"]
    assert what_if(result)["extra_solved"] == pytest.approx(2.0)      # 10 rainy cases x 20 points


@pytest.mark.skipif(not (CASE_DB.exists() and WEATHER_FILE.exists()),
                    reason="needs data/case.db and data/weather_dallas.csv")
def test_every_real_murder_has_a_weather_day():
    from src.predict import clean_incidents, load_incidents
    cases, _ = clean_incidents(load_incidents())
    merged, no_weather = merge_weather(cases, load_weather())
    assert no_weather == 0 and len(merged) == len(cases)


# ---------- The per-day table and the slider comparisons ----------


def test_daily_table_keeps_days_without_murders(tmp_path):
    w = load_weather(weather_file(tmp_path, ['"X","2020-01-01","0.00","50","30"',
                                             '"X","2020-01-02","0.30","60","40"',
                                             '"X","2020-01-03","0.00","70","50"']))
    merged = pd.DataFrame({"date": pd.to_datetime(["2020-01-02", "2020-01-02", "2020-01-03"]),
                           "unsolved": [1, 0, 1]})
    days = build_daily(merged, w, start="2020-01-01")
    assert days["murders"].tolist() == [0, 2, 1]          # Jan 1 kept with zero murders
    assert days["unsolved"].tolist() == [0, 1, 1]


def make_days():
    """10 rainy days with 6 murders (4 unsolved), 30 dry days with 6 murders (2 unsolved)."""
    rainy = pd.DataFrame({"PRCP": [0.5] * 10, "TMAX": [70] * 10,
                          "murders": [1] * 6 + [0] * 4, "unsolved": [1] * 4 + [0] * 6})
    dry = pd.DataFrame({"PRCP": [0.0] * 30, "TMAX": [90] * 30,
                        "murders": [1] * 6 + [0] * 24, "unsolved": [1] * 2 + [0] * 28})
    return pd.concat([rainy, dry], ignore_index=True)


def test_compare_days_rates_and_what_ifs():
    days = make_days()
    r = compare_days(days, days["PRCP"] >= 0.1)
    assert (r["days"], r["murders"], r["other_days"], r["other_murders"]) == (10, 6, 30, 6)
    assert r["per_day"] == pytest.approx(0.6) and r["other_per_day"] == pytest.approx(0.2)
    assert r["extra_murders"] == pytest.approx(4.0)                 # 6 murders vs 10 days x 0.2
    assert r["unsolved_rate"] == pytest.approx(4 / 6) and r["other_unsolved_rate"] == pytest.approx(2 / 6)
    assert r["extra_solved"] == pytest.approx(2.0)                  # 6 murders x (4/6 - 2/6)
    assert r["unsolved_low"] < r["unsolved_rate"] < r["unsolved_high"]


def test_rate_per_day_interval_and_zero_murders():
    rate, low, high = rate_per_day(0, 10)
    assert (rate, low) == (0.0, 0.0) and high > 0                   # Zero murders still gets an upper bound
    rate, low, high = rate_per_day(25, 100)
    assert low < rate == 0.25 < high


def test_threshold_and_band_tables():
    days = make_days()
    steps = by_threshold(days, "PRCP", [0.1, 1.0])
    assert steps["days"].tolist() == [10, 0]
    bands = by_band(days, "TMAX", [0, 80, 200], ["cool", "hot"])
    assert bands["days"].tolist() == [10, 30] and bands["murders"].tolist() == [6, 6]

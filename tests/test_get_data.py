# test_get_data.py
# Tests for the weather download in src/get_data.py (no network needed).

from datetime import date
import pytest
from src.get_data import WEATHER_STATION, check_weather, fetch, weather_params


def test_weather_query_asks_for_love_field_rain_and_temperatures():
    params = weather_params(end=date(2026, 12, 1))
    assert params["stations"] == WEATHER_STATION == "USW00013960"
    assert (params["startDate"], params["endDate"]) == ("2014-01-01", "2026-12-01")
    assert params["dataTypes"] == "PRCP,TMAX,TMIN"
    assert params["units"] == "standard"


def test_weather_query_defaults_to_today():
    assert weather_params()["endDate"] == date.today().isoformat()


def test_check_weather_reports_days_range_and_missing(tmp_path):
    file = tmp_path / "weather.csv"
    file.write_text('"STATION","DATE","PRCP","TMAX","TMIN"\n'
                    '"USW00013960","2014-01-01","0.00","50","30"\n'
                    '"USW00013960","2014-01-02","","55","35"\n')
    days, first, last, missing = check_weather(file)
    assert (days, str(first), str(last)) == (2, "2014-01-01", "2014-01-02")
    assert missing == {"PRCP": 1, "TMAX": 0, "TMIN": 0}


def test_check_weather_rejects_a_file_without_weather_columns(tmp_path):
    file = tmp_path / "weather.csv"
    file.write_text("STATION,DATE\nUSW00013960,2014-01-01\n")
    with pytest.raises(ValueError, match="missing columns"):
        check_weather(file)


def test_fetch_reuses_a_saved_file_without_downloading(tmp_path):
    saved = tmp_path / "weather.csv"
    saved.write_text("already here")
    fetch("http://invalid.example/never-called", saved)     # Would fail if it tried the network
    assert saved.read_text() == "already here"

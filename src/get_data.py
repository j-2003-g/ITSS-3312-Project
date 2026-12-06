# get_data.py
# Downloads the project's datasets into data/, straight from the publishers:
#   the two week 9 datasets (MAP's FBI archive, the Washington Post file) and
#   NOAA's daily weather for Dallas Love Field (for the weather what-if).
# Run it from the project's top folder:   python -m src.get_data
# Anyone who clones the repo runs this once and gets the same data/ folder,
# so the big raw files never have to be committed to Git.

from datetime import date     # Today's date, the last day of weather to ask for
from pathlib import Path      # Builds file paths that work on Windows, Mac, and Linux
import pandas as pd           # Reads and filters the Washington Post file
import requests               # Downloads files over HTTPS

# Settings (ALL CAPS = a value that doesn't change)
PROJECT_ROOT = Path(__file__).resolve().parent.parent   # The project's top folder
DATA_DIR = PROJECT_ROOT / "data"

# MAP's FBI homicide archive (Dropbox link from murderdata.org/p/data-docs.html).
# Dropbox links can rotate: if this returns a web page instead of a CSV, copy
# the current CSV link from that page.
MAP_URL = ("https://www.dropbox.com/scl/fi/4y2a6yy0pv4lxffm7sa4v/UCR65_25.csv"
           "?rlkey=jhs7ktqhb9h3dnml1wety4nhb&st=7rxppnar&dl=1")
# The Washington Post's case-level file (all 50 cities)
WAPO_URL = ("https://raw.githubusercontent.com/washingtonpost/"
            "data-homicides/master/homicide-data.csv")

MAP_FILE = DATA_DIR / "map_ucr.csv"
WAPO_ALL_FILE = DATA_DIR / "wapo_all.csv"
WAPO_DALLAS_FILE = DATA_DIR / "wapo_dallas.csv"
EXPECTED_WAPO_DALLAS_ROWS = 1567          # The handout says we must get exactly this many
NAME_COLUMNS = ["victim_last", "victim_first"]   # Real victims' names: dropped, never saved or printed
DOWNLOAD_TIMEOUT_SECONDS = 120

# NOAA NCEI daily weather summaries (no API key needed).
# Station USW00013960 = Dallas Love Field, the closest long-running station to
# the city. Starts at the beginning of 2014: the city's incident feed starts
# June 1, 2014 (week 11), but a few murders logged then happened months earlier.
WEATHER_URL = "https://www.ncei.noaa.gov/access/services/data/v1"
WEATHER_STATION = "USW00013960"
WEATHER_START = "2014-01-01"
WEATHER_COLUMNS = ["PRCP", "TMAX", "TMIN"]   # Rain (inches), daily high and low (deg F)
WEATHER_FILE = DATA_DIR / "weather_dallas.csv"


def fetch(url, dest, params=None):
    """Download url to dest, unless dest already exists (then reuse the cached copy)."""
    if dest.exists():
        print(f"cached: {dest.name}")
        return
    # Query values go in as a dict so requests URL-encodes them correctly
    response = requests.get(url, params=params, timeout=DOWNLOAD_TIMEOUT_SECONDS)
    response.raise_for_status()                  # Stop with an error on a 404/403 instead of saving an error page
    if response.content.lstrip()[:15].lower().startswith(b"<!doctype html"):
        raise ValueError(f"{url} returned a web page, not a CSV. The link may have rotated.")
    dest.write_bytes(response.content)
    print(f"saved: {dest.name} ({dest.stat().st_size:,} bytes)")


def build_wapo_dallas(all_file, dallas_file):
    """Keep only Dallas rows from the Post's national file, drop the name columns, save, and return the row count."""
    # The Post's file is Latin-1, not UTF-8; without this pandas raises UnicodeDecodeError
    wapo = pd.read_csv(all_file, encoding="latin-1")
    dallas = wapo[wapo["city"] == "Dallas"].drop(columns=NAME_COLUMNS)   # Filter on city, not state
    dallas.to_csv(dallas_file, index=False)
    return len(dallas)


def weather_params(end=None):
    """The NOAA query: daily rain and temperatures at Love Field, from the feed's start to end (default today)."""
    return {
        "dataset": "daily-summaries",
        "stations": WEATHER_STATION,
        "startDate": WEATHER_START,
        "endDate": (end or date.today()).isoformat(),
        "dataTypes": ",".join(WEATHER_COLUMNS),
        "units": "standard",          # Inches and degrees Fahrenheit
        "format": "csv",
    }


def check_weather(weather_file):
    """Load the weather file and return (days, first date, last date, missing values per column)."""
    weather = pd.read_csv(weather_file, parse_dates=["DATE"])
    missing_columns = [c for c in ["STATION", "DATE"] + WEATHER_COLUMNS if c not in weather.columns]
    if missing_columns:
        raise ValueError(f"{weather_file.name} is missing columns {missing_columns}")
    missing = weather[WEATHER_COLUMNS].isna().sum().to_dict()
    return len(weather), weather["DATE"].min().date(), weather["DATE"].max().date(), missing


def main():
    """Download every source, build data/wapo_dallas.csv, and check the weather file."""
    DATA_DIR.mkdir(exist_ok=True)
    fetch(MAP_URL, MAP_FILE)
    fetch(WAPO_URL, WAPO_ALL_FILE)
    rows = build_wapo_dallas(WAPO_ALL_FILE, WAPO_DALLAS_FILE)
    print(f"wapo_dallas.csv: {rows} rows (expect {EXPECTED_WAPO_DALLAS_ROWS})")

    fetch(WEATHER_URL, WEATHER_FILE, params=weather_params())
    days, first, last, missing = check_weather(WEATHER_FILE)
    print(f"weather_dallas.csv: {days} days, {first} to {last}, missing values {missing}")


if __name__ == "__main__":     # Run main() only when this file is run directly
    main()

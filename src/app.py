# app.py
# Week 14 "The Dashboard": everything the project has built, on one page.
# Run it from the project's top folder:   streamlit run src/app.py
# Then open http://localhost:8501
#
# Layout (one screen, like DPD's Crime Analytics Dashboard):
#   banner + year filter
#   headline tiles
#   clearance over time | map of cases | murders by weapon + what predicts unsolved
#   reporting gap | officers and clearance | unsolved by victim race
#   three what-ifs side by side: clearance rate | rain | temperature
#   details in expanders at the bottom
#
# The app reads files other scripts already made:
#   reports/dallas_series.csv                     (python -m src.series, week 9)
#   reports/dallas_map.html                       (python -m src.casemap, week 10)
#   reports/wapo_summary.csv                      (python -m src.casemap, week 10)
#   reports/feature_importances.csv, weapon_summary.csv   (python -m src.predict, week 13)
#   reports/weather_days.csv, weather_whatif.csv  (python -m src.weather)
#   reports/reporting_gap.csv, top_beats.csv, division_share.csv   (python -m src.queries, week 11)
#   reports/factor_merged.csv, factor_model.json  (python -m src.factor, week 12)
#   reports/victim_race_summary.csv               (python -m src.predict, week 13)
# Every file is in reports/ and committed, so the app needs no raw data (data/ is
# gitignored) and runs on a server straight after git pull. The weather sliders reuse
# src/weather.py's functions, so the numbers match that script.
# If a file is missing, that panel says which command makes it instead of crashing.
# Light and dark colors come from .streamlit/config.toml; the page's own boxes use
# see-through grays and inherited text colors, so they suit either theme.

import json
import sys
from pathlib import Path
import altair as alt          # Charts with readable axes and tooltips (installed with Streamlit)
import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent   # Works no matter which folder you launch from
sys.path.insert(0, str(PROJECT_ROOT))                    # So "from src..." works under "streamlit run src/app.py"
from src.weather import by_band, by_threshold, compare_days   # noqa: E402  (needs the line above first)

# Settings (ALL CAPS = a value that doesn't change)
SERIES_FILE = PROJECT_ROOT / "reports" / "dallas_series.csv"
MAP_FILE = PROJECT_ROOT / "reports" / "dallas_map.html"
WAPO_SUMMARY_FILE = PROJECT_ROOT / "reports" / "wapo_summary.csv"       # Homicides mapped, open with no arrest
WEAPON_FILE = PROJECT_ROOT / "reports" / "weapon_summary.csv"           # Murders and unsolved by weapon and year
IMPORTANCES_FILE = PROJECT_ROOT / "reports" / "feature_importances.csv"
WEATHER_DAYS_FILE = PROJECT_ROOT / "reports" / "weather_days.csv"        # One row per day (counts only)
WEATHER_TESTS_FILE = PROJECT_ROOT / "reports" / "weather_whatif.csv"     # The two pre-registered tests
REPORTING_GAP_FILE = PROJECT_ROOT / "reports" / "reporting_gap.csv"     # FBI vs city feed per year
TOP_BEATS_FILE = PROJECT_ROOT / "reports" / "top_beats.csv"
DIVISION_SHARE_FILE = PROJECT_ROOT / "reports" / "division_share.csv"
FACTOR_DATA_FILE = PROJECT_ROOT / "reports" / "factor_merged.csv"      # Staffing vs clearance per year
FACTOR_MODEL_FILE = PROJECT_ROOT / "reports" / "factor_model.json"     # The staffing regressions
RACE_FILE = PROJECT_ROOT / "reports" / "victim_race_summary.csv"
PENSION_YEARS = [2016, 2017, 2018]   # Dallas Police and Fire Pension exodus (factor_writeup.md)

RAIN_STEPS = [0.01, 0.05, 0.10, 0.25, 0.50, 0.75, 1.00, 1.50, 2.00]   # Rain slider stops, in inches
TEMP_EDGES = [-100, 50, 60, 70, 80, 90, 100, 200]                       # 10-degree bands of the daily high
TEMP_LABELS = ["Below 50", "50s", "60s", "70s", "80s", "90s", "100+"]
SMALL_GROUP = 30              # Fewer murders than this: say plainly that the numbers are shaky

LINE_COLOR = "#2f97aa"        # Mid teal, one series per chart: readable on both light and dark pages
NOTE_COLOR = "#808495"        # Gray for chart notes, so they never look like data
PARTIAL_YEAR = 2025           # Still being reported to the FBI
# Notes drawn on the clearance chart: year -> (text, put the text above the point?)
# 2017 and 2018 come from week 9's sanity checks.
CHART_NOTES = {2017: ("2017: 80%", True), 2018: ("2018: 40%", False),
               PARTIAL_YEAR: (f"{PARTIAL_YEAR} partial", True)}
SIDE_CHART_PX = 420           # Roughly how wide a side-column chart draws, for sizing bars
MAP_HEIGHT = 470
TOP_FEATURES = 6

# Plain-English names for the model's feature columns (week 13)
FEATURE_NAMES = {"lat": "Location (north-south)", "lon": "Location (east-west)", "year": "Year",
                 "month": "Month", "hour": "Hour of day", "weekday": "Day of week"}
FEATURE_PREFIXES = {"weaponused_": "Weapon: ", "comprace_": "Victim race: ", "compsex_": "Victim sex: ",
                    "division_": "Division: ", "premise_": "Place: ", "victimtype_": "Victim type: "}

PAGE_STYLE = """
<style>
.block-container {padding: 3.2rem 1.6rem 1rem; max-width: 1800px;}   /* Clear Streamlit's top bar */
div[data-testid="stVerticalBlock"] {gap: 0.55rem;}
.banner {background: linear-gradient(100deg, #0f3d47 0%, #123139 55%, #1d5560 100%);
         border-radius: 4px; padding: 14px 22px 12px; min-height: 92px;}
.banner .title {font-size: 1.9rem; font-weight: 700; color: #ffffff; line-height: 1.15;}
.banner .sub {font-size: 0.98rem; font-style: italic; color: #cfe6ea;}
.tile {background: rgba(127, 127, 127, 0.08); border: 1px solid rgba(127, 127, 127, 0.28); border-radius: 4px;
       text-align: center; padding: 10px 6px 8px; margin-bottom: 1rem;}   /* Streamlit pulls the next row up 1rem */
.tile .value {font-size: 2.1rem; font-weight: 700; line-height: 1.1;}
.tile .label {font-size: 0.86rem;}
.tile .note {font-size: 0.72rem; font-style: italic; opacity: 0.65;}
.mini {background: rgba(127, 127, 127, 0.13); border-radius: 4px; text-align: center; padding: 6px 4px; margin-bottom: 1rem;}
.mini .value {font-size: 1.35rem; font-weight: 700; line-height: 1.15;}
.mini .label {font-size: 0.72rem; opacity: 0.8;}
.mini .note {font-size: 0.68rem; opacity: 0.65;}
.panel-title {font-size: 1.12rem; font-weight: 700; line-height: 1.2;}
.panel-note {font-size: 0.78rem; font-style: italic; opacity: 0.65; margin-bottom: 1.1rem;}   /* Gap before the chart */
.sources {font-size: 0.8rem; opacity: 0.85; line-height: 1.5; margin-bottom: 1rem;}
.small {font-size: 0.82rem; line-height: 1.35; margin-bottom: 1rem;}   /* Streamlit pulls the next element up 1rem */
</style>
"""


# ==========================================
# LOADING (cached, so moving a slider doesn't re-read files)
# ==========================================

def load_csv(path):
    """Read the latest CSV directly from the reports folder."""
    path = Path(path)

    if not path.exists():
        return None

    return pd.read_csv(path)


def load_weapons():
    """Murders and share unsolved per weapon group, all years together, ranked greatest to least."""
    by_year = load_csv(WEAPON_FILE)
    if by_year is None:
        return None
    table = by_year.groupby("weapon")[["murders", "unsolved"]].sum()
    table = table.assign(unsolved=table.unsolved / table.murders, share=table.murders / table.murders.sum())
    return table.reset_index().sort_values("murders", ascending=False)


def missing(path, command):
    """Tell the reader which file is missing and which command rebuilds it."""
    st.error(f"`{Path(path).relative_to(PROJECT_ROOT).as_posix()}` not found. "
             f"Run `{command}` from the project folder, then refresh this page.")


# ==========================================
# LOOK (banner, tiles, panel titles)
# ==========================================

def tile(column, value, label, note):
    """A big headline number, like the ones across the top of DPD's dashboard."""
    column.markdown(f"<div class='tile'><div class='value'>{value}</div><div class='label'>{label}</div>"
                    f"<div class='note'>{note}</div></div>", unsafe_allow_html=True)


def mini(column, value, label, note=""):
    """A smaller number box for the what-if panels."""
    column.markdown(f"<div class='mini'><div class='value'>{value}</div><div class='label'>{label}</div>"
                    f"<div class='note'>{note}</div></div>", unsafe_allow_html=True)


def panel_title(title, note=""):
    st.markdown(f"<div class='panel-title'>{title}</div><div class='panel-note'>{note}</div>",
                unsafe_allow_html=True)


def small(text):
    st.markdown(f"<div class='small'>{text}</div>", unsafe_allow_html=True)


# ==========================================
# CHARTS
# ==========================================

def year_axis(first, last):
    """An x-axis of whole years (1966, not 1,966) that fits exactly first..last, with room for a bar at each end."""
    return alt.X("year:Q", title=None, scale=alt.Scale(domain=[first - 0.5, last + 0.5], nice=False),
                 axis=alt.Axis(format="d", tickMinStep=1, grid=False))


def bar_width(n_years, chart_px=SIDE_CHART_PX):
    """Bar thickness in pixels so bars fill about 70% of each year's slot."""
    return max(1, int(chart_px / max(n_years, 1) * 0.7))


def clearance_chart(view, first, last):
    """Share cleared per year: a line with hover tooltips and notes on the odd years."""
    x_axis = year_axis(first, last)
    tooltip = [alt.Tooltip("year:Q", title="Year", format="d"),
               alt.Tooltip("clearance:Q", title="Share cleared", format=".0%"),
               alt.Tooltip("reported:Q", title="Murders reported", format=","),
               alt.Tooltip("cleared:Q", title="Murders cleared", format=",")]
    hover = alt.selection_point(fields=["year"], nearest=True, on="pointerover", empty=False)
    base = alt.Chart(view).encode(x=x_axis)
    line = base.mark_line(color=LINE_COLOR, strokeWidth=2).encode(
        y=alt.Y("clearance:Q", title=None, scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%", tickCount=5)))
    points = base.mark_point(color=LINE_COLOR, filled=True, size=60).encode(
        y="clearance:Q", opacity=alt.condition(hover, alt.value(1), alt.value(0)), tooltip=tooltip
    ).add_params(hover)
    crosshair = base.mark_rule(color=NOTE_COLOR, strokeDash=[3, 3]).encode(
        opacity=alt.condition(hover, alt.value(0.7), alt.value(0))).transform_filter(hover)
    notes = pd.DataFrame(
        [{"year": y, "clearance": float(view.loc[view.year == y, "clearance"].iloc[0]), "note": text, "above": above}
         for y, (text, above) in CHART_NOTES.items() if y in set(view.year)])
    layers = [line, crosshair, points]
    if len(notes):
        note_base = alt.Chart(notes).encode(x="year:Q", y="clearance:Q")
        note_text = note_base.mark_text(align="right", dx=-8, fontSize=10, color=NOTE_COLOR).encode(text="note")
        layers += [note_base.mark_point(shape="circle", size=110, filled=False, color=NOTE_COLOR, strokeWidth=1.3),
                   note_text.mark_text(align="right", dx=-8, dy=-12, fontSize=10, color=NOTE_COLOR)
                            .transform_filter("datum.above"),
                   note_text.mark_text(align="right", dx=-8, dy=14, fontSize=10, color=NOTE_COLOR)
                            .transform_filter("!datum.above")]
    return alt.layer(*layers).properties(height=215), tooltip


def ranked_bars(data, label_field, value_field, value_format, tooltip, bar_px=22):
    """Horizontal bars ranked greatest to least, with the value printed at the end of each bar."""
    y = alt.Y(f"{label_field}:N", title=None, sort="-x", axis=alt.Axis(labelLimit=220, ticks=False, domain=False, labelOverlap=False))
    base = alt.Chart(data).encode(y=y, tooltip=tooltip)
    bars = base.mark_bar(color=LINE_COLOR, cornerRadiusTopRight=2, cornerRadiusBottomRight=2).encode(
        x=alt.X(f"{value_field}:Q", title=None, axis=None,
                scale=alt.Scale(domainMax=float(data[value_field].max()) * 1.18)))   # Room for the labels
    labels = base.mark_text(align="left", dx=4, fontSize=11, color=NOTE_COLOR).encode(
        x=f"{value_field}:Q", text=alt.Text(f"{value_field}:Q", format=value_format))
    return (bars + labels).properties(height=bar_px * len(data) + 8)


def range_chart(data, x_field, x_title, x_order, y_field, y_title, y_format, reference, chosen_field, height=185):
    """Dots with 95% range lines for each group, a dashed reference line, and the chosen group(s) highlighted."""
    x = alt.X(f"{x_field}:O", title=x_title, sort=x_order, axis=alt.Axis(labelAngle=0))
    tooltip = [alt.Tooltip(f"{x_field}:O", title=x_title),
               alt.Tooltip(f"{y_field}:Q", title=y_title, format=y_format),
               alt.Tooltip(f"{y_field}_low:Q", title="95% range from", format=y_format),
               alt.Tooltip(f"{y_field}_high:Q", title="95% range to", format=y_format),
               alt.Tooltip("murders:Q", title="Murders in this group"),
               alt.Tooltip("days:Q", title="Days in this group", format=",")]
    color = alt.condition(f"datum.{chosen_field}", alt.value(LINE_COLOR), alt.value(NOTE_COLOR))
    spread = alt.Chart(data).mark_rule(strokeWidth=2).encode(
        x=x, y=alt.Y(f"{y_field}_low:Q", title=y_title, axis=alt.Axis(format=y_format, tickCount=4)),
        y2=f"{y_field}_high:Q", color=color, tooltip=tooltip)
    dots = alt.Chart(data).mark_point(filled=True, size=70).encode(
        x=x, y=f"{y_field}:Q", color=color, tooltip=tooltip)
    ref = alt.Chart(pd.DataFrame({"y": [reference]})).mark_rule(
        color=NOTE_COLOR, strokeDash=[4, 4]).encode(y="y:Q")
    return (ref + spread + dots).properties(height=height)


def weather_result(r, what, other):
    """Compact numbers and a two-line what-if for one slider setting (r comes from src.weather.compare_days)."""
    c1, c2, c3 = st.columns(3)
    mini(c1, f"{r['days']:,}", f"Days {what}", f"{r['murders']} murders")
    mini(c2, f"{r['per_day']:.2f}", "Murders per day", f"{other}: {r['other_per_day']:.2f}")
    mini(c3, f"{r['unsolved_rate']:.0%}" if r["murders"] else "n/a", "Share unsolved",
         f"{other}: {r['other_unsolved_rate']:.0%}")
    if r["murders"] == 0:
        small("No murders fell on these days, so there is nothing to compare.")
        return

    def chance(low, high):
        return "could be chance" if low <= 0 <= high else "range excludes zero"

    more = "more" if r["extra_murders"] >= 0 else "fewer"
    solved = "more" if r["extra_solved"] >= 0 else "fewer"
    shaky = f" <b>Only {r['murders']} murders: shaky.</b>" if r["murders"] < SMALL_GROUP else ""
    small(f"• <b>{abs(r['extra_murders']):.0f} {more}</b> murders than at the rate of {other} "
          f"(95% range {r['extra_murders_low']:+.0f} to {r['extra_murders_high']:+.0f}, "
          f"{chance(r['extra_murders_low'], r['extra_murders_high'])}).<br>"
          f"• Solved at the rate of {other}: <b>{abs(r['extra_solved']):.0f} {solved}</b> solved "
          f"({r['extra_solved_low']:+.0f} to {r['extra_solved_high']:+.0f}, "
          f"{chance(r['extra_solved_low'], r['extra_solved_high'])}).{shaky}")


def readable_feature(name):
    """Turn a model column like 'weaponused_Handgun' into 'Weapon: Handgun'."""
    if name in FEATURE_NAMES:
        return FEATURE_NAMES[name]
    for prefix, label in FEATURE_PREFIXES.items():
        if name.startswith(prefix):
            value = name[len(prefix):]
            return label + (value.title() if value.isupper() else value)   # "NORTHEAST" -> "Northeast"
    return name


# ==========================================
# BANNER AND YEAR FILTER
# ==========================================

st.set_page_config(page_title="The Dallas Clearance Project", layout="wide")
st.markdown(PAGE_STYLE, unsafe_allow_html=True)

series = load_csv(SERIES_FILE)
wapo = load_csv(WAPO_SUMMARY_FILE)
weapons = load_weapons()
weather_days = load_csv(WEATHER_DAYS_FILE)
weather_tests = load_csv(WEATHER_TESTS_FILE)

banner, filters = st.columns([4.2, 1])
banner.markdown(
    "<div class='banner'><div class='title'>The Dallas Clearance Project</div>"
    "<div class='sub'>How often does Dallas solve its murders, and what makes a case go unsolved?</div>"
    "</div>", unsafe_allow_html=True)
if series is not None:
    first_year, last_year = int(series.year.min()), int(series.year.max())
    with filters:
        years = st.slider("Select years (FBI panels)", first_year, last_year, (first_year, last_year))
        st.caption("Filters the tiles, the clearance chart and the clearance what-if.")
    view = series[series.year.between(*years)]
else:
    view = None

# ==========================================
# HEADLINE TILES
# ==========================================

tiles = st.columns(6)
if view is not None:
    reported, cleared = int(view.reported.sum()), int(view.cleared.sum())
    span = f"FBI, {years[0]}-{years[1]}"
    tile(tiles[0], f"{reported:,}", "Murders reported", span)
    tile(tiles[1], f"{cleared / reported:.0%}", "Share cleared", span)
    tile(tiles[2], f"{reported - cleared:,}", "Not cleared", span)
if wapo is not None:
    open_cases, mapped = int(wapo.open_no_arrest.iloc[0]), int(wapo.homicides.iloc[0])
    tile(tiles[3], f"{open_cases / mapped:.0%}", "Open, no arrest",
         "Washington Post, 2007-2017")
if weapons is not None:
    city_total = int(weapons.murders.sum())
    city_unsolved = float((weapons.unsolved * weapons.murders).sum() / city_total)
    top = weapons.iloc[0]
    tile(tiles[4], f"{city_unsolved:.0%}", "Unsolved (open or suspended)",
         f"of {city_total:,} murders · City of Dallas, 2014-2026")
    tile(tiles[5], f"{top.share:.0%}", f"Killed with a {top.weapon.lower()}",
         f"{int(top.murders):,} murders · City of Dallas, 2014-2026")

# ==========================================
# MAIN ROW: clearance over time | map | weapons and model
# ==========================================

left, center, right = st.columns([1.15, 1.6, 1.15])

with left:
    with st.container(border=True):
        panel_title("Share of murders cleared", "Cleared = arrest, or closed for reasons outside police "
                    "control (FBI definition). Hover for numbers.")
        if view is None:
            missing(SERIES_FILE, "python -m src.series")
        else:
            chart, tooltip = clearance_chart(view, *years)
            st.altair_chart(chart, width="stretch")
            panel_title("Murders reported each year")
            bars = alt.Chart(view).mark_bar(color=LINE_COLOR, opacity=0.6, size=bar_width(len(view)),
                                            cornerRadiusTopLeft=1, cornerRadiusTopRight=1).encode(
                x=year_axis(*years), y=alt.Y("reported:Q", title=None, axis=alt.Axis(tickCount=3)),
                tooltip=tooltip)
            st.altair_chart(bars.properties(height=110), width="stretch")
            small("<b>Read 2017-2018 with caution:</b> a jump to 80% then a fall to 40% is more likely a "
                  f"reporting change than real. <b>{PARTIAL_YEAR} is still being reported.</b>")

with center:
    with st.container(border=True):
        panel_title("Map of homicides, solved and not (2007-2017)",
                    "Washington Post cases. Green = closed, orange = open with no arrest. Zoom and drag.")
        if MAP_FILE.exists():
            st.iframe(MAP_FILE, height=MAP_HEIGHT)
        else:
            missing(MAP_FILE, "python -m src.casemap")

with right:
    with st.container(border=True):
        panel_title("Murders by weapon", "City of Dallas police feed, 2014-2026, ranked greatest to least")
        if weapons is None:
            missing(WEAPON_FILE, "python -m src.predict")
        else:
            st.altair_chart(ranked_bars(weapons, "weapon", "murders", ",", [
                alt.Tooltip("weapon:N", title="Weapon"),
                alt.Tooltip("murders:Q", title="Murders", format=","),
                alt.Tooltip("share:Q", title="Share of all murders", format=".0%"),
                alt.Tooltip("unsolved:Q", title="Share unsolved", format=".0%")]), width="stretch")

    with st.container(border=True):
        panel_title("Facts the decision tree used to sort cases",
                    "Share of the tree's decisions each fact drove, not whether it makes a case more or less "
                    "likely to go unsolved. The tree beat guessing only slightly (53.0% vs 50.5%).")
        importances = load_csv(IMPORTANCES_FILE)
        if importances is None:
            missing(IMPORTANCES_FILE, "python -m src.predict")
        else:
            top_features = importances[importances.importance > 0].head(TOP_FEATURES).assign(
                label=lambda d: d.feature.map(readable_feature))
            st.altair_chart(ranked_bars(top_features, "label", "importance", ".0%", [
                alt.Tooltip("label:N", title="Feature"),
                alt.Tooltip("importance:Q", title="Share of the tree's decisions", format=".1%")], bar_px=26),
                width="stretch")

# ==========================================
# EVIDENCE ROW: reporting gap | officers and clearance | unsolved by victim race
# ==========================================

gap_col, factor_col, race_col = st.columns(3)

with gap_col:
    with st.container(border=True):
        panel_title("How many murders the city's public feed shows",
                    "Murders per year: FBI count vs the City of Dallas police feed, 2014-2025")
        gap = load_csv(REPORTING_GAP_FILE)
        if gap is None:
            missing(REPORTING_GAP_FILE, "python -m src.queries")
        else:
            tooltip = [alt.Tooltip("year:Q", title="Year", format="d"),
                       alt.Tooltip("fbi_mrd:Q", title="FBI count"),
                       alt.Tooltip("city_feed:Q", title="City feed"),
                       alt.Tooltip("city_pct_of_fbi:Q", title="City feed as % of FBI")]
            x_axis = year_axis(int(gap.year.min()), int(gap.year.max()))
            fbi_bars = alt.Chart(gap).mark_bar(color=NOTE_COLOR, opacity=0.45, size=22).encode(
                x=x_axis, y=alt.Y("fbi_mrd:Q", title="Murders", axis=alt.Axis(tickCount=4)), tooltip=tooltip)
            city_bars = alt.Chart(gap).mark_bar(color=LINE_COLOR, size=12).encode(
                x=x_axis, y="city_feed:Q", tooltip=tooltip)
            st.altair_chart((fbi_bars + city_bars).properties(height=200), width="stretch")
            city_total, fbi_total = int(gap.city_feed.sum()), int(gap.fbi_mrd.sum())
            small(f"Gray = FBI count, teal = city feed. The public feed shows <b>{city_total / fbi_total:.0%}</b> "
                  f"of the murders Dallas reported to the FBI ({city_total:,} of {fbi_total:,}), from "
                  f"{gap.city_pct_of_fbi.min()}% to {gap.city_pct_of_fbi.max()}% by year. The portal says its "
                  "rows are filtered for privacy. 2014 starts June 1; 2025 is still being reported.")
            beats, share = load_csv(TOP_BEATS_FILE), load_csv(DIVISION_SHARE_FILE)
            if beats is not None:
                listed = " · ".join(f"{b.beat} ({b.division.title()}) {b.murders}" for b in beats.itertuples())
                note = ""
                if share is not None:
                    row = share.iloc[0]
                    note = (f" The {row.division.title()} division alone has {row.pct:.1f}% "
                            f"({row.murders:,} of {row.all_murders:,}).")
                small(f"<b>Most murders by police beat since 2014:</b> {listed}.{note} "
                      "Counts victims from the city feed.")

with factor_col:
    with st.container(border=True):
        panel_title("Do more officers mean more murders solved?",
                    "Dallas PD sworn officers per 100 homicides vs share cleared, one dot per year, 1985-2025")
        factor = load_csv(FACTOR_DATA_FILE)
        if factor is None or not FACTOR_MODEL_FILE.exists():
            missing(FACTOR_DATA_FILE, "python -m src.factor")
        else:
            models = json.loads(FACTOR_MODEL_FILE.read_text(encoding="utf-8"))["models"]
            primary, lag = models["primary"], models["lag1"]
            points = factor.dropna(subset=["officers_per_100_homicides"]).assign(
                pension=lambda d: d.year.isin(PENSION_YEARS))
            line_x = [primary["factor_min"], primary["factor_max"]]
            fit = pd.DataFrame({"x": line_x, "y": [primary["intercept"] + primary["coef"] * v for v in line_x]})
            dots = alt.Chart(points).mark_point(filled=True, size=55).encode(
                x=alt.X("officers_per_100_homicides:Q", title="Officers per 100 homicides",
                        scale=alt.Scale(zero=False), axis=alt.Axis(tickCount=5)),
                y=alt.Y("clearance:Q", title="Share cleared", scale=alt.Scale(domain=[0, 1]),
                        axis=alt.Axis(format="%", tickCount=5)),
                color=alt.condition("datum.pension", alt.value("#e8a33d"), alt.value(LINE_COLOR)),
                tooltip=[alt.Tooltip("year:Q", title="Year", format="d"),
                         alt.Tooltip("sworn_total:Q", title="Sworn officers", format=","),
                         alt.Tooltip("reported:Q", title="Murders reported"),
                         alt.Tooltip("officers_per_100_homicides:Q", title="Officers per 100 homicides",
                                     format=",.0f"),
                         alt.Tooltip("clearance:Q", title="Share cleared", format=".0%")])
            trend = alt.Chart(fit).mark_line(color=NOTE_COLOR, strokeDash=[5, 4]).encode(x="x:Q", y="y:Q")
            st.altair_chart((trend + dots).properties(height=200), width="stretch")
            small(f"<b>Hypothesis, set before testing:</b> more officers per homicide, more murders cleared. "
                  f"<b>Not supported.</b> Years with more officers per homicide had slightly <i>lower</i> "
                  f"clearance (dashed line; p = {primary['p_value']:.3f}, explains {primary['r_squared']:.0%} "
                  f"of the variation; the year after: p = {lag['p_value']:.3f}, {lag['r_squared']:.0%}). "
                  "Most likely a long-run trend: the force grew while clearance drifted down for other reasons, "
                  "so this is not evidence that officers lower clearance. Orange = 2016-2018, when the "
                  "pension crisis drove veteran officers out; 2017's high and 2018's low both fall there.")

with race_col:
    with st.container(border=True):
        panel_title("Share unsolved by victim race",
                    "City of Dallas police feed, 2014-2026. Line = 95% range; dashed = all victims")
        races = load_csv(RACE_FILE)
        if races is None:
            missing(RACE_FILE, "python -m src.predict")
        else:
            overall = races.unsolved.sum() / races.murders.sum()
            order = races.race.tolist()
            tooltip = [alt.Tooltip("race:N", title="Victim race"),
                       alt.Tooltip("share:Q", title="Share unsolved", format=".0%"),
                       alt.Tooltip("share_low:Q", title="95% range from", format=".0%"),
                       alt.Tooltip("share_high:Q", title="95% range to", format=".0%"),
                       alt.Tooltip("murders:Q", title="Murders", format=",")]
            y = alt.Y("race:N", title=None, sort=order, axis=alt.Axis(labelLimit=200, ticks=False, domain=False))
            x = alt.X("share:Q", title="Share unsolved", scale=alt.Scale(domain=[0, 1]),
                      axis=alt.Axis(format="%", tickCount=5))
            spread = alt.Chart(races).mark_rule(color=NOTE_COLOR, strokeWidth=2).encode(
                y=y, x="share_low:Q", x2="share_high:Q", tooltip=tooltip)
            dots = alt.Chart(races).mark_point(filled=True, size=90, color=LINE_COLOR).encode(
                y=y, x=x, tooltip=tooltip)
            labels = alt.Chart(races).mark_text(align="left", dx=8, dy=-10, fontSize=11, color=NOTE_COLOR).encode(
                y=y, x="share:Q", text=alt.Text("share:Q", format=".0%"))
            ref = alt.Chart(pd.DataFrame({"x": [overall]})).mark_rule(
                color=NOTE_COLOR, strokeDash=[4, 4]).encode(x="x:Q")
            st.altair_chart((ref + spread + dots + labels).properties(height=200), width="stretch")
            counts = " · ".join(f"{r.race} {r.murders:,}" for r in races.itertuples())
            small(f"<b>The differences could be chance</b> (p = {races.p_value.iloc[0]:.2f} across the three "
                  f"largest groups). Murders: {counts}. With few cases the range is wide, so the White and "
                  "\"Other or unknown\" figures are the least certain. This data doesn't record the "
                  "victim-offender relationship, which national research ties closely to whether a murder "
                  "is solved. Associations only, not causes.")

# ==========================================
# WHAT-IF ROW: clearance rate | rain | temperature
# ==========================================

what_rate, what_rain, what_heat = st.columns(3)

with what_rate:
    with st.container(border=True):
        panel_title("What if Dallas cleared a different share?",
                    "Each year is checked on its own against the rate you pick.")
        if view is None:
            missing(SERIES_FILE, "python -m src.series")
        else:
            target = st.slider("Hypothetical share cleared", 30, 90, 62, format="%d%%")
            what_if = view.assign(extra=(view.reported * target / 100 - view.cleared).clip(lower=0))
            c1, c2 = st.columns(2)
            mini(c1, f"{int(what_if.extra.sum()):,}", "More murders cleared", f"{years[0]}-{years[1]}")
            mini(c2, f"{int((what_if.extra > 0).sum())} of {len(what_if)}", f"Years below {target}%")
            gap = alt.Chart(what_if).mark_bar(color=LINE_COLOR, size=bar_width(len(what_if)),
                                              cornerRadiusTopLeft=1, cornerRadiusTopRight=1).encode(
                x=year_axis(*years), y=alt.Y("extra:Q", title="Extra cleared", axis=alt.Axis(tickCount=4)),
                tooltip=[alt.Tooltip("year:Q", title="Year", format="d"),
                         alt.Tooltip("extra:Q", title="Additional cleared", format=".0f"),
                         alt.Tooltip("cleared:Q", title="Actually cleared", format=","),
                         alt.Tooltip("reported:Q", title="Murders reported", format=",")])
            st.altair_chart(gap.properties(height=170), width="stretch")
            small("A bar shows how many more murders that year would have been cleared at your rate than "
                  "actually were. Years already at or above it show no bar. A model, not a promise: it "
                  "assumes nothing else changes.")

SHOW_OPTIONS = ["Share unsolved", "Murders per day"]

if weather_days is not None:
    overall_per_day = weather_days.murders.sum() / len(weather_days)
    overall_unsolved = weather_days.unsolved.sum() / weather_days.murders.sum()


def weather_chart(table, x_field, x_title, x_order, show):
    """One range chart, switched between share unsolved and murders per day."""
    if show == "Murders per day":
        return range_chart(table, x_field, x_title, x_order, "per_day", "Per day", ".2f", overall_per_day, "chosen")
    return range_chart(table, x_field, x_title, x_order, "share", "Unsolved", ".0%", overall_unsolved, "chosen")


with what_rain:
    with st.container(border=True):
        panel_title("What if it rained?", "City murders matched to that day's rain at Love Field (NOAA), 2014-2026")
        if weather_days is None:
            missing(WEATHER_DAYS_FILE, "python -m src.weather")
        else:
            rain = st.select_slider("Rain that day of at least", options=RAIN_STEPS, value=0.10,
                                    format_func=lambda v: f"{v:.2f} in")
            weather_result(compare_days(weather_days, weather_days.PRCP >= rain),
                           f"with {rain:.2f}+ in", "drier days")
            steps = by_threshold(weather_days, "PRCP", RAIN_STEPS).assign(
                step=lambda d: d.threshold.map(lambda v: f"{v:.2f}+"), chosen=lambda d: d.threshold == rain)
            steps = steps.rename(columns={"unsolved_rate": "share", "unsolved_low": "share_low",
                                          "unsolved_high": "share_high"})
            show = st.segmented_control("Chart", SHOW_OPTIONS, default=SHOW_OPTIONS[0], key="rain_show",
                                        label_visibility="collapsed") or SHOW_OPTIONS[0]
            st.altair_chart(weather_chart(steps, "step", "Rain that day (in)", steps.step.tolist(), show),
                            width="stretch")

with what_heat:
    with st.container(border=True):
        panel_title("What if it was hot?", "City murders matched to that day's high at Love Field (NOAA), 2014-2026")
        if weather_days is None:
            missing(WEATHER_DAYS_FILE, "python -m src.weather")
        else:
            t_lo, t_hi = int(weather_days.TMAX.min()), int(weather_days.TMAX.max())
            band = st.slider("Daily high between (°F)", t_lo, t_hi, (95, t_hi))
            weather_result(compare_days(weather_days, weather_days.TMAX.between(*band)),
                           f"at {band[0]}-{band[1]}°F", "other days")
            bands = by_band(weather_days, "TMAX", TEMP_EDGES, TEMP_LABELS)
            lows, highs = TEMP_EDGES[:-1], TEMP_EDGES[1:]
            bands = bands.assign(chosen=[lo < band[1] + 1 and hi > band[0] for lo, hi in zip(lows, highs)])
            bands = bands.rename(columns={"band": "high", "unsolved_rate": "share", "unsolved_low": "share_low",
                                          "unsolved_high": "share_high"})
            show = st.segmented_control("Chart", SHOW_OPTIONS, default=SHOW_OPTIONS[0], key="heat_show",
                                        label_visibility="collapsed") or SHOW_OPTIONS[0]
            st.altair_chart(weather_chart(bands, "high", "Daily high (°F)", TEMP_LABELS, show), width="stretch")

if weather_tests is not None:
    rain_test, heat_test = weather_tests.iloc[0], weather_tests.iloc[1]
    st.caption(
        "**Weather, official test (decided before looking at the data):** rainy-day murders (0.10 in+) were "
        f"unsolved {rain_test.unsolved_group:.0%} vs {rain_test.unsolved_rest:.0%} on dry days "
        f"(p = {rain_test.p_value:.2f}); hot-day murders (95°F+) {heat_test.unsolved_group:.0%} vs "
        f"{heat_test.unsolved_rest:.0%} (p = {heat_test.p_value:.2f}). Neither is more than chance. Other "
        "slider settings are exploration: the more you try, the likelier a chance pattern turns up. "
        "Dashed line = all days; each vertical line is a 95% range; teal = your setting.")

# ==========================================
# DETAILS (folded away so the page stays one screen)
# ==========================================

d1, d2, d3 = st.columns(3)
with d1.expander("How to read this dashboard"):
    st.markdown(
        "- **Cleared** (FBI panels): police arrested someone, or closed the case for reasons outside their "
        "control. The FBI counts a clearance in the year it happens, so one year can include older murders.\n"
        "- **Unsolved** (city panels): the case is still open or suspended.\n"
        "- The three sources cover different years and cases, so their percentages won't match. The "
        "city's public feed holds about half the murders Dallas reports to the FBI.\n"
        "- Weather is from one station (Love Field) as a whole-day total or high, matched on the date the "
        "offense began. Cold days are also winter days, so a temperature pattern may be the season.\n"
        "- Everything here describes outcomes, not causes.")
with d2.expander("Feature findings across the three models"):
    st.markdown(
        "**What we did.** We trained three models to predict whether a Dallas murder goes unsolved (still "
        "open or suspended), using 1,121 murders from the city's police feed, 2014-2026. They only saw facts "
        "known when a murder is first reported: when, where, the victim's race and sex, and the weapon. "
        "48.3% of these cases are unsolved. Each model learned from 75% of the cases and was scored on the "
        "other 25%.")
    st.markdown(
        "| Model | Right on unseen cases |\n|---|---|\n"
        "| Logistic regression | **53.7%** |\n"
        "| Decision tree | 53.0% |\n"
        "| Neural net | 50.9% |\n"
        "| Guessing \"solved\" every time | 50.5% |")
    st.markdown(
        "All three barely beat guessing. Across five different splits, the best model averaged 52.3% against "
        "51.7% for guessing, and the neural net memorized its training cases (99.3%) instead of learning. "
        "So the findings below are weak associations, not causes.")
    st.markdown(
        "**Three biggest findings**\n"
        "1. **Weapon.** Handgun cases were unsolved less often (46%) than cases where the gun type wasn't "
        "recorded (55%) or the weapon was unknown (59%). Weapon was the only group of facts that beat "
        "guessing on its own (54.1% vs 51.7%). This may reflect how much police knew, not the weapon itself.\n"
        "2. **Victim sex.** Cases with a female victim were unsolved less often (37% of 129) than those "
        "with a male victim (50%). Women are more often killed by someone they know, but the data doesn't "
        "record the victim-offender relationship.\n"
        "3. **Division.** North Central (33%) and Northeast (39%) had fewer unsolved cases than the "
        "southern divisions (about 52%), but location alone predicted no better than guessing (49.7% vs "
        "51.7%), so this may reflect the kinds of cases each division handles.")
    st.caption("Numbers printed by python -m src.predict; full method in reports/model_notes.md.")
with d3.expander("See the numbers as tables"):
    if view is not None:
        st.markdown("**FBI series**")
        st.dataframe(view.assign(clearance=(view.clearance * 100).round(1)).rename(columns={
            "year": "Year", "reported": "Reported", "cleared": "Cleared", "clearance": "Cleared (%)"}),
            hide_index=True, width="stretch", height=240)
        st.download_button("Download the series (CSV)", series.to_csv(index=False), "dallas_series.csv")
    if weapons is not None:
        st.markdown("**Murders by weapon (city feed)**")
        st.dataframe(weapons.assign(share=(weapons.share * 100).round(1), unsolved=(weapons.unsolved * 100).round(1))
                     .rename(columns={"weapon": "Weapon", "murders": "Murders", "share": "Share (%)",
                                      "unsolved": "Unsolved (%)"}), hide_index=True, width="stretch")

# ==========================================
# DATA SOURCES (always visible at the bottom)
# ==========================================

with st.container(border=True):
    panel_title("Data sources", "Aggregate analysis only: these files describe real victims. "
                "No names appear anywhere on this dashboard.")
    st.markdown(
        "<div class='sources'>"
        "<b>Clearance tiles, clearance chart, clearance what-if, FBI bars in the reporting-gap chart, and "
        "share cleared in the officers chart:</b> Murder Accountability Project, UCR homicide and clearance "
        "data (UCR65_25), FBI Uniform Crime Reports 1965-2025, Dallas Police Department (ORI TXDPD00), "
        "murderdata.org, accessed November 2026.<br><br>"
        "<b>Map and \"Open, no arrest\" tile:</b> The Washington Post, Unsolved Homicide Database, Dallas "
        "cases 2007-2017, github.com/washingtonpost/data-homicides, 2018 (CC BY-NC-SA 4.0), accessed "
        "November 2026.<br><br>"
        "<b>Weapon chart, unsolved tile, city bars in the reporting-gap chart, police beats, victim race, "
        "model and weather what-ifs:</b> City of Dallas OpenData, Police Incidents (resource qv6i-rri7), "
        "murders from June 2014, dallasopendata.com, fetched 2026-11-10. Published for research and "
        "filtered for privacy; DPD's Crime Analytics Dashboard is the authoritative source.<br><br>"
        "<b>Officers per homicide:</b> FBI Crime Data Explorer, Law Enforcement Employees, Dallas Police "
        "Department (ORI TXDPD0000), sworn officers 1985-2025 (no figure for 2012), cde.ucr.cjis.gov, "
        "accessed 2026-11-18.<br><br>"
        "<b>Rain and temperature:</b> NOAA National Centers for Environmental Information, Global Historical "
        "Climatology Network Daily Summaries, Dallas Love Field (USW00013960), ncei.noaa.gov, accessed "
        "2026-12-06."
        "</div>", unsafe_allow_html=True)

# weather.py
# What-if: does the weather on the day of a Dallas murder line up with how many
# murders happen and whether they get solved?
#
# Run it from the project's top folder (after python -m src.get_data and
# python -m src.fetch_city):
#     python -m src.weather
#
# PRE-REGISTERED (written down before any weather result was looked at):
#   H1 (primary):   Murders on a rainy day (at least 0.10 in of rain at Dallas
#                   Love Field) are MORE often unsolved than murders on dry days.
#                   Why we expected it: rain washes away physical evidence and
#                   keeps witnesses indoors.
#   H2 (secondary): Murders on a hot day (high of 95 F or more) differ in how
#                   often they are unsolved from murders on other days. No
#                   direction predicted: heat brings more people outside (more
#                   witnesses) but also more killings competing for detectives.
#   Only these two comparisons are the official result. Each is two-sided at 5%.
#   Everything else (the dashboard's sliders, murders per day) is exploration.
#
# Data: one row per murder from data/case.db, built exactly as in week 13
# (src/predict.py: unsolved = ucr_disp Open or Suspended), matched to NOAA's
# daily weather on the date the offense began (data/weather_dallas.csv).
#
# Writes reports/weather_results.txt (everything printed),
# reports/weather_whatif.csv (one row per pre-registered hypothesis) and
# reports/weather_days.csv (one row per day: rain, high, murders, unsolved),
# which the dashboard's weather sliders read. The daily file holds counts only.

from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import chi2
from statsmodels.stats.proportion import proportion_confint, proportions_ztest

# Settings (ALL CAPS = a value that doesn't change)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEATHER_FILE = PROJECT_ROOT / "data" / "weather_dallas.csv"
RESULTS_FILE = PROJECT_ROOT / "reports" / "weather_results.txt"
WHATIF_FILE = PROJECT_ROOT / "reports" / "weather_whatif.csv"
DAYS_FILE = PROJECT_ROOT / "reports" / "weather_days.csv"

FEED_START = "2014-06-01"     # The city's incident feed starts here (week 11); per-day counts start here too
RAIN_INCHES = 0.10            # H1: a "rainy day" has at least this much rain
HOT_F = 95                    # H2: a "hot day" has a high of at least this many degrees F
ALPHA = 0.05                  # Significance level for both tests
Z_95 = 1.96                   # 95% confidence interval multiplier

HYPOTHESES = [
    # (column, label for the group, label for everyone else, the pre-registered claim)
    ("rainy", f"rainy day (>= {RAIN_INCHES} in)", "dry day",
     "H1: rainy-day murders are more often unsolved"),
    ("hot", f"hot day (high >= {HOT_F} F)", "other days",
     "H2: hot-day murders differ in how often they are unsolved"),
]
CONTROLS = "year + C(division) + C(weaponused)"   # Adjusted check: same year, division and weapon


# ---------- Loading and matching ----------

def load_weather(path=WEATHER_FILE):
    """Read NOAA's daily file and add the two pre-registered day types."""
    weather = pd.read_csv(path, parse_dates=["DATE"])
    weather["rainy"] = (weather["PRCP"] >= RAIN_INCHES).astype(int)
    weather["hot"] = (weather["TMAX"] >= HOT_F).astype(int)
    weather.loc[weather["PRCP"].isna(), "rainy"] = np.nan   # Unknown rain stays unknown, not "dry"
    return weather


def merge_weather(cases, weather):
    """Attach each murder's weather by the date the offense began; return (merged, rows without weather)."""
    cases = cases.copy()
    cases["date"] = pd.to_datetime(cases["date1"].str[:10], format="%Y-%m-%d")
    merged = cases.merge(weather.rename(columns={"DATE": "date"}), on="date", how="left")
    no_weather = int(merged["TMAX"].isna().sum())
    return merged.dropna(subset=["TMAX"]), no_weather


def build_daily(merged, weather, start=FEED_START):
    """One row per day from the feed's start to the last murder: rain, high, murders that day, unsolved that day.

    Days with no murder are kept (murders = 0): they are what makes 'murders per day' meaningful.
    """
    end = merged["date"].max()
    days = weather[(weather["DATE"] >= start) & (weather["DATE"] <= end)][["DATE", "PRCP", "TMAX"]]
    counts = merged.groupby("date")["unsolved"].agg(murders="size", unsolved="sum")
    days = days.set_index("DATE").join(counts).fillna({"murders": 0, "unsolved": 0})
    days = days.astype({"murders": int, "unsolved": int}).rename_axis("date").reset_index()
    return days


# ---------- Comparisons (also used by the dashboard's sliders) ----------

def rate_per_day(murders, days):
    """Murders per day with an exact 95% Poisson interval: (rate, low, high)."""
    if days == 0:
        return np.nan, np.nan, np.nan
    low = chi2.ppf(0.025, 2 * murders) / 2 / days if murders > 0 else 0.0
    high = chi2.ppf(0.975, 2 * murders + 2) / 2 / days
    return murders / days, low, high


def share_unsolved(unsolved, murders):
    """Share unsolved with a 95% Wilson interval (behaves well for small groups): (rate, low, high)."""
    if murders == 0:
        return np.nan, np.nan, np.nan
    low, high = proportion_confint(unsolved, murders, alpha=ALPHA, method="wilson")
    return unsolved / murders, low, high


def compare_days(days, chosen):
    """Compare the chosen days (a True/False Series over days) with all other days.

    Returns counts, murders per day and share unsolved for both groups (each with a
    95% range), plus the two what-ifs:
      extra_murders: murders on the chosen days beyond what a typical other day would
                     have had (negative = fewer)
      extra_solved:  murders that would have been solved if the chosen days' murders
                     had been solved at the other days' rate (negative = fewer)
    """
    inside, outside = days[chosen], days[~chosen]
    d_in, d_out = len(inside), len(outside)
    m_in, m_out = int(inside["murders"].sum()), int(outside["murders"].sum())
    u_in, u_out = int(inside["unsolved"].sum()), int(outside["unsolved"].sum())
    pd_in, pd_in_lo, pd_in_hi = rate_per_day(m_in, d_in)
    pd_out, pd_out_lo, pd_out_hi = rate_per_day(m_out, d_out)
    us_in, us_in_lo, us_in_hi = share_unsolved(u_in, m_in)
    us_out, us_out_lo, us_out_hi = share_unsolved(u_out, m_out)

    # What-if 1: murders on those days vs a typical other day (normal approximation)
    extra_murders = m_in - d_in * pd_out if d_out else np.nan
    se_murders = np.sqrt(m_in + (d_in ** 2) * (m_out / d_out ** 2)) if d_out else np.nan
    # What-if 2: solved at the other days' rate
    diff = us_in - us_out
    se_diff = (np.sqrt(us_in * (1 - us_in) / m_in + us_out * (1 - us_out) / m_out)
               if m_in and m_out else np.nan)
    return {
        "days": d_in, "other_days": d_out, "murders": m_in, "other_murders": m_out,
        "per_day": pd_in, "per_day_low": pd_in_lo, "per_day_high": pd_in_hi,
        "other_per_day": pd_out, "other_per_day_low": pd_out_lo, "other_per_day_high": pd_out_hi,
        "unsolved_rate": us_in, "unsolved_low": us_in_lo, "unsolved_high": us_in_hi,
        "other_unsolved_rate": us_out, "other_unsolved_low": us_out_lo, "other_unsolved_high": us_out_hi,
        "extra_murders": extra_murders,
        "extra_murders_low": extra_murders - Z_95 * se_murders, "extra_murders_high": extra_murders + Z_95 * se_murders,
        "extra_solved": m_in * diff,
        "extra_solved_low": m_in * (diff - Z_95 * se_diff), "extra_solved_high": m_in * (diff + Z_95 * se_diff),
    }


def by_threshold(days, column, thresholds):
    """compare_days for 'column >= t' at each threshold, one row per threshold (for a chart)."""
    return pd.DataFrame([{"threshold": t, **compare_days(days, days[column] >= t)} for t in thresholds])


def by_band(days, column, edges, labels):
    """Murders per day and share unsolved for each band of a column (e.g. 10-degree bands of the daily high)."""
    bands = pd.cut(days[column], edges, labels=labels, right=False)
    rows = []
    for label in labels:
        group = days[bands == label]
        per_day = rate_per_day(int(group["murders"].sum()), len(group))
        unsolved = share_unsolved(int(group["unsolved"].sum()), int(group["murders"].sum()))
        rows.append({"band": label, "days": len(group), "murders": int(group["murders"].sum()),
                     "per_day": per_day[0], "per_day_low": per_day[1], "per_day_high": per_day[2],
                     "unsolved_rate": unsolved[0], "unsolved_low": unsolved[1], "unsolved_high": unsolved[2]})
    return pd.DataFrame(rows)


# ---------- The pre-registered tests (one row per murder) ----------

def compare(merged, column):
    """Unsolved rate in the group vs everyone else, the difference with a 95% CI, and a two-sided z-test."""
    data = merged.dropna(subset=[column])
    group = data[data[column] == 1]["unsolved"]
    rest = data[data[column] == 0]["unsolved"]
    p1, p0 = group.mean(), rest.mean()
    diff = p1 - p0
    se = np.sqrt(p1 * (1 - p1) / len(group) + p0 * (1 - p0) / len(rest))
    _, p_value = proportions_ztest([group.sum(), rest.sum()], [len(group), len(rest)])
    return {"n_group": len(group), "n_rest": len(rest), "unsolved_group": p1, "unsolved_rest": p0,
            "difference": diff, "ci_low": diff - Z_95 * se, "ci_high": diff + Z_95 * se, "p_value": p_value}


def adjusted_odds_ratio(merged, column):
    """Same comparison inside a logistic regression that also holds year, division and weapon fixed."""
    import statsmodels.formula.api as smf    # Imported here so the dashboard can import this file quickly
    data = merged.dropna(subset=[column])
    fit = smf.logit(f"unsolved ~ {column} + {CONTROLS}", data=data).fit(disp=False)
    low, high = np.exp(fit.conf_int().loc[column])
    return {"odds_ratio": np.exp(fit.params[column]), "or_low": low, "or_high": high,
            "or_p_value": fit.pvalues[column]}


def what_if(result):
    """If the group's murders had been solved at everyone else's rate: how many more (negative = fewer) solved.

    A positive difference means the group was MORE often unsolved, so solving it at
    the other days' rate would have solved that many more murders.
    """
    n = result["n_group"]
    return {"extra_solved": n * result["difference"],
            "extra_solved_low": n * result["ci_low"], "extra_solved_high": n * result["ci_high"]}


def verdict(result):
    """Plain-English verdict for one pre-registered test."""
    if result["p_value"] >= ALPHA:
        return "NOT SUPPORTED: the difference is within what chance alone produces."
    direction = "more" if result["difference"] > 0 else "less"
    return f"SUPPORTED at the 5% level: the group is {direction} often unsolved."


def main():
    """Merge murders with weather, run the two pre-registered tests, and save the results and the daily table."""
    from src.predict import clean_incidents, load_incidents   # Only the command-line run needs case.db
    cases, notes = clean_incidents(load_incidents())
    weather = load_weather()
    merged, no_weather = merge_weather(cases, weather)
    days = build_daily(merged, weather)
    before_feed = int((merged["date"] < FEED_START).sum())

    lines = [f"Murders (one per case, week 13 rules): {len(cases)}",
             *[f"  {note}" for note in notes],
             f"Matched to a weather day: {len(merged)} ({no_weather} without weather)",
             f"Unsolved overall: {merged['unsolved'].mean():.1%}",
             f"Rainy days among murders: {int(merged['rainy'].sum())}  "
             f"(rain unknown for {int(merged['rainy'].isna().sum())})",
             f"Hot days among murders: {int(merged['hot'].sum())}", ""]

    rows = []
    for column, group_label, rest_label, claim in HYPOTHESES:
        result = compare(merged, column)
        result.update(adjusted_odds_ratio(merged, column))
        result.update(what_if(result))
        rows.append({"hypothesis": claim, "group": group_label, "rest": rest_label, **result})
        lines += [claim,
                  f"  {group_label}: {result['unsolved_group']:.1%} unsolved of {result['n_group']}",
                  f"  {rest_label}: {result['unsolved_rest']:.1%} unsolved of {result['n_rest']}",
                  f"  difference: {result['difference']:+.1%} "
                  f"(95% CI {result['ci_low']:+.1%} to {result['ci_high']:+.1%}), p = {result['p_value']:.3f}",
                  f"  same year, division and weapon: odds ratio {result['odds_ratio']:.2f} "
                  f"(95% CI {result['or_low']:.2f} to {result['or_high']:.2f}), p = {result['or_p_value']:.3f}",
                  f"  what-if, solved at the '{rest_label}' rate: {result['extra_solved']:+.1f} murders solved "
                  f"(95% CI {result['extra_solved_low']:+.0f} to {result['extra_solved_high']:+.0f})",
                  f"  verdict: {verdict(result)}", ""]

    lines += [f"Daily table for the dashboard: {len(days)} days, {FEED_START} to {days['date'].max().date()}, "
              f"{int(days['murders'].sum())} murders ({before_feed} murders before {FEED_START} left out: "
              "the feed was not yet running, so per-day counts there would be too low)", ""]

    text = "\n".join(lines)
    print(text)
    RESULTS_FILE.parent.mkdir(exist_ok=True)
    RESULTS_FILE.write_text(text + "\n", encoding="utf-8")
    pd.DataFrame(rows).to_csv(WHATIF_FILE, index=False)
    days.to_csv(DAYS_FILE, index=False)
    for path in (RESULTS_FILE, WHATIF_FILE, DAYS_FILE):
        print(f"wrote {path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":     # Run main() only when this file is run directly
    main()

# predict.py
# Week 13 "The Models": which case attributes forecast that a Dallas murder
# stays unsolved? Option B: the city's own murder incidents in data/case.db
# (week 11), June 2014 to present.
#
# Run it from the project's top folder (after python -m src.fetch_city):
#     python -m src.predict
#   1. Builds the feature table from the incidents table in data/case.db.
#   2. Splits 75/25 with random_state=42 and trains three models:
#      logistic regression, a depth-4 decision tree, and a small neural net (MLP).
#   3. Prints one table of train and test accuracy plus the majority-class
#      baseline, then the feature importances, and saves the tree's
#      importances to reports/feature_importances.csv for week 14.
#
# TARGET RULE (exact, from the values ucr_disp actually holds):
#   unsolved = 1 when ucr_disp is "Open" or "Suspended"
#   unsolved = 0 for "CBA ..." (cleared by arrest), "CBEA ..." (cleared by
#              exceptional means) and "Closed"
# This is the FBI's meaning of cleared (exceptional clearances count as solved),
# NOT the Washington Post's (arrest only). status says the same thing as
# ucr_disp row for row, so it is never used as a feature (that would leak the answer).
#
# FEATURES: only facts known when the murder is first reported.
#   when:  year (servyr), month, hour, day of week
#   where: division, premise, lat, lon
#   who:   victim race (comprace), victim sex (compsex), victimtype
#   how:   weapon (weaponused)
# Left out on purpose, because investigators fill them in or change them as the
# case develops, so they can carry the answer: status, ucr_disp, mo (the
# narrative says "unknown suspect"), gang, drug, offincident (reclassified
# after the fact), followup1/2, upzdate. Officer and victim names are never used.

from pathlib import Path
import sqlite3
import pandas as pd
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

# Settings (ALL CAPS = a value that doesn't change)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CASE_DB = PROJECT_ROOT / "data" / "case.db"
IMPORTANCES_FILE = PROJECT_ROOT / "reports" / "feature_importances.csv"   # Week 14's Model tab reads this
WEAPON_SUMMARY_FILE = PROJECT_ROOT / "reports" / "weapon_summary.csv"     # Counts only, for the dashboard
RACE_SUMMARY_FILE = PROJECT_ROOT / "reports" / "victim_race_summary.csv"  # Counts only, for the dashboard

QUERY = """SELECT incidentnum, servyr, month1, time1, date1, division, premise,
                  lat, lon, comprace, compsex, victimtype, weaponused, ucr_disp
           FROM incidents"""
UNSOLVED_DISPOSITIONS = ["Open", "Suspended"]          # Every other ucr_disp value means cleared
NUMERIC_FEATURES = ["year", "month", "hour", "weekday", "lat", "lon"]
CATEGORY_FEATURES = ["division", "premise", "weaponused", "comprace", "compsex", "victimtype"]
MIN_CATEGORY_COUNT = 20           # Categories rarer than this are pooled into "Other (rare)"
RARE_LABEL = "Other (rare)"
MISSING_LABEL = "Unknown"

TEST_SHARE = 0.25                 # 75/25 split
RANDOM_STATE = 42                 # Fixed everywhere, so a reviewer gets the same numbers
TREE_DEPTH = 4
MLP_LAYERS = (32, 16)
MLP_MAX_ITER = 500
LOGISTIC_MAX_ITER = 1000
TOP_IMPORTANCES = 10
CV_FOLDS = 5                      # Robustness check: does the one-split result survive 5 different splits?
FEATURE_GROUPS = {                # Kinds of fact, each tested alone
    "when": ["year", "month", "hour", "weekday"],
    "where": ["lat", "lon", "division", "premise"],
    "who": ["comprace", "compsex", "victimtype"],
    "weapon": ["weaponused"],
}
RATE_COLUMNS = ["weaponused", "compsex", "comprace", "division"]   # Plain unsolved rates printed for the notes

# The feed has 27 weapon labels; the dashboard ranks these readable groups instead.
# Anything not listed counts as "Other"; a blank weapon counts as "Unknown".
WEAPON_GROUPS = {
    "Handgun": ["Handgun"],
    "Gun, type not recorded": ["Firearm (Type Not Stated)"],
    "Rifle, shotgun or assault weapon": ["Rifle", "Shotgun", "Assault Weapon"],
    "Other gun": ["Other Firearm", "Other Gun"],
    "Knife or cutting tool": ["Other Cutting Stabbing Inst.", "Pocket Knife", "Butcher Knife", "Switchblade"],
    "Hands, fists or feet": ["Personal Weapons (Hands-Feet ETC)"],
    "Blunt object": ["Blunt Object", "BlackJack/Club/Brick/Bat/Tire Iron", "Missile/Rock"],
    "Vehicle": ["Vehicle", "Motor Vehicle"],
    "Unknown": ["Unknown", ""],
}
OTHER_WEAPON = "Other"
RACE_RARE_LABEL = "Other or unknown"     # Victim races with under 20 cases (and "Unknown") pooled
RACE_TEST_MIN = 30                      # Only groups this big go into the chi-square test


def load_incidents(path=CASE_DB):
    """Read the columns the model may use (plus the target) from case.db."""
    with sqlite3.connect(path) as con:
        return pd.read_sql(QUERY, con)


def pool_rare(values, min_count=MIN_CATEGORY_COUNT):
    """Fill blanks with 'Unknown' and pool categories seen fewer than min_count times into 'Other (rare)'."""
    values = values.fillna(MISSING_LABEL)
    counts = values.value_counts()
    rare = counts[counts < min_count].index
    return values.where(~values.isin(rare), RARE_LABEL)


def clean_incidents(incidents):
    """Return (cases, notes): one row per incident with the target and time fields added; notes say which rows were lost and why."""
    c = incidents.copy()
    notes = []

    # Several victims in one incident share one case number and one outcome.
    # Keep one row per case, so the same case can't land in both train and test.
    before = len(c)
    c = c.drop_duplicates(subset="incidentnum", keep="first")
    notes.append(f"{before - len(c)} extra victim rows dropped (same incident, same outcome)")

    before = len(c)
    c = c.dropna(subset=["lat", "lon"])
    notes.append(f"{before - len(c)} rows dropped for missing lat/lon")

    c["unsolved"] = c["ucr_disp"].isin(UNSOLVED_DISPOSITIONS).astype(int)
    c["year"] = pd.to_numeric(c["servyr"])
    c["month"] = pd.to_datetime(c["month1"], format="%B").dt.month
    c["hour"] = pd.to_datetime(c["time1"], format="%H:%M").dt.hour
    c["weekday"] = pd.to_datetime(c["date1"].str[:10], format="%Y-%m-%d").dt.dayofweek   # Monday = 0
    for column in CATEGORY_FEATURES:
        c[column] = pool_rare(c[column])
    return c, notes


def build_features(incidents):
    """Turn incident rows into (X, y, notes) for the models."""
    c, notes = clean_incidents(incidents)
    X = pd.get_dummies(c[NUMERIC_FEATURES + CATEGORY_FEATURES], columns=CATEGORY_FEATURES,
                       drop_first=True, dtype=int)
    return X, c["unsolved"], notes


def make_models():
    """The three models from the supplement, all with a fixed random_state."""
    return {
        "logistic": make_pipeline(StandardScaler(), LogisticRegression(max_iter=LOGISTIC_MAX_ITER)),
        "tree": DecisionTreeClassifier(max_depth=TREE_DEPTH, random_state=RANDOM_STATE),
        "mlp": make_pipeline(StandardScaler(),
                             MLPClassifier(hidden_layer_sizes=MLP_LAYERS, max_iter=MLP_MAX_ITER,
                                           random_state=RANDOM_STATE)),
    }


def run_models(X, y):
    """Split 75/25, fit all three models, and return (models, scores table, baseline test accuracy)."""
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=TEST_SHARE, random_state=RANDOM_STATE)
    models = make_models()
    rows = []
    for name, model in models.items():
        model.fit(X_tr, y_tr)
        rows.append({"model": name, "train": model.score(X_tr, y_tr), "test": model.score(X_te, y_te)})
    baseline = max(y_te.mean(), 1 - y_te.mean())   # Accuracy of always guessing the more common outcome
    return models, pd.DataFrame(rows), baseline


def cross_validated(X, y):
    """Robustness check: 5-fold accuracy (mean, sd) for the baseline and each model, on the same features."""
    folds = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    candidates = {"baseline": DummyClassifier(strategy="most_frequent"), **make_models()}
    rows = []
    for name, model in candidates.items():
        scores = cross_val_score(model, X, y, cv=folds)
        rows.append({"model": name, "cv_mean": scores.mean(), "cv_sd": scores.std()})
    return pd.DataFrame(rows)


def feature_group_scores(X, y):
    """Which kind of fact carries the signal? 5-fold logistic accuracy using one feature group at a time."""
    folds = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    rows = []
    for group, sources in FEATURE_GROUPS.items():
        columns = [c for c in X.columns if c in sources or c.startswith(tuple(f"{s}_" for s in sources))]
        scores = cross_val_score(make_models()["logistic"], X[columns], y, cv=folds)
        rows.append({"features": group, "n_columns": len(columns), "cv_mean": scores.mean()})
    return pd.DataFrame(rows)


def unsolved_rates(cases, column):
    """Count and share unsolved for each value of one category, largest group first."""
    return (cases.groupby(column)["unsolved"].agg(cases="count", unsolved_rate="mean")
            .sort_values("cases", ascending=False))


def weapon_group(label):
    """Put one of the feed's weapon labels into a readable group."""
    label = "" if pd.isna(label) else label
    for group, labels in WEAPON_GROUPS.items():
        if label in labels:
            return group
    return OTHER_WEAPON


def weapon_summary(incidents, cases):
    """Murders and unsolved counts per weapon group and year, for the dashboard.

    cases come from clean_incidents (one row per case), which pools rare weapons
    into "Other (rare)", so the original label is looked up in incidents instead.
    """
    original = incidents.drop_duplicates("incidentnum").set_index("incidentnum")["weaponused"]
    grouped = cases.assign(weapon=cases["incidentnum"].map(original).map(weapon_group))
    return (grouped.groupby(["weapon", "year"])["unsolved"].agg(murders="count", unsolved="sum")
            .reset_index())


def race_summary(cases):
    """Murders, unsolved, share unsolved (with a 95% Wilson range) per victim race.

    p_value is one chi-square test of whether the share unsolved differs across the
    groups with at least RACE_TEST_MIN cases; it is the same on every row.
    """
    from scipy.stats import chi2_contingency
    from statsmodels.stats.proportion import proportion_confint
    table = (cases.assign(race=cases["comprace"].replace({RARE_LABEL: RACE_RARE_LABEL}))
             .groupby("race")["unsolved"].agg(murders="count", unsolved="sum").reset_index())
    low, high = proportion_confint(table["unsolved"], table["murders"], method="wilson")
    tested = table[table["murders"] >= RACE_TEST_MIN]
    counts = pd.DataFrame({"unsolved": tested["unsolved"], "solved": tested["murders"] - tested["unsolved"]})
    p_value = chi2_contingency(counts)[1] if len(tested) > 1 else float("nan")
    return table.assign(share=table["unsolved"] / table["murders"], share_low=low, share_high=high,
                        p_value=p_value).sort_values("murders", ascending=False)


def importances(models, columns):
    """Return (logistic coefficients, tree importances), each as a Series indexed by feature."""
    logit = models["logistic"].named_steps["logisticregression"]
    coefs = pd.Series(logit.coef_[0], index=columns).sort_values()
    tree_imp = pd.Series(models["tree"].feature_importances_, index=columns).sort_values(ascending=False)
    return coefs, tree_imp


def main():
    """Build features, train and score three models, and save the tree's feature importances."""
    incidents = load_incidents()
    print(f"case.db incidents: {len(incidents)} rows")
    X, y, notes = build_features(incidents)
    for note in notes:
        print(f"  {note}")
    print(f"Feature table: {X.shape[0]} rows x {X.shape[1]} features")
    print(f"Base rate of unsolved (ucr_disp in {UNSOLVED_DISPOSITIONS}): {y.mean():.3f}")
    cases, _ = clean_incidents(incidents)
    print("ucr_disp values behind the target (share of cases):")
    print(cases["ucr_disp"].value_counts(normalize=True).round(3).to_string())

    models, scores, baseline = run_models(X, y)
    print("\nACCURACY (quote TEST only)")
    print(scores.round(3).to_string(index=False))
    print(f"baseline (always predict majority): {baseline:.3f}")

    coefs, tree_imp = importances(models, X.columns)
    print("\nLOGISTIC COEFFICIENTS (standardized; positive = associated with unsolved)")
    print(coefs.round(3).to_string())
    print(f"\nTREE FEATURE IMPORTANCES (top {TOP_IMPORTANCES})")
    print(tree_imp.head(TOP_IMPORTANCES).round(3).to_string())

    IMPORTANCES_FILE.parent.mkdir(exist_ok=True)
    tree_imp.rename_axis("feature").rename("importance").to_csv(IMPORTANCES_FILE)
    print(f"\nwrote {IMPORTANCES_FILE.relative_to(PROJECT_ROOT)}")
    weapon_summary(incidents, cases).to_csv(WEAPON_SUMMARY_FILE, index=False)
    print(f"wrote {WEAPON_SUMMARY_FILE.relative_to(PROJECT_ROOT)}")
    races = race_summary(cases)
    races.to_csv(RACE_SUMMARY_FILE, index=False)
    print(f"wrote {RACE_SUMMARY_FILE.relative_to(PROJECT_ROOT)}")
    print(races.round(3).to_string(index=False))

    print(f"\nROBUSTNESS: {CV_FOLDS}-FOLD CROSS-VALIDATED ACCURACY (same features, {CV_FOLDS} different splits)")
    print(cross_validated(X, y).round(3).to_string(index=False))
    print(f"\nEACH FEATURE GROUP ALONE ({CV_FOLDS}-fold logistic accuracy)")
    print(feature_group_scores(X, y).round(3).to_string(index=False))

    for column in RATE_COLUMNS:
        print(f"\nUNSOLVED RATE BY {column}")
        print(unsolved_rates(cases, column).round(2).to_string())


if __name__ == "__main__":     # Run main() only when this file is run directly
    main()

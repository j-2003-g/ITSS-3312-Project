# test_predict.py
# Tests for src/predict.py.
# The rule tests use a few hand-written rows, only to check that each data rule
# (target, de-duplication, rare categories) does what predict.py says it does.
# The model tests train only on the real data/case.db, and are skipped when it
# hasn't been built yet (data/ is gitignored: run python -m src.fetch_city).

import pandas as pd
import pytest
from src.predict import (CASE_DB, build_features, clean_incidents, importances, load_incidents, pool_rare,
                         race_summary, run_models, weapon_group, weapon_summary)


def incident(num, ucr_disp, lat=32.8):
    """One incidents row with the columns predict.py reads."""
    return {"incidentnum": num, "servyr": "2020", "month1": "March", "time1": "23:15",
            "date1": "2020-03-02 00:00:00.0000000", "division": "SOUTHEAST",
            "premise": "Apartment Residence", "lat": lat, "lon": -96.7, "comprace": "Black",
            "compsex": "Male", "victimtype": "Individual", "weaponused": "Handgun",
            "ucr_disp": ucr_disp}


def test_only_open_and_suspended_count_as_unsolved():
    rows = pd.DataFrame([incident(f"{i}-2020", d) for i, d in enumerate(
        ["Open", "Suspended", "CBA (Over Age 17)", "CBEA (Over Age 17)", "Closed"])])
    _, y, _ = build_features(rows)
    assert list(y) == [1, 1, 0, 0, 0]


def test_one_row_per_incident_and_missing_location_dropped():
    rows = pd.DataFrame([incident("1-2020", "Open"), incident("1-2020", "Open"),   # Two victims, one case
                         incident("2-2020", "Open", lat=None)])
    X, y, notes = build_features(rows)
    assert len(X) == len(y) == 1
    assert notes == ["1 extra victim rows dropped (same incident, same outcome)",
                     "1 rows dropped for missing lat/lon"]


def test_time_fields_parsed():
    X, _, _ = build_features(pd.DataFrame([incident("1-2020", "Open")]))
    row = X.iloc[0]
    assert (row["year"], row["month"], row["hour"], row["weekday"]) == (2020, 3, 23, 0)   # 2020-03-02 was a Monday


def test_rare_and_blank_categories_pooled():
    values = pd.Series(["Handgun"] * 3 + ["Shotgun", None])
    assert pool_rare(values, min_count=2).tolist() == ["Handgun"] * 3 + ["Other (rare)"] * 2


real_data = pytest.mark.skipif(not CASE_DB.exists(), reason="data/case.db not built: run python -m src.fetch_city")


@real_data
def test_no_answer_columns_in_features():
    X, _, _ = build_features(load_incidents())
    leaks = ["ucr_disp", "status", "mo", "gang", "drug", "offincident", "followup1", "followup2", "unsolved"]
    one_hot_prefixes = tuple(f"{leak}_" for leak in leaks)
    assert not [c for c in X.columns if c in leaks or c.startswith(one_hot_prefixes)]   # The column or its one-hot


@real_data
def test_three_models_scored_with_baseline_and_reproducible():
    X, y, _ = build_features(load_incidents())
    models, first, baseline = run_models(X, y)
    _, second, _ = run_models(X, y)
    assert first.model.tolist() == ["logistic", "tree", "mlp"]
    assert 0.5 <= baseline <= 1
    pd.testing.assert_frame_equal(first, second)      # random_state fixed everywhere
    coefs, tree_imp = importances(models, X.columns)
    assert set(coefs.index) == set(tree_imp.index) == set(X.columns)


# ---------- The weapon summary the dashboard reads ----------


def test_weapon_groups_keep_rare_labels_readable():
    assert weapon_group("Handgun") == "Handgun"
    assert weapon_group("Pocket Knife") == "Knife or cutting tool"
    assert weapon_group("Explosives") == "Other"                     # Not listed in any group
    assert weapon_group(None) == "Unknown"                           # Blank weapon


def test_weapon_summary_counts_cases_by_original_weapon():
    rows = [incident("1-2020", "Open"), incident("2-2020", "Closed"), incident("3-2020", "Open")]
    rows[2]["weaponused"] = "Pocket Knife"           # Rare, so clean_incidents pools it; the summary must not
    rows.append(dict(rows[0]))                       # Second victim row of case 1: still one case
    incidents = pd.DataFrame(rows)
    cases, _ = clean_incidents(incidents)
    summary = weapon_summary(incidents, cases).set_index("weapon")
    assert summary.loc["Handgun", "murders"] == 2 and summary.loc["Handgun", "unsolved"] == 1
    assert summary.loc["Knife or cutting tool", "murders"] == 1


def test_race_summary_shares_and_one_test_for_the_big_groups():
    cases = pd.DataFrame({"comprace": ["Black"] * 40 + ["White"] * 40 + ["Other (rare)"] * 2,
                          "unsolved": [1] * 20 + [0] * 20 + [1] * 10 + [0] * 30 + [1, 0]})
    table = race_summary(cases).set_index("race")
    assert table.loc["Black", "share"] == pytest.approx(0.5)
    assert table.loc["White", "share"] == pytest.approx(0.25)
    assert "Other or unknown" in table.index                       # Rare label renamed for readers
    assert table.loc["Black", "share_low"] < 0.5 < table.loc["Black", "share_high"]
    assert table["p_value"].nunique() == 1 and table["p_value"].iloc[0] < 0.05   # 50% vs 25% of 40 each

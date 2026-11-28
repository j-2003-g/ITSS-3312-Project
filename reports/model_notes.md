# Model Notes: What Predicts an Unsolved Dallas Murder? (Week 13)

Every number below is printed by `python -m src.predict` (seed `random_state=42`). A reviewer who runs it on the same `data/case.db` gets the same numbers.

## Data and target

- **Source:** City of Dallas OpenData, Police Incidents (`qv6i-rri7`), murder filter, fetched into `data/case.db` by `python -m src.fetch_city` (week 11). Service years 2014 (feed starts June 1) through 2026 (partial).
- **Rows:** 1,171 victim rows → 1,121 cases. 35 extra victim rows from multi-victim incidents were dropped (same case number, same outcome in every instance) so one case can't sit in both train and test; 15 rows with no coordinates were dropped.
- **Target rule (exact):** `unsolved = 1` when `ucr_disp` is `Open` or `Suspended`; `0` for `CBA` (cleared by arrest), `CBEA` (cleared by exceptional means) and `Closed`. Base rate unsolved: **48.3%**.
- **Definition of "cleared": the FBI's, not the Washington Post's.** Exceptional clearances (suspect dead, prosecution declined) count as solved here and are 13.0% of cases. Under the Post's arrest-only rule, roughly 61% of these cases would count as unsolved. These numbers are not comparable to the week 9 WaPo series.
- **Why not the WaPo file (Option A):** every Dallas row in the Post's file has victim age, sex and race recorded as `Unknown`, leaving only date and location.
- **Features (34 columns):** only facts known when the murder is first reported. When: year, month, hour, weekday. Where: division, premise, lat, lon. Who: victim race, victim sex, victim type. How: weapon. Categories with fewer than 20 cases are pooled into "Other (rare)".
- **Left out on purpose, because they can carry the answer:** `status` (identical to `ucr_disp`), `mo` (the narrative names an "unknown suspect" on open cases), `gang` and `drug` (filled in as the investigation develops, mostly `UNK`), `offincident` (reclassified after the fact), follow-up fields. No names of victims or officers are used.

## Scores

| Model | Train | **Test** |
|---|---|---|
| Logistic regression | 0.601 | **0.537** |
| Decision tree (depth 4) | 0.613 | **0.530** |
| Neural net (MLP 32-16) | 0.993 | **0.509** |
| Baseline: always predict "solved" | | **0.505** |

On the required 75/25 split, logistic regression beats the baseline by 3 points. **That margin is not robust:** across 5 cross-validation splits, logistic averages 0.523 (±0.036) against a baseline of 0.517, a gap smaller than its own spread. The neural net memorized the training set (0.993) and fell below the baseline on unseen cases; the simplest model is the best one here.

## Three findings

1. **Weapon.** A weapon recorded as a handgun is associated with a lower probability of a case remaining unsolved in the 2014–2026 Dallas data (46% unsolved, against 55% for "Firearm (Type Not Stated)" and 59% for "Unknown"; full-model test accuracy 0.537 vs baseline 0.505, and weapon is the only feature group that beats the baseline on its own, 0.541 in cross-validation vs 0.517); this is consistent with the national pattern, where weapon is one of the two strongest factors, and may reflect how much investigators knew about the case when the weapon was recorded rather than anything about the weapon itself.

2. **Victim sex.** A female victim is associated with a lower probability of a case remaining unsolved in the 2014–2026 Dallas data (37% unsolved across 129 cases, against 50% for male victims; test accuracy 0.537 vs baseline 0.505); this is consistent with the national pattern, and may reflect that women are more often killed by someone they know, a victim-offender relationship this data does not record, rather than the victim's sex itself.

3. **Division.** Murders in the North Central and Northeast divisions are associated with a lower probability of remaining unsolved in the 2014–2026 Dallas data (33% and 39% unsolved, against 51–52% in Southeast, South Central, Southwest and Northwest), but location adds no predictive power on its own (0.497 in cross-validation vs baseline 0.517; test accuracy 0.537 vs baseline 0.505 for the full model); this is consistent with national research linking lower clearance to the areas with the most killings, and may reflect differences in the kinds of cases each division handles rather than differences in how well each division investigates.

## What the model could not see

Nationally, **weapon and victim-offender relationship** dominate whether a murder is solved. This data has weapon but **no victim-offender relationship and no victim age**. The model cannot find what it was not given, so the weak scores describe the limits of the public feed as much as the limits of prediction.

## Cautions for week 14

- `reports/feature_importances.csv` (tree importances: lat 0.339, lon 0.257, year 0.252, handgun 0.098) comes from a model that barely beats guessing. The dashboard should say so next to the chart.
- Recent cases have had less time to be solved, and the public feed is a filtered research copy (week 11), so these are associations in the published records, not causes.

## Cross-examination

<!-- TODO after the cross-exam rounds in class: replace this section with what was actually said. -->

The two strongest attacks received in cross-examination were: ____ and ____. Our responses: ____.

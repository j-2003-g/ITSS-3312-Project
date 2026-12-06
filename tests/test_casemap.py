# test_casemap.py
# Tests for the summary src/casemap.py saves for the dashboard (counts only).

import pandas as pd
from src.casemap import save_summary


def test_summary_counts_open_cases(tmp_path):
    wapo = pd.DataFrame({"disposition": ["Open/No arrest", "Closed by arrest", "Closed without arrest",
                                         "Open/No arrest"]})
    file = tmp_path / "summary.csv"
    save_summary(wapo, file)
    saved = pd.read_csv(file)
    assert saved.homicides.iloc[0] == 4 and saved.open_no_arrest.iloc[0] == 2

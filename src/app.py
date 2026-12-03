
# Import Streamlit to create the interactive dashboard
import streamlit as st

# Import pandas to read, filter, and calculate data
import pandas as pd

# Import Streamlit components to display the HTML map
import streamlit.components.v1 as components

# Import Path to access existing files in the project
from pathlib import Path


# ==========================================
# PART 1: DASHBOARD SETUP
# ==========================================

# Configure the appearance of the dashboard
st.set_page_config(
    page_title="The Dallas Clearance Project",  # Browser tab title
    layout="wide"  # Use the full width of the browser
)

# Display the main title at the top of the dashboard
st.title("The Dallas Clearance Project")

# Display the course information and data sources
st.caption(
    "ITSS/OPRE 3312 | FBI UCR via Murder Accountability Project; "
    "Washington Post; Dallas OpenData"
)


# ==========================================
# PART 2: LOAD DATA
# ==========================================

# Cache the data so Streamlit does not repeatedly read
# the CSV file whenever the user interacts with the dashboard
@st.cache_data
def load_series():

    # Read the Week 9 CSV file and return it as a DataFrame
    return pd.read_csv("reports/dallas_series.csv")


# Call the function and store the returned DataFrame in s
s = load_series()

# Create four tabs and assign each tab to a variable
tab_series, tab_map, tab_whatif, tab_model = st.tabs(
    ["Series", "Map", "What-If", "Model"]
)


# ==========================================
# PART 3: SERIES TAB (WEEK 9)
# ==========================================

# Everything inside this block appears in the Series tab
with tab_series:

    # Find the earliest year in the dataset
    lo = int(s.year.min())

    # Find the latest year in the dataset
    hi = int(s.year.max())

    # Create a slider that allows users to select a year range
    # lo = minimum year, hi = maximum year
    # (lo, hi) = default selected range
    years = st.slider("Years", lo, hi, (lo, hi))

    # Filter the DataFrame using the selected year range
    # *years unpacks the starting and ending years
    # copy() prevents changes to the original DataFrame
    view = s[s.year.between(*years)].copy()

    # Convert clearance rates from decimals to percentages
    # For example, 0.62 becomes 62%
    view["clearance_pct"] = view.clearance * 100

    # Create a line chart showing clearance rates over time
    st.line_chart(
        view,  # DataFrame containing the filtered data
        x="year",  # Use year for the horizontal axis
        y="clearance_pct",  # Use clearance % for the vertical axis
        y_label="Clearance (%) - FBI definition"
    )

    # Display an explanation of the unusual clearance rate
    # observed between 2017 and 2018
    st.markdown(
        "**Suspicious year:** 2017 - clearance jumps to "
        "approximately 80%, then falls to 40% in 2018. "
        "This may reflect a reporting change rather than "
        "a change in police performance."
    )


# ==========================================
# PART 4: MAP TAB (WEEK 10)
# ==========================================

# Everything inside this block appears in the Map tab
with tab_map:

    # Locate the HTML map created in Week 10
    # read_text() reads the HTML file as a string
    # UTF-8 allows Python to read special characters
    html = Path("reports/dallas_map.html").read_text(
        encoding="utf-8"
    )

    # Embed the existing interactive HTML map
    # This allows us to reuse the map without recreating it
    components.html(
        html,  # HTML content of the map
        height=600,  # Set the map height to 600 pixels
        scrolling=False  # Disable scrolling inside the HTML frame
    )

    # Display information about the map and its data source
    st.caption(
        "1,567 Dallas homicides, 2007-2017. "
        "Orange = open / no arrest. "
        "Source: Washington Post."
    )


# ==========================================
# PART 5: WHAT-IF TAB
# ==========================================

# Everything inside this block appears in the What-If tab
with tab_whatif:

    # Display the main question for the counterfactual analysis
    st.header(
        "What if Dallas had held a different clearance rate?"
    )

    # Create a slider for the hypothetical clearance rate
    base = st.slider(
        "Counterfactual clearance %",  # Slider label
        30,  # Minimum clearance rate
        90,  # Maximum clearance rate
        62   # Default clearance rate
    )

    # Create a copy of the original dataset
    # This prevents changes to the original DataFrame
    cf = s.copy()

    # Calculate how many cases would have been cleared
    # at the hypothetical clearance rate for each year
    # Divide by 100 to convert the percentage into a decimal
    cf["cf_cleared"] = cf.reported * base / 100

    # Subtract actual cleared cases from hypothetical cleared cases
    # clip(lower=0) replaces negative differences with zero
    # This counts only additional clearances, not decreases
    extra = (cf.cf_cleared - cf.cleared).clip(lower=0)

    # Display the total additional cases across all years
    st.metric(
        "Additional cases that would have been cleared, 1965-2025",

        # sum() adds the additional cases across all years
        # int() converts the result into a whole number
        # :, adds commas to make large numbers easier to read
        f"{int(extra.sum()):,}"
    )

    # Explain that this calculation is hypothetical
    # and does not prove that the police could have solved
    # these additional cases in reality
    st.caption(
        "A model, not a promise. Assumes the clearance rate "
        "is a dial and nothing else changes. "
        "It says what outcomes would have been if rates had "
        "matched, not that anyone tried less hard."
    )


# ==========================================
# PART 6: MODEL TAB (WEEK 13)
# ==========================================

# Everything inside this block appears in the Model tab
with tab_model:

    # Read the feature importance results from Week 13
    imp = pd.read_csv(
        "reports/feature_importances.csv",

        # Use the first column as the feature names
        index_col=0

    # Convert the single-column DataFrame into a Series
    ).squeeze()

    # Display the first 10 feature importances as a bar chart
    # head(10) selects the first 10 entries from the file
    st.bar_chart(imp.head(10))

    # Display the first caution from our Week 13 teammate
    # The decision tree only slightly outperforms the baseline
    st.warning(
        "This decision tree model barely beats the baseline: "
        "53.0% test accuracy compared to 50.5%."
    )

    # Display the second caution from our Week 13 teammate
    # Recent cases have had less time to be investigated
    # The dataset is also a filtered copy of police records
    # Therefore, the findings do not establish causation
    st.caption(
        "Recent cases have had less time to be solved, "
        "and the public feed is a filtered research copy. "
        "These findings show associations, not causes."
    )

    # Create a heading for the three main findings
    st.subheader("Three Findings")

    # Finding 1: Weapon
    # Summarize the weapon finding from Week 13
    st.markdown(
        "**1. Weapon:** Cases involving handguns had a lower "
        "unsolved rate (46%) than cases with unknown weapons (59%)."
    )

    # Finding 2: Victim sex
    # Summarize the victim sex finding from Week 13
    st.markdown(
        "**2. Victim Sex:** Cases involving female victims had a "
        "lower unsolved rate (37%) than cases involving male "
        "victims (50%)."
    )

    # Finding 3: Division
    # Summarize the geographical finding from Week 13
    st.markdown(
        "**3. Division:** Southeast Dallas had a higher unsolved "
        "rate than North Central and Northeast Dallas."
    )

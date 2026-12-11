"""
Five Cities, Two Years — a Streamlit weather dashboard.
Data is read from a private AWS S3 bucket at runtime and cached.

How this file maps to the Project 2 steps:
  Step 1 (Choose Your Data)  -> data comes from S3 at runtime (see load_data); the CSV
                                was created and uploaded once by fetch_and_upload.py.
  Step 2 (Portfolio app)     -> 2.1 four chart types in tabs, 2.2 four sidebar widgets,
                                2.3 sidebar/columns/tabs layout, 2.4 fixed color palette,
                                2.5 intro + takeaways narrative, 2.6 @st.cache_data on the S3 read.
  Step 3 (Connect securely)  -> boto3 reads from S3; credentials come only from env vars.
  Step 4 (Deploy to Render)  -> Render runs: streamlit run app.py --server.port $PORT ...
"""
# --- Imports -----------------------------------------------------------------
# io/os: in-memory file handling and reading environment variables.
# boto3/botocore: AWS SDK used to read the CSV from S3 (Step 3.1).
# pandas/numpy: data wrangling; plotly: interactive charts; streamlit: the web app.
import io
import os

import boto3
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from botocore.exceptions import BotoCoreError, ClientError

# Step 3.2 — Keep credentials out of the code.
# Locally, python-dotenv loads AWS keys from a .env file (which is in .gitignore and
# never committed). On Render, the same values are set as environment variables in
# the dashboard, so this block simply does nothing there.
try:  # local dev convenience only; on Render, env vars come from the dashboard
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
# Step 2.3 — wide layout so the charts use the full browser width.
st.set_page_config(page_title="Five Cities, Two Years", page_icon="🌦️", layout="wide")

# Step 3.2 — bucket and object names are read from environment variables, not hardcoded,
# so the same code runs locally and on Render.
S3_BUCKET = os.getenv("S3_BUCKET")
S3_KEY = os.getenv("S3_KEY", "project2/city_weather_daily.csv")

# Step 2.4 — Deliberate QUALITATIVE palette for the five cities (categorical data).
# Color follows the city, never its rank — filtering never repaints survivors.
# Fixed categorical order from a colorblind-validated palette.
CITY_COLORS = {
    "Seattle": "#257de0",  # blue
    "Phoenix": "#f47230",  # orange
    "Miami":   "#00b894",  # aqua
    "Chicago": "#f2a600",  # yellow
    "Denver":  "#ee7fac",  # magenta
}
CITY_ORDER = list(CITY_COLORS)

# Step 2.2 — Options for the "Weather measure" widget. Each entry maps the label shown
# to the user -> (CSV column, SEQUENTIAL single-hue color scale used by the heatmap).
# Step 2.4 — sequential scales are used because these are magnitudes (darker = more).
METRICS = {
    "Daily high (°F)":        ("temp_max_f",   "Oranges"),
    "Daily mean (°F)":        ("temp_mean_f",  "Oranges"),
    "Daily low (°F)":         ("temp_min_f",   "Blues"),
    "Precipitation (in/day)": ("precip_in",    "Blues"),
    "Sunshine (hours/day)":   ("sunshine_hr",  "YlOrBr"),
    "Peak wind (mph)":        ("wind_max_mph", "Purples"),
}

# Shared chart styling so every chart looks consistent (clean white template,
# readable font size, horizontal legend above the plot).
CHART_LAYOUT = dict(
    template="plotly_white",
    font=dict(size=13),
    margin=dict(l=10, r=10, t=40, b=10),
    hoverlabel=dict(font_size=12),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
)


# ---------------------------------------------------------------------------
# Data — read from S3, cached so widgets don't re-hit S3 on every interaction
# ---------------------------------------------------------------------------
# Step 2.6 — @st.cache_data stores the result for 6 hours (ttl), so moving a slider or
#            changing a filter reuses the cached DataFrame instead of re-downloading from S3.
# Step 1   — The data is read from S3 at RUNTIME; no data file is bundled in the GitHub repo.
# Step 3.1 — Same boto3 pattern as Sessions 6 and 8: create an S3 client, get_object(),
#            then read the bytes into pandas.
@st.cache_data(ttl=60 * 60 * 6, show_spinner="Loading weather data from S3…")
def load_data(bucket: str, key: str) -> pd.DataFrame:
    s3 = boto3.client("s3")  # credentials come from env vars, never from code
    obj = s3.get_object(Bucket=bucket, Key=key)
    df = pd.read_csv(io.BytesIO(obj["Body"].read()), parse_dates=["date"])
    # Helper columns used by the heatmap (month) and the data table (daily temperature range).
    df["month"] = df["date"].dt.month
    df["month_name"] = df["date"].dt.strftime("%b")
    df["temp_range_f"] = df["temp_max_f"] - df["temp_min_f"]
    return df


# Friendly error handling: if configuration is missing or S3 can't be reached, show a
# clear message instead of a crash (important for a deployed, public app).
if not S3_BUCKET:
    st.error("S3_BUCKET is not set. Add it (plus AWS credentials) as environment variables.")
    st.stop()

try:
    df = load_data(S3_BUCKET, S3_KEY)
except (ClientError, BotoCoreError) as e:
    st.error(f"Couldn't read s3://{S3_BUCKET}/{S3_KEY}. Check credentials and bucket/key names.")
    st.caption(f"Details: {type(e).__name__}")
    st.stop()

# ---------------------------------------------------------------------------
# Sidebar controls — every widget changes the views below
# ---------------------------------------------------------------------------
# Step 2.2 — Four interactive widgets; each one changes what the charts display.
# Step 2.3 — Placed in the sidebar so controls are separate from the content.
# (Session 22: "zoom and filter" happens here.)
with st.sidebar:
    st.header("Controls")
    # Widget 1: choose which cities to compare.
    cities = st.multiselect("Cities", CITY_ORDER, default=CITY_ORDER,
                            help="Colors stay fixed per city when you filter.")
    # Widget 2: choose which weather measure the charts show.
    metric_label = st.selectbox("Weather measure", list(METRICS))
    # Widget 3: zoom into a date range.
    min_d, max_d = df["date"].min().date(), df["date"].max().date()
    date_range = st.slider("Date range", min_value=min_d, max_value=max_d,
                           value=(min_d, max_d), format="MMM YYYY")
    # Widget 4: rolling-average window for the trend chart (1 = raw daily values).
    window = st.slider("Smoothing (rolling days)", 1, 60, 14,
                       help="Rolling average applied to the trend chart. 1 = raw daily values.")
    st.divider()
    st.caption("Data: Open-Meteo Historical Weather API (ERA5 reanalysis), "
               "stored in AWS S3 and cached for 6 hours.")

if not cities:
    st.warning("Pick at least one city in the sidebar.")
    st.stop()

# Apply the widget choices: filter the cached DataFrame down to the selected cities and
# dates. Every chart below is drawn from `view`, so all of them respond to the widgets.
col, seq_scale = METRICS[metric_label]
measure_name, unit = metric_label.rstrip(")").split(" (")
mask = (df["city"].isin(cities)
        & (df["date"].dt.date >= date_range[0])
        & (df["date"].dt.date <= date_range[1]))
view = df.loc[mask].copy()
present = [c for c in CITY_ORDER if c in cities]

# ---------------------------------------------------------------------------
# Intro + headline numbers
# ---------------------------------------------------------------------------
# Step 2.5 — Narrative introduction: what the app shows and why it matters.
st.title("Five Cities, Two Years")
st.markdown(
    "How different is the weather across America, really? This dashboard compares "
    "**daily weather in Seattle, Phoenix, Miami, Chicago and Denver for 2023–2024**: "
    "how each city's year unfolds, how predictable its days are, and whether sunny "
    "days are actually hot days. Use the sidebar to filter cities, switch the "
    "measure, and zoom into a date range."
)

# Headline numbers (Session 22: "overview first").
# Step 2.3 — st.columns places the four metrics side by side.
city_means = view.groupby("city")[col].mean().reindex(present)
k1, k2, k3, k4 = st.columns(4)
k1.metric(f"Highest avg · {measure_name}",
          city_means.idxmax(), f"{city_means.max():.1f} {unit}", delta_color="off", delta_arrow="off")
k2.metric(f"Lowest avg · {measure_name}",
          city_means.idxmin(), f"{city_means.min():.1f} {unit}", delta_color="off", delta_arrow="off")
hottest = view.loc[view["temp_max_f"].idxmax()]
k3.metric("Hottest single day", f"{hottest['temp_max_f']:.0f} °F",
          f"{hottest['city']}, {hottest['date']:%b %d %Y}", delta_color="off", delta_arrow="off")
k4.metric("Days in view", f"{view['date'].nunique():,}",
          f"{len(view):,} city-days", delta_color="off", delta_arrow="off")

# ---------------------------------------------------------------------------
# Tabs — one question per tab
# ---------------------------------------------------------------------------
# Step 2.3 — Tabs organize the charts so the page isn't one long scroll.
# Step 2.1 — Four distinct chart types covering four categories:
#            trend over time, amounts/comparison, distribution, relationship.
t_trend, t_season, t_dist, t_rel, t_data = st.tabs(
    ["📈 Trend over time", "🗓️ Seasonal pattern", "📦 Day-to-day spread",
     "☀️ Sun vs. heat", "🔎 Data"])

# 1) CHANGE OVER TIME — line chart (one y-axis, rolling mean)
#    Step 2.1 category: trend over time. Uses widgets 1–4 (cities, measure, dates, smoothing).
with t_trend:
    st.subheader(f"{metric_label}: {window}-day rolling average")
    st.caption("Lines show how each city's year unfolds. Smoothing removes day-to-day noise "
               "so the seasonal shape is readable; drag the slider to 1 for raw values.")
    trend = (view.sort_values("date")
                 .assign(smoothed=lambda d: d.groupby("city")[col]
                         .transform(lambda s: s.rolling(window, min_periods=1).mean())))
    fig = px.line(trend, x="date", y="smoothed", color="city",
                  color_discrete_map=CITY_COLORS, category_orders={"city": present},
                  labels={"smoothed": metric_label, "date": ""})
    fig.update_traces(line=dict(width=2),
                      hovertemplate="%{x|%b %d, %Y}<br>%{y:.1f}<extra>%{fullData.name}</extra>")
    fig.update_layout(**CHART_LAYOUT, hovermode="x unified", height=440)
    if col in ("precip_in", "sunshine_hr", "wind_max_mph"):
        fig.update_yaxes(rangemode="tozero")  # quantities with a true zero start at zero
    st.plotly_chart(fig, width="stretch")

# 2) PATTERN / MAGNITUDE — month x city heatmap, single-hue sequential scale
#    Step 2.1 category: amounts/comparison. Step 2.4: sequential color for magnitude.
#    Values are printed in each cell so the chart doesn't rely on color alone.
with t_season:
    st.subheader(f"Average {measure_name.lower()} by month ({unit})")
    st.caption("Darker = more. Read across a row to see a city's seasons; read down a "
               "column to compare cities in the same month.")
    month_order = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                   "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    heat = (view.groupby(["city", "month_name"])[col].mean()
                .unstack().reindex(index=present, columns=month_order))
    fig = go.Figure(go.Heatmap(
        z=heat.values, x=heat.columns, y=heat.index, colorscale=seq_scale,
        text=np.round(heat.values, 1), texttemplate="%{text}", textfont=dict(size=12),
        xgap=2, ygap=2, colorbar=dict(title=dict(text=unit)),
        hovertemplate="%{y}, %{x}<br>%{z:.2f}<extra></extra>"))
    fig.update_layout(**CHART_LAYOUT, height=120 + 60 * len(present))
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(fig, width="stretch")

# 3) DISTRIBUTION — box plot of daily values
#    Step 2.1 category: distribution. Shows how predictable each city's weather is.
with t_dist:
    st.subheader(f"How much does the {measure_name.lower()} vary from day to day?")
    st.caption("Each box spans the middle 50% of days; the line is the median, whiskers reach "
               "typical extremes, dots are outlier days. A tall box = less predictable weather.")
    fig = px.box(view, x="city", y=col, color="city", points="outliers",
                 color_discrete_map=CITY_COLORS, category_orders={"city": present},
                 labels={col: metric_label, "city": ""})
    fig.update_traces(marker=dict(size=4, opacity=0.5), line=dict(width=1.5))
    fig.update_layout(**CHART_LAYOUT, showlegend=False, height=440)
    if col in ("precip_in", "sunshine_hr", "wind_max_mph"):
        fig.update_yaxes(rangemode="tozero")
    st.plotly_chart(fig, width="stretch")

# 4) RELATIONSHIP — scatter, faceted small multiples (avoids 5 overlapping colors)
#    Step 2.1 category: relationship. A least-squares line (np.polyfit) is added per city,
#    and the slopes feed the third takeaway below.
with t_rel:
    st.subheader("Are sunnier days hotter days?")
    st.caption("Each dot is one day. One panel per city with the same axes, so slopes are "
               "directly comparable. The dark line is a least-squares fit.")
    fig = px.scatter(view, x="sunshine_hr", y="temp_max_f", color="city",
                     facet_col="city", facet_col_spacing=0.03,
                     color_discrete_map=CITY_COLORS, category_orders={"city": present},
                     opacity=0.35,
                     labels={"sunshine_hr": "Sunshine (hours)", "temp_max_f": "Daily high (°F)"},
                     hover_data={"date": "|%b %d, %Y", "city": False})
    fig.update_traces(marker=dict(size=5))
    slopes = {}
    for i, c in enumerate(present, start=1):
        d = view[view["city"] == c].dropna(subset=["sunshine_hr", "temp_max_f"])
        if len(d) > 2:
            m, b = np.polyfit(d["sunshine_hr"], d["temp_max_f"], 1)
            slopes[c] = m
            xs = np.array([d["sunshine_hr"].min(), d["sunshine_hr"].max()])
            fig.add_trace(go.Scatter(x=xs, y=m * xs + b, mode="lines",
                                     line=dict(color="#333333", width=2),
                                     showlegend=False, hoverinfo="skip"), row=1, col=i)
    fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
    fig.update_layout(**CHART_LAYOUT, showlegend=False, height=420)
    st.plotly_chart(fig, width="stretch")
    if slopes:
        st.markdown(" · ".join(f"**{c}**: {s:+.1f} °F per extra hour of sun"
                               for c, s in slopes.items()))

# 5) Data table — Session 22 "details on demand": the exact filtered rows, downloadable.
with t_data:
    st.subheader("Filtered data")
    st.dataframe(view.drop(columns=["month", "month_name"]).sort_values(["city", "date"]),
                 width="stretch", hide_index=True)
    st.download_button("Download filtered CSV", view.to_csv(index=False).encode(),
                       "filtered_weather.csv", "text/csv")

# ---------------------------------------------------------------------------
# Takeaways — computed from the current view, so they update with the filters
# ---------------------------------------------------------------------------
# Step 2.5 — Closing takeaway: three conclusions calculated from the filtered data,
# so the story stays accurate whatever the user selects.
st.divider()
st.subheader("Takeaways")
spread = view.groupby("city")["temp_max_f"].std().reindex(present)
rain_days = (view.assign(wet=view["precip_in"] >= 0.01)
                 .groupby("city")["wet"].mean().reindex(present) * 100)
lines = [
    f"**Most predictable highs:** {spread.idxmin()} (daily highs vary by ±{spread.min():.0f} °F), "
    f"versus {spread.idxmax()} at ±{spread.max():.0f} °F — climate is about variability, not just averages.",
    f"**Rain frequency:** {rain_days.idxmax()} saw measurable rain on {rain_days.max():.0f}% of days; "
    f"{rain_days.idxmin()} on just {rain_days.min():.0f}%.",
]
if len(slopes) >= 2:
    strong = max(slopes, key=slopes.get)
    weak = min(slopes, key=slopes.get)
    lines.append(f"**Sun ≠ heat everywhere:** an extra hour of sunshine tracks with "
                 f"{slopes[strong]:+.1f} °F in {strong} but {slopes[weak]:+.1f} °F in {weak}, "
                 "because season (day length) and humidity drive both.")
st.markdown("\n".join(f"- {l}" for l in lines))
st.caption("Built with Streamlit, Plotly, pandas and boto3 · Data stored in AWS S3 · "
           "Source code on GitHub (link in README).")

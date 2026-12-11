# Five Cities, Two Years 🌦️

**Live app:** https://YOUR-APP.onrender.com  ← replace after deploying

An interactive dashboard comparing daily weather in Seattle, Phoenix, Miami, Chicago and Denver across 2023–2024. It answers three questions: how does each city's year unfold, how predictable are its days, and are sunny days really hot days?

![screenshot](screenshot.png) <!-- add a screenshot of your deployed app -->

## What's inside

| Tab | Chart | Question it answers |
|---|---|---|
| Trend over time | Multi-line, rolling average | How does each city's year unfold? |
| Seasonal pattern | Month × city heatmap (single-hue scale) | When is each city hottest, wettest, sunniest? |
| Day-to-day spread | Box plot | Which city has the most predictable weather? |
| Sun vs. heat | Faceted scatter + least-squares fit | Does more sunshine mean a hotter day? |
| Data | Table + CSV download | — |

**Controls (sidebar):** city filter, weather measure (temperature, precipitation, sunshine, wind), date range, smoothing window. Every chart and the takeaways recalculate from the current filters.

## Architecture

```
Open-Meteo Historical API ──(fetch_and_upload.py, run once)──► AWS S3 (private bucket, ~300 KB CSV)
                                                                  │
                                              boto3 get_object at runtime
                                                                  ▼
                                   Streamlit app on Render  (@st.cache_data, 6-hour TTL)
```

- **The data lives in S3, not in the repo.** The app reads it with boto3 when it starts. `*.csv` is gitignored.
- **Caching:** `@st.cache_data(ttl=6h)` means S3 gets hit once per cache window, not on every widget click.
- **Credentials:** these come only from environment variables (Render dashboard / local `.env`). They never appear in code.
- **Size:** 5 cities × 731 days ≈ 3,700 rows (~300 KB). The fetch script makes 5 API calls and 1 S3 PUT.

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # fill in your AWS keys + bucket name
python fetch_and_upload.py --dry-run   # optional: check the data locally first
python fetch_and_upload.py             # upload once to S3
streamlit run app.py
```

## Deploy to Render

1. Push this repo to GitHub. **Before you push, run `git status` and confirm `.env` isn't listed.**
2. On Render, create a new **Web Service** from the repo. Render picks up `render.yaml`. To configure it by hand instead:
   - Build: `pip install -r requirements.txt`
   - Start: `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`
3. Under **Environment**, add `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`, `S3_BUCKET`, `S3_KEY`.
4. Open the URL in an **incognito window** to test. Free instances sleep when idle, so the first load can take about 30–60 seconds.

**Recommended:** create a dedicated IAM user for the app with read-only access to just this object:

```json
{ "Version": "2012-10-17",
  "Statement": [{ "Effect": "Allow", "Action": "s3:GetObject",
                  "Resource": "arn:aws:s3:::YOUR-BUCKET/project2/*" }] }
```

## Design choices

- **Color follows the city.** Each city keeps the same colorblind-checked hue on every chart, even after filtering.
- **One y-axis per chart.** There are no dual axes. Quantities with a true zero (rain, sunshine, wind) start their axis at zero.
- **Small multiples for the scatter.** Five overlapping colored clouds would be unreadable, so each city gets its own panel on shared axes.
- **Sequential single-hue heatmaps.** Darker always means more.

Data: [Open-Meteo](https://open-meteo.com/) Historical Weather API (ERA5 reanalysis), CC BY 4.0.

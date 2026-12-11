"""
One-time data pipeline: pull two years of daily weather for five US cities
from the Open-Meteo Historical API and upload ONE small CSV to S3.

Run locally (not on Render):
    python fetch_and_upload.py --dry-run     # fetch + save locally, no upload
    python fetch_and_upload.py               # fetch + upload to S3

Size: 5 cities x ~731 days = 3,655 rows, ~176 KB. Well inside the free tier.
Requests: 5 API calls, 1 S3 PUT.

How this file maps to the Project 2 steps:
  Step 1 (Choose Your Data) -> pulls data from an API the same way Session 8 did, keeps the
                               dataset small (<50 MB), caps API requests with a fixed date range
                               and 5 cities, and uploads to S3 only once after a --dry-run test.
  Step 3 (Connect securely) -> uses boto3 for the upload; AWS keys come from the .env file
                               (gitignored), never from this code.
"""
import argparse
import io
import os

import boto3
import pandas as pd
import requests
from dotenv import load_dotenv

# Step 3.2 — load AWS credentials and bucket name from .env (never hardcoded, never committed).
load_dotenv()  # reads .env locally; .env is in .gitignore

# Step 1 — Keep the request small: only 5 cities (latitude, longitude) ...

CITIES = {
    "Seattle": (47.61, -122.33),
    "Phoenix": (33.45, -112.07),
    "Miami":   (25.76, -80.19),
    "Chicago": (41.88, -87.63),
    "Denver":  (39.74, -104.99),
}
# ... and a fixed 2-year date range, instead of downloading an entire archive.
START, END = "2023-01-01", "2024-12-31"
# Only the daily variables the app actually uses (smaller file, faster app).
DAILY_VARS = [
    "temperature_2m_max",
    "temperature_2m_min",
    "temperature_2m_mean",
    "precipitation_sum",
    "wind_speed_10m_max",
    "sunshine_duration",
]
API_URL = "https://archive-api.open-meteo.com/v1/archive"


# Step 1 — One API call per city (5 calls total). Units are requested in °F, inches and mph
# so no conversion is needed later.
def fetch_city(name: str, lat: float, lon: float) -> pd.DataFrame:
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": START,
        "end_date": END,
        "daily": ",".join(DAILY_VARS),
        "temperature_unit": "fahrenheit",
        "precipitation_unit": "inch",
        "wind_speed_unit": "mph",
        "timezone": "auto",
    }
    r = requests.get(API_URL, params=params, timeout=30)
    r.raise_for_status()
    df = pd.DataFrame(r.json()["daily"])
    df["city"] = name
    return df


# Combine the five cities into one tidy table and give the columns short, readable names.
def build_dataset() -> pd.DataFrame:
    frames = [fetch_city(n, lat, lon) for n, (lat, lon) in CITIES.items()]
    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns={
        "time": "date",
        "temperature_2m_max": "temp_max_f",
        "temperature_2m_min": "temp_min_f",
        "temperature_2m_mean": "temp_mean_f",
        "precipitation_sum": "precip_in",
        "wind_speed_10m_max": "wind_max_mph",
        "sunshine_duration": "sunshine_s",
    })
    df["sunshine_hr"] = (df.pop("sunshine_s") / 3600).round(2)
    return df


# Step 1 — "Watch your request count": run with --dry-run first to check the data locally,
# then run once without it to upload a single file to S3 (1 PUT request).
def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true", help="save locally, skip S3 upload")
    args = p.parse_args()

    df = build_dataset()
    print(f"Fetched {len(df):,} rows, {df['city'].nunique()} cities")

    csv_bytes = df.to_csv(index=False).encode()
    print(f"CSV size: {len(csv_bytes) / 1024:.0f} KB")

    # Dry run: save a local sample (sample_local.csv is gitignored) and stop before uploading.
    if args.dry_run:
        df.to_csv("sample_local.csv", index=False)  # gitignored
        print("Dry run: wrote sample_local.csv, no upload.")
        return

    # Step 3.1 — Upload to S3 with boto3. Bucket/key come from environment variables.
    bucket = os.environ["S3_BUCKET"]
    key = os.environ.get("S3_KEY", "project2/city_weather_daily.csv")
    boto3.client("s3").put_object(Bucket=bucket, Key=key, Body=csv_bytes,
                                  ContentType="text/csv")
    print(f"Uploaded to s3://{bucket}/{key}")


if __name__ == "__main__":
    main()

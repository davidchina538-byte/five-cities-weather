"""
One-time data pipeline: pull two years of daily weather for five US cities
from the Open-Meteo Historical API and upload ONE small CSV to S3.

Run locally (not on Render):
    python fetch_and_upload.py --dry-run     # fetch + save locally, no upload
    python fetch_and_upload.py               # fetch + upload to S3

Size: 5 cities x ~731 days = ~3,700 rows, ~300 KB. Well inside the free tier.
Requests: 5 API calls, 1 S3 PUT.
"""
import argparse
import io
import os

import boto3
import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()  # reads .env locally; .env is in .gitignore

CITIES = {
    "Seattle": (47.61, -122.33),
    "Phoenix": (33.45, -112.07),
    "Miami":   (25.76, -80.19),
    "Chicago": (41.88, -87.63),
    "Denver":  (39.74, -104.99),
}
START, END = "2023-01-01", "2024-12-31"
DAILY_VARS = [
    "temperature_2m_max",
    "temperature_2m_min",
    "temperature_2m_mean",
    "precipitation_sum",
    "wind_speed_10m_max",
    "sunshine_duration",
]
API_URL = "https://archive-api.open-meteo.com/v1/archive"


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


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true", help="save locally, skip S3 upload")
    args = p.parse_args()

    df = build_dataset()
    print(f"Fetched {len(df):,} rows, {df['city'].nunique()} cities")

    csv_bytes = df.to_csv(index=False).encode()
    print(f"CSV size: {len(csv_bytes) / 1024:.0f} KB")

    if args.dry_run:
        df.to_csv("sample_local.csv", index=False)  # gitignored
        print("Dry run: wrote sample_local.csv, no upload.")
        return

    bucket = os.environ["S3_BUCKET"]
    key = os.environ.get("S3_KEY", "project2/city_weather_daily.csv")
    boto3.client("s3").put_object(Bucket=bucket, Key=key, Body=csv_bytes,
                                  ContentType="text/csv")
    print(f"Uploaded to s3://{bucket}/{key}")


if __name__ == "__main__":
    main()

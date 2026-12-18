"""Check that every model input can be fetched live, as it would be at 6 PM IST tonight.

Writes data/reports/live_feature_check.csv. Responses are not cached: the point is to see
what the APIs return now. Run it before 18:00 IST so the issue time has not yet passed.
"""

from datetime import datetime, timedelta, timezone

import pandas as pd
import requests
from tqdm import tqdm

from aagahi.config import (FEATURE_HOURS, IST_OFFSET, LEADS, OBS_LAG_DAYS, OBS_WINDOW_DAYS,
                           PRIMARY_MODEL, RAW_DIR, REPORTS_DIR, STATIONS, VARIABLES)
from aagahi.data.download import ERA5_URL, PREVIOUS_RUNS_URL, forecast_columns
from aagahi.data.openmeteo import read_cache

now_ist = datetime.now(timezone.utc) + IST_OFFSET
issue_day = now_ist.date()  # forecast issued this evening
target = issue_day + timedelta(days=1)
valid = [pd.Timestamp(issue_day) + pd.Timedelta(hours=h) for h in FEATURE_HOURS.values()]
obs_last = target - timedelta(days=OBS_LAG_DAYS)
obs_first = obs_last - timedelta(days=OBS_WINDOW_DAYS - 1)


def training_grid(key):
    path = sorted((RAW_DIR / "station_runs" / PRIMARY_MODEL / key).glob("*.json.gz"))[-1]
    payload = read_cache(path)
    return payload["latitude"], payload["longitude"]


rows = []
for key, station in tqdm(STATIONS.items(), desc="live check"):
    point = {"latitude": station.latitude, "longitude": station.longitude}
    response = requests.get(PREVIOUS_RUNS_URL, timeout=120, params={
        **point, "models": PRIMARY_MODEL, "timezone": "GMT", "hourly": ",".join(forecast_columns()),
        "start_date": str(issue_day), "end_date": str(target)})
    response.raise_for_status()
    payload = response.json()
    hourly = pd.DataFrame(payload["hourly"]).assign(time=lambda f: pd.to_datetime(f.time)).set_index("time")
    same_grid = (payload["latitude"], payload["longitude"]) == training_grid(key)
    for label, when in zip(FEATURE_HOURS, valid):
        for lead in LEADS:
            for variable, short in VARIABLES.items():
                value = hourly.loc[when, f"{variable}_previous_day{lead}"]
                rows.append({"station": key, "feature": f"d{lead}_{short}_{label}",
                             "source": "previous_runs", "valid_utc": when, "value": value,
                             "available": pd.notna(value), "same_grid_as_training": same_grid})

    response = requests.get(ERA5_URL, timeout=120, params={
        **point, "models": "era5", "timezone": "Asia/Kolkata", "daily": "temperature_2m_min",
        "start_date": str(obs_first), "end_date": str(obs_last)})
    response.raise_for_status()
    daily = response.json()["daily"]["temperature_2m_min"]
    present = sum(v is not None for v in daily)
    rows.append({"station": key, "feature": "obs_tmin_recent", "source": "era5",
                 "valid_utc": f"{obs_first} to {obs_last}", "value": present,
                 "available": present >= OBS_WINDOW_DAYS - 2, "same_grid_as_training": None})

table = pd.DataFrame(rows)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)
table.to_csv(REPORTS_DIR / "live_feature_check.csv", index=False)

print(f"checked at {now_ist:%Y-%m-%d %H:%M} IST for the forecast issued {issue_day} 18:00 IST, "
      f"target morning {target}")
summary = table.groupby("feature").available.all()
print(f"{summary.sum()} of {len(summary)} features available at every station")
print("missing:", sorted(summary.index[~summary]) or "none")
print("forecast grid same as training at every station:",
      bool(table.same_grid_as_training.dropna().all()))

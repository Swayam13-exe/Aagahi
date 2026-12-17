"""Check which model run each `previous_day` value really came from.

Compares Previous Runs API values with individual runs from the Single Runs API
(archived from April 2026), and fails if any value is from a run that would not
have been published by 6 PM IST the evening before.
"""

import sys

import pandas as pd
from tqdm import tqdm

from aagahi.config import (DISTRICTS, FEATURE_HOURS, LEADS, PRIMARY_MODEL, PUBLISH_DELAY,
                           RAW_DIR, REPORTS_DIR, VARIABLES)
from aagahi.data.download import PREVIOUS_RUNS_URL, forecast_columns
from aagahi.data.openmeteo import fetch
from aagahi.features.build import issue_time_utc

SINGLE_RUNS_URL = "https://single-runs-api.open-meteo.com/v1/forecast"
DISTRICT = "rajkot"
TARGETS = pd.DatetimeIndex(["2026-05-10", "2026-06-15", "2026-07-20", "2026-08-25",
                            "2026-09-30", "2026-10-25", "2026-11-15", "2026-12-05"])


def hourly(url, params, path):
    data = dict(fetch(url, params, path)["hourly"])
    return pd.DataFrame(data, index=pd.to_datetime(data.pop("time")))


def check(target: pd.Timestamp) -> list:
    latitude, longitude = DISTRICTS[DISTRICT]
    base = {"latitude": latitude, "longitude": longitude, "models": PRIMARY_MODEL, "timezone": "GMT"}
    folder = RAW_DIR / "lead_check" / PRIMARY_MODEL
    issue_day = target - pd.Timedelta(days=1)
    previous = hourly(
        PREVIOUS_RUNS_URL,
        {**base, "hourly": ",".join(forecast_columns()),
         "start_date": str(issue_day.date()), "end_date": str(target.date())},
        folder / f"previous_{target.date()}.json.gz",
    )
    runs = {}
    for start in pd.date_range(issue_day - pd.Timedelta(days=3), target, freq="6h"):
        try:
            runs[start] = hourly(
                SINGLE_RUNS_URL,
                {**base, "hourly": ",".join(VARIABLES), "run": start.strftime("%Y-%m-%dT%H:%M"),
                 "forecast_days": 6},
                folder / f"run_{start:%Y%m%dT%H}.json.gz",
            )
        except RuntimeError as error:
            print(f"run {start} unavailable: {error}")

    issue = issue_time_utc(pd.DatetimeIndex([target]))[0]
    rows = []
    for label, hour in FEATURE_HOURS.items():
        valid = issue_day + pd.Timedelta(hours=hour)
        for lead in LEADS:
            wanted = previous.loc[valid, [f"{v}_previous_day{lead}" for v in VARIABLES]].to_numpy(float)
            matches = [start for start, run in runs.items()
                       if valid in run.index
                       and (run.loc[valid, list(VARIABLES)].to_numpy(float) == wanted).all()]
            newest = max(matches) if matches else None
            rows.append({
                "target_date": target.date(), "hour": label, "lead": lead,
                "run_start": newest,
                "lead_hours": (valid - newest) / pd.Timedelta(hours=1) if matches else None,
                "published_by_issue_time": bool(newest + PUBLISH_DELAY <= issue) if matches else None,
            })
    return rows


result = pd.DataFrame([row for target in tqdm(TARGETS, desc="lead check") for row in check(target)])
REPORTS_DIR.mkdir(parents=True, exist_ok=True)
result.to_csv(REPORTS_DIR / "lead_time_check.csv", index=False)

matched = result.dropna(subset=["run_start"])
late = matched[matched.published_by_issue_time == False]  # noqa: E712
print(f"{len(result)} values checked: {len(matched)} matched a single run, "
      f"{len(result) - len(matched)} unmatched, {len(late)} from a run published too late")
print(matched.groupby(["lead", "lead_hours"]).size().rename("values"))
sys.exit(1 if len(late) else 0)

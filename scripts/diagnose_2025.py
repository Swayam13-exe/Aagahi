"""Diagnostic only: did JMA's bias behave differently in winter 2025-26?

There is no station target for 2025-26 (NOAA files stop in August 2025), so this compares JMA's
raw forecast minimum with ERA5 at each station point, winter by winter. ERA5 itself reads warm
at these stations, so this shows JMA's drift relative to ERA5, not its error at the thermometer.
Nothing here is used for training. Writes data/reports/jma_drift_2025.csv.
"""

from datetime import date

import pandas as pd
from tqdm import tqdm

from aagahi.config import FEATURE_HOURS, PRIMARY_MODEL, RAW_DIR, REPORTS_DIR, STATIONS, WINTER_MONTHS
from aagahi.data.download import ERA5_URL, PREVIOUS_RUNS_URL
from aagahi.data.load import _concat
from aagahi.data.openmeteo import call_weight, fetch

DIAGNOSTIC_WINTER = 2025  # 2025-26
FOLDER = RAW_DIR / "diagnostic"
COLUMNS = ["temperature_2m_previous_day1"]


def download(key, station):
    first, last = date(DIAGNOSTIC_WINTER, 10, 31), date(DIAGNOSTIC_WINTER + 1, 2, 28)
    point = {"latitude": station.latitude, "longitude": station.longitude,
             "start_date": str(first), "end_date": str(last)}
    days = (last - first).days + 1
    fetch(PREVIOUS_RUNS_URL, {**point, "hourly": ",".join(COLUMNS), "timezone": "GMT",
                              "models": PRIMARY_MODEL},
          FOLDER / "runs" / key / f"{first}_{last}.json.gz", call_weight(1, days))
    fetch(ERA5_URL, {**point, "daily": "temperature_2m_min", "timezone": "Asia/Kolkata",
                     "models": "era5"},
          FOLDER / "era5" / key / f"{first}_{last}.json.gz", call_weight(1, days))


def raw_min_by_date(hourly: pd.DataFrame) -> pd.Series:
    """JMA raw minimum per target date: the colder of 23:30 and 05:30 IST (lead 1)."""
    temp = hourly["temperature_2m_previous_day1"]
    night = temp[temp.index.hour == FEATURE_HOURS["night"]]
    dawn = temp[temp.index.hour == FEATURE_HOURS["dawn"] - 24]
    night.index = night.index.normalize() + pd.Timedelta(days=1)
    dawn.index = dawn.index.normalize()
    return pd.concat([night, dawn], axis=1).min(axis=1)


def main():
    rows = []
    for key, station in tqdm(STATIONS.items(), desc="drift"):
        download(key, station)
        hourly = pd.concat([_concat(RAW_DIR / "station_runs" / PRIMARY_MODEL / key, "hourly"),
                            _concat(FOLDER / "runs" / key, "hourly")])
        era5 = pd.concat([_concat(RAW_DIR / "station_era5" / key, "daily")["temperature_2m_min"],
                          _concat(FOLDER / "era5" / key, "daily")["temperature_2m_min"]])
        diff = (raw_min_by_date(hourly) - era5).dropna()
        diff = diff[diff.index.month.isin(WINTER_MONTHS)]
        start_year = diff.index.year - (diff.index.month < 7)
        for year, values in diff.groupby(start_year):
            rows.append({"station": key, "winter": f"{year}-{(year + 1) % 100:02d}",
                         "mornings": len(values), "jma_minus_era5_c": round(values.mean(), 2)})
    table = pd.DataFrame(rows)
    past = table[table.winter != "2025-26"].groupby("station").jma_minus_era5_c
    latest = table[table.winter == "2025-26"].set_index("station")
    summary = pd.DataFrame({"earlier_min_c": past.min(), "earlier_max_c": past.max(),
                            "earlier_mean_c": past.mean().round(2),
                            "winter_2025_26_c": latest.jma_minus_era5_c,
                            "mornings_2025_26": latest.mornings})
    summary["outside_earlier_range"] = ~summary.winter_2025_26_c.between(
        summary.earlier_min_c, summary.earlier_max_c)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(REPORTS_DIR / "jma_drift_by_winter.csv", index=False)
    summary.reset_index(names="station").to_csv(REPORTS_DIR / "jma_drift_2025.csv", index=False)
    print(table.pivot(index="winter", columns="station", values="jma_minus_era5_c").to_string())
    print(summary.to_string())


if __name__ == "__main__":
    main()

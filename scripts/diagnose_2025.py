"""Diagnostic only: did JMA's bias behave differently in winter 2025-26?

There is no station target for 2025-26 (NOAA files stop in August 2025), so this compares JMA's
raw forecast minimum with ERA5 at each station point, winter by winter. ERA5 itself reads warm
at these stations, so this shows JMA's drift relative to ERA5, not its error at the thermometer.
Nothing here is used for training. Writes data/reports/jma_drift_2025.csv.

It also checks the winter in progress (2026-27, 1 November to the latest ERA5 date) against the
nine earlier winters over the same calendar window, since a partial winter is not comparable
with full-season means. Writes data/reports/jma_drift_2026.csv.
"""

from datetime import date

import pandas as pd
from tqdm import tqdm

from aagahi.config import FEATURE_HOURS, PRIMARY_MODEL, RAW_DIR, REPORTS_DIR, STATIONS, WINTER_MONTHS
from aagahi.data.download import ERA5_URL, PREVIOUS_RUNS_URL
from aagahi.data.load import _concat
from aagahi.data.openmeteo import call_weight, fetch

DIAGNOSTIC_WINTER = 2025  # 2025-26
CURRENT_WINTER = 2026  # 2026-27, still in progress
FOLDER = RAW_DIR / "diagnostic"
COLUMNS = ["temperature_2m_previous_day1"]


def download(key, station, year=DIAGNOSTIC_WINTER):
    folder = FOLDER if year == DIAGNOSTIC_WINTER else FOLDER / "current"
    first, last = date(year, 10, 31), date(year + 1, 2, 28)
    if year == CURRENT_WINTER:
        last = date.today()  # file name carries the end date, so each day fetches fresh data
    point = {"latitude": station.latitude, "longitude": station.longitude,
             "start_date": str(first), "end_date": str(last)}
    days = (last - first).days + 1
    fetch(PREVIOUS_RUNS_URL, {**point, "hourly": ",".join(COLUMNS), "timezone": "GMT",
                              "models": PRIMARY_MODEL},
          folder / "runs" / key / f"{first}_{last}.json.gz", call_weight(1, days))
    fetch(ERA5_URL, {**point, "daily": "temperature_2m_min", "timezone": "Asia/Kolkata",
                     "models": "era5"},
          folder / "era5" / key / f"{first}_{last}.json.gz", call_weight(1, days))


def raw_min_by_date(hourly: pd.DataFrame) -> pd.Series:
    """JMA raw minimum per target date: the colder of 23:30 and 05:30 IST (lead 1)."""
    temp = hourly["temperature_2m_previous_day1"]
    night = temp[temp.index.hour == FEATURE_HOURS["night"]]
    dawn = temp[temp.index.hour == FEATURE_HOURS["dawn"] - 24]
    night.index = night.index.normalize() + pd.Timedelta(days=1)
    dawn.index = dawn.index.normalize()
    return pd.concat([night, dawn], axis=1).min(axis=1)


def current_winter():
    """JMA minus ERA5 for 2026-27 so far, against earlier winters over the same window."""
    rows, latest = [], {}
    for key, station in tqdm(STATIONS.items(), desc="drift 2026-27"):
        download(key, station, CURRENT_WINTER)
        hourly = pd.concat([_concat(RAW_DIR / "station_runs" / PRIMARY_MODEL / key, "hourly"),
                            _concat(FOLDER / "runs" / key, "hourly"),
                            _concat(FOLDER / "current" / "runs" / key, "hourly")])
        era5 = pd.concat([_concat(RAW_DIR / "station_era5" / key, "daily")["temperature_2m_min"],
                          _concat(FOLDER / "era5" / key, "daily")["temperature_2m_min"],
                          _concat(FOLDER / "current" / "era5" / key, "daily")["temperature_2m_min"]])
        hourly = hourly[~hourly.index.duplicated(keep="last")]
        era5 = era5[~era5.index.duplicated(keep="last")]
        diff = (raw_min_by_date(hourly) - era5).dropna()
        diff = diff[~diff.index.duplicated()]
        current = diff[(diff.index >= pd.Timestamp(CURRENT_WINTER, 11, 1))]
        if current.empty:
            continue
        end = current.index.max()
        latest[key] = end
        for year in range(2016, CURRENT_WINTER):
            window = diff[(diff.index >= pd.Timestamp(year, 11, 1))
                          & (diff.index <= pd.Timestamp(year, end.month, end.day))]
            rows.append({"station": key, "winter": f"{year}-{(year + 1) % 100:02d}",
                         "mornings": len(window), "jma_minus_era5_c": round(window.mean(), 2)})
        rows.append({"station": key, "winter": "2026-27", "mornings": len(current),
                     "jma_minus_era5_c": round(current.mean(), 2)})
    table = pd.DataFrame(rows)
    past = table[table.winter != "2026-27"].groupby("station").jma_minus_era5_c
    now = table[table.winter == "2026-27"].set_index("station")
    summary = pd.DataFrame({"earlier_min_c": past.min(), "earlier_max_c": past.max(),
                            "earlier_mean_c": past.mean().round(2),
                            "winter_2026_27_c": now.jma_minus_era5_c, "mornings_2026_27": now.mornings,
                            "latest_date": pd.Series(latest).dt.date})
    summary["outside_earlier_range"] = ~summary.winter_2026_27_c.between(
        summary.earlier_min_c, summary.earlier_max_c)
    summary.reset_index(names="station").to_csv(REPORTS_DIR / "jma_drift_2026.csv", index=False)
    table.to_csv(REPORTS_DIR / "jma_drift_by_winter_2026_window.csv", index=False)
    print(summary.to_string())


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
    current_winter()


if __name__ == "__main__":
    main()

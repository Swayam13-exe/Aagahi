"""NOAA station observations: the dawn minimum for each date, quality-checked.

The daily summary (GSOD) `MIN` is not always for the morning of its date: where no minimum was
reported it is rebuilt from readings over the UTC day, which can pick up the *following* night.
So the target comes from the hourly files GSOD is built from: the minimum-temperature group in
the 03:00 UTC (08:30 IST) weather report, covering the 12 or 24 hours before it.
"""

import numpy as np
import pandas as pd
import requests
from tqdm import tqdm

from aagahi.config import RAW_DIR, STATION_YEARS, STATIONS

SOURCES = {
    "noaa_gsod": "https://noaa-gsod-pds.s3.amazonaws.com/{year}/{station}.csv",  # daily
    "noaa_isd": "https://noaa-global-hourly-pds.s3.amazonaws.com/{year}/{station}.csv",  # reports
}
REPORT_HOUR_UTC = 3  # 08:30 IST
PERIODS = ("240", "120")  # 24.0 h or 12.0 h, preferred first
BAD_QUALITY = {"2", "3", "6", "7"}  # NOAA: suspect or erroneous
POSSIBLE_RANGE_C = (-10.0, 35.0)  # for a winter-season minimum in these plains
SPIKE_C = 8.0


def download_station_files() -> None:
    jobs = [(kind, station.noaa_id, year) for kind in SOURCES
            for station in STATIONS.values() for year in STATION_YEARS]
    for kind, station, year in tqdm(jobs, desc="noaa"):
        path = RAW_DIR / kind / f"{station}_{year}.csv"
        if path.exists():
            continue
        response = requests.get(SOURCES[kind].format(year=year, station=station), timeout=300)
        if response.status_code == 404:
            continue
        response.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        partial.write_bytes(response.content)
        partial.replace(path)


def _read(kind: str, station: str) -> pd.DataFrame:
    paths = sorted((RAW_DIR / kind).glob(f"{STATIONS[station].noaa_id}_*.csv"))
    if not paths:
        raise FileNotFoundError(f"No {kind} files for {station}. Run scripts/download_data.py first.")
    return pd.concat([pd.read_csv(path, dtype=str, low_memory=False) for path in paths])


def dawn_minima(reports: pd.DataFrame) -> pd.DataFrame:
    """One row per date with a minimum in the 03:00 UTC report.

    `reports` has ISD columns DATE, TMP and KA1..KA4. `tmin_c` is NaN where the value failed a
    check, and `flag` says why. "spike" marks an unusual value that is kept.
    """
    at_dawn = reports[pd.to_datetime(reports.DATE).dt.hour == REPORT_HOUR_UTC]
    dates = pd.to_datetime(at_dawn.DATE).dt.normalize()
    now = at_dawn.TMP.str.split(",", expand=True)[0].astype(float) / 10
    now = now.where(now < 90)  # 999.9 means missing

    found = []
    for column in (c for c in at_dawn.columns if c.startswith("KA")):
        parts = at_dawn[column].str.split(",", expand=True)
        if parts.shape[1] < 4:
            continue
        keep = parts[1].eq("N") & parts[0].isin(PERIODS)
        found.append(pd.DataFrame({
            "date": dates[keep], "period": parts[0][keep], "tmin_c": parts[2][keep].astype(float) / 10,
            "quality": parts[3][keep], "air_c": now[keep]}))
    if not found:
        return pd.DataFrame(columns=["tmin_c", "flag"])
    table = pd.concat(found)
    table = table[table.tmin_c < 90]
    if table.empty:
        return pd.DataFrame(columns=["tmin_c", "flag"])
    table["rank"] = table.period.map({p: i for i, p in enumerate(PERIODS)})
    table = table.sort_values(["date", "rank"]).drop_duplicates("date").set_index("date")

    low, high = POSSIBLE_RANGE_C
    flag = pd.Series("", index=table.index)
    # A minimum over the past hours cannot be warmer than the air at the moment of the report.
    flag[table.tmin_c > table.air_c + 0.5] = "above_current_temperature"
    flag[~table.tmin_c.between(low, high)] = "impossible_value"
    flag[table.quality.isin(BAD_QUALITY)] = "noaa_quality"
    value = table.tmin_c.where(flag == "")

    daily = value.reindex(pd.date_range(value.index.min(), value.index.max()))
    median = daily.rolling(7, center=True, min_periods=4).median().reindex(value.index)
    flag[(flag == "") & ((value - median).abs() > SPIKE_C)] = "spike"
    return pd.DataFrame({"tmin_c": value, "flag": flag})


def load_dawn_minima(station: str) -> pd.DataFrame:
    return dawn_minima(_read("noaa_isd", station))


def load_gsod_minima(station: str) -> pd.DataFrame:
    """The daily summary's own MIN (C), and whether NOAA rebuilt it from hourly readings."""
    data = _read("noaa_gsod", station)
    fahrenheit = data.MIN.astype(float)
    return pd.DataFrame({
        "gsod_c": ((fahrenheit.where(fahrenheit < 900) - 32) * 5 / 9).round(1).to_numpy(),
        "derived": data.MIN_ATTRIBUTES.fillna("").str.contains("*", regex=False).to_numpy(),
    }, index=pd.to_datetime(data.DATE))


def gaps(values: pd.Series, dates: pd.DatetimeIndex, at_least: int = 7) -> list:
    """Runs of at least `at_least` consecutive dates with no value: (first, last, days)."""
    missing = values.reindex(dates).isna().to_numpy()
    breaks = np.diff(dates.to_numpy()) != np.timedelta64(1, "D")
    runs, start = [], None
    for i, gap in enumerate(missing):
        if gap and start is None:
            start = i
        ends = start is not None and (not gap or i == len(dates) - 1 or breaks[i])
        if ends:
            stop = i if gap else i - 1
            if stop - start + 1 >= at_least:
                runs.append((dates[start].date(), dates[stop].date(), stop - start + 1))
            start = None
    return runs

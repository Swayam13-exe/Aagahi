"""Read cached responses back into pandas."""

import pandas as pd

from aagahi.config import PRIMARY_MODEL, RAW_DIR
from aagahi.data.openmeteo import read_cache


def _files(folder):
    # Sorted by name, so for a repeated year the file with the later end date comes last.
    paths = sorted(folder.glob("*.json.gz"))
    if not paths:
        raise FileNotFoundError(f"No data in {folder}. Run scripts/download_data.py first.")
    return paths


def _concat(folder, block: str) -> pd.DataFrame:
    frames = []
    for path in _files(folder):
        data = dict(read_cache(path)[block])
        index = pd.to_datetime(data.pop("time"))
        frames.append(pd.DataFrame(data, index=index).astype(float))
    table = pd.concat(frames)
    return table[~table.index.duplicated(keep="last")].sort_index()


def load_era5(district: str) -> pd.Series:
    """ERA5 daily minimum temperature (C), indexed by IST date."""
    return _concat(RAW_DIR / "era5" / district, "daily")["temperature_2m_min"].rename("tmin_c")


def load_forecast(model: str, district: str) -> pd.DataFrame:
    """Hourly lead-1 and lead-2 forecasts, indexed by UTC valid time."""
    return _concat(RAW_DIR / "previous_runs" / model / district, "hourly")


def grid_point(model: str, district: str) -> tuple:
    """Coordinates of the grid cell the API answered with."""
    payload = read_cache(_files(RAW_DIR / "previous_runs" / model / district)[-1])
    return payload["latitude"], payload["longitude"]


def load_station_forecast(station: str) -> pd.DataFrame:
    return _concat(RAW_DIR / "station_runs" / PRIMARY_MODEL / station, "hourly")


def load_station_era5(station: str) -> pd.Series:
    return _concat(RAW_DIR / "station_era5" / station, "daily")["temperature_2m_min"].rename("era5_tmin_c")

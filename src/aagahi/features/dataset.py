"""Assemble the processed table for one forecast model across all districts."""

import pandas as pd
from tqdm import tqdm

from aagahi.config import DISTRICTS, STATION_WINTERS, STATIONS, WINTER_MONTHS
from aagahi.data.load import load_era5, load_forecast, load_station_era5, load_station_forecast
from aagahi.data.stations import load_dawn_minima
from aagahi.features.build import build_features


def district_table(model: str, district: str) -> pd.DataFrame:
    """Every date from the first forecast to the last ERA5 value, gaps included."""
    forecast = load_forecast(model, district)
    tmin = load_era5(district)
    first = forecast.dropna(how="all").index.min().normalize() + pd.Timedelta(days=1)
    last = tmin.last_valid_index()
    table = build_features(forecast, tmin, pd.date_range(first, last))
    table.insert(0, "district", district)
    return table


def model_table(model: str) -> pd.DataFrame:
    tables = [district_table(model, district) for district in tqdm(DISTRICTS, desc=model)]
    return pd.concat(tables, ignore_index=True)


def winter_dates() -> pd.DatetimeIndex:
    dates = pd.date_range(f"{STATION_WINTERS[0]}-11-01", f"{STATION_WINTERS[-1] + 1}-02-28")
    return dates[dates.month.isin(WINTER_MONTHS)]


def station_table(key: str) -> pd.DataFrame:
    """One row per winter morning at a station: forecast features and the observed dawn minimum."""
    station = STATIONS[key]
    table = build_features(load_station_forecast(key), load_dawn_minima(key).tmin_c,
                           winter_dates(), observed=load_station_era5(key))
    table.insert(0, "station", key)
    return table.assign(deployed=station.deployed, latitude=station.latitude,
                        longitude=station.longitude, elevation_m=station.elevation_m)


def station_dataset() -> pd.DataFrame:
    tables = [station_table(key) for key in tqdm(STATIONS, desc="stations")]
    return pd.concat(tables, ignore_index=True)

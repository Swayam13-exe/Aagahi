"""Assemble the processed table for one forecast model across all districts."""

import pandas as pd
from tqdm import tqdm

from aagahi.config import DISTRICTS
from aagahi.data.load import load_era5, load_forecast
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

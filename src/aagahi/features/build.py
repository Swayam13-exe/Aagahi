"""Turn forecasts and past observations into one row per district and target morning.

The rule: a row for target date T uses only what exists at 6 PM IST on T - 1.
"""

import numpy as np
import pandas as pd

from aagahi.config import (
    FEATURE_HOURS,
    IST_OFFSET,
    ISSUE_HOUR_IST,
    LEADS,
    OBS_LAG_DAYS,
    OBS_WINDOW_DAYS,
    PUBLISH_DELAY,
    VARIABLES,
    WINTER_MONTHS,
)


def issue_time_utc(target_dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return target_dates - pd.Timedelta(days=1) + pd.Timedelta(hours=ISSUE_HOUR_IST) - IST_OFFSET


def latest_run_start(valid: pd.DatetimeIndex, lead: int) -> pd.DatetimeIndex:
    """Newest model run that can contribute to a `previous_day{lead}` value.

    Exact at 00/06/12/18 UTC. In between, values blend up to the next 6-hourly point.
    """
    return valid.ceil("6h") - pd.Timedelta(days=lead)


def check_no_lookahead(target_dates: pd.DatetimeIndex) -> None:
    """Raise if any forecast feature could come from a run unpublished at issue time."""
    issue = issue_time_utc(target_dates)
    for label, hour in FEATURE_HOURS.items():
        valid = target_dates - pd.Timedelta(days=1) + pd.Timedelta(hours=hour)
        for lead in LEADS:
            if (latest_run_start(valid, lead) + PUBLISH_DELAY > issue).any():
                raise ValueError(f"look-ahead: hour '{label}' at lead {lead}")


def forecast_feature_names() -> list:
    return [
        f"d{lead}_{short}_{label}"
        for lead in LEADS
        for short in VARIABLES.values()
        for label in FEATURE_HOURS
    ]


def build_features(forecast: pd.DataFrame, tmin: pd.Series, target_dates: pd.DatetimeIndex,
                   observed: pd.Series = None) -> pd.DataFrame:
    """Build rows for `target_dates`. Missing inputs stay NaN so they can be counted.

    `tmin` is the target. `observed` is the past-temperature series that will also be available
    when forecasting for real; it defaults to `tmin`.
    """
    observed = tmin if observed is None else observed
    check_no_lookahead(target_dates)
    columns = {"tmin_c": tmin.reindex(target_dates).to_numpy()}
    for label, hour in FEATURE_HOURS.items():
        valid = target_dates - pd.Timedelta(days=1) + pd.Timedelta(hours=hour)
        at_hour = forecast.reindex(valid)
        for lead in LEADS:
            for variable, short in VARIABLES.items():
                columns[f"d{lead}_{short}_{label}"] = at_hour[f"{variable}_previous_day{lead}"].to_numpy()

    calendar = pd.date_range(target_dates.min() - pd.Timedelta(days=30), target_dates.max())
    recent = (
        observed.reindex(calendar)
        .rolling(OBS_WINDOW_DAYS, min_periods=OBS_WINDOW_DAYS - 2)
        .mean()
        .shift(OBS_LAG_DAYS)
    )
    columns["obs_tmin_recent"] = recent.reindex(target_dates).to_numpy()

    angle = 2 * np.pi * target_dates.dayofyear.to_numpy() / 365.25
    columns["doy_sin"], columns["doy_cos"] = np.sin(angle), np.cos(angle)

    table = pd.DataFrame(columns)
    table.insert(0, "target_date", target_dates)
    table.insert(1, "issue_time_utc", issue_time_utc(target_dates))
    table["is_winter"] = target_dates.month.isin(WINTER_MONTHS)
    # Winter 2024-25 runs from November 2024 to February 2025.
    start_year = target_dates.year - (target_dates.month < 7)
    table["winter"] = [f"{y}-{(y + 1) % 100:02d}" for y in start_year]
    return table


def complete_rows(table: pd.DataFrame) -> pd.Series:
    """True where the target and every forecast feature are present."""
    return table[["tmin_c", *forecast_feature_names()]].notna().all(axis=1)

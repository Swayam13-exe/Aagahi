"""Build the 37 model inputs at serve time, with the same rule as training.

Standard library only (plus the config constants). The training version is
aagahi.features.build; tests/test_serve_parity.py checks that both give the same numbers.

Rule: a row for target date T uses only what exists at 6 PM IST on T - 1.
"""

import math
from datetime import date, datetime, timedelta

from aagahi.config import FEATURE_HOURS, LEADS, OBS_LAG_DAYS, OBS_WINDOW_DAYS, VARIABLES

MIN_OBS_DAYS = OBS_WINDOW_DAYS - 2  # training: rolling mean with min_periods = window - 2


class MissingInputs(ValueError):
    """An input the model needs is absent. We never fill it in."""


def _hourly_lookup(payload: dict) -> dict:
    hourly = payload["hourly"]
    return {name: dict(zip(hourly["time"], values)) for name, values in hourly.items() if name != "time"}


def forecast_inputs(runs: dict, target: date) -> dict:
    """The 36 forecast inputs: d{lead}_{variable}_{eve|night|dawn}. Raises if any is missing."""
    lookup = _hourly_lookup(runs)
    issue_midnight = datetime(target.year, target.month, target.day) - timedelta(days=1)
    out, missing = {}, []
    for label, hour in FEATURE_HOURS.items():
        stamp = (issue_midnight + timedelta(hours=hour)).strftime("%Y-%m-%dT%H:%M")
        for lead in LEADS:
            for variable, short in VARIABLES.items():
                column, name = f"{variable}_previous_day{lead}", f"d{lead}_{short}_{label}"
                value = lookup.get(column, {}).get(stamp)
                if value is None or (isinstance(value, float) and math.isnan(value)):
                    missing.append(f"{name}@{stamp}")
                else:
                    out[name] = float(value)
    if missing:
        raise MissingInputs(f"{len(missing)} forecast inputs missing, e.g. {missing[:3]}")
    return out


def recent_observed_minimum(era5: dict, target: date) -> float:
    """Mean ERA5 daily minimum over target-13 .. target-7 (IST days)."""
    last = target - timedelta(days=OBS_LAG_DAYS)
    wanted = {(last - timedelta(days=k)).isoformat() for k in range(OBS_WINDOW_DAYS)}
    daily = era5["daily"]
    values = [v for t, v in zip(daily["time"], daily["temperature_2m_min"])
              if t in wanted and v is not None and not (isinstance(v, float) and math.isnan(v))]
    if len(values) < MIN_OBS_DAYS:
        raise MissingInputs(f"only {len(values)} of {OBS_WINDOW_DAYS} ERA5 days available")
    return float(sum(values) / len(values))


def build_row(station: str, target: date, runs: dict, era5: dict) -> dict:
    """All inputs for one station and target morning, as a dict ready for SavedModel."""
    row = {"station": station, **forecast_inputs(runs, target)}
    row["obs_tmin_recent"] = recent_observed_minimum(era5, target)
    angle = 2 * math.pi * target.timetuple().tm_yday / 365.25
    row["doy_sin"], row["doy_cos"] = math.sin(angle), math.cos(angle)
    row["raw_min"] = min(row["d1_temp_night"], row["d1_temp_dawn"])
    return row

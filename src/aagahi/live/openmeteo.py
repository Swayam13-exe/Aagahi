"""Fetch live inputs from Open-Meteo: two calls cover every station.

Open-Meteo is free for non-commercial use (CC BY 4.0 data). Standard library only.
"""

import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

from aagahi.config import LEADS, OBS_LAG_DAYS, OBS_WINDOW_DAYS, PRIMARY_MODEL, VARIABLES

ERA5_URL = "https://archive-api.open-meteo.com/v1/archive"
PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
FORECAST_COLUMNS = [f"{v}_previous_day{lead}" for v in VARIABLES for lead in LEADS]


class FetchError(RuntimeError):
    pass


def get_json(url: str, params: dict, attempts: int = 4, sleep=time.sleep) -> object:
    """GET with exponential backoff and jitter on rate limits, server errors and network errors."""
    full = f"{url}?{urllib.parse.urlencode(params, safe=',')}"
    last = None
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(full, headers={"User-Agent": "aagahi-forecast/1.0"})
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            last = f"HTTP {error.code}"
            if error.code not in (429, 500, 502, 503, 504):
                raise FetchError(f"{url}: {last}: {error.read()[:200]!r}") from error
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as error:
            last = repr(error)
        if attempt < attempts - 1:
            sleep(2 ** (attempt + 1) + random.random())
    raise FetchError(f"{url}: gave up after {attempts} attempts ({last})")


def _as_list(payload, expected: int) -> list:
    payload = payload if isinstance(payload, list) else [payload]
    if len(payload) != expected:
        raise FetchError(f"expected {expected} locations, got {len(payload)}")
    return payload


def fetch_live(stations: dict, issue_day: date, fetch=get_json) -> tuple:
    """Return (runs, era5): one payload per station key. `stations` maps key -> Station."""
    keys = list(stations)
    point = {"latitude": ",".join(str(stations[k].latitude) for k in keys),
             "longitude": ",".join(str(stations[k].longitude) for k in keys)}
    target = issue_day + timedelta(days=1)
    runs = _as_list(fetch(PREVIOUS_RUNS_URL, {
        **point, "models": PRIMARY_MODEL, "timezone": "GMT", "hourly": ",".join(FORECAST_COLUMNS),
        "start_date": issue_day.isoformat(), "end_date": target.isoformat()}), len(keys))
    last = target - timedelta(days=OBS_LAG_DAYS)
    era5 = _as_list(fetch(ERA5_URL, {
        **point, "models": "era5", "timezone": "Asia/Kolkata", "daily": "temperature_2m_min",
        "start_date": (last - timedelta(days=OBS_WINDOW_DAYS - 1)).isoformat(),
        "end_date": last.isoformat()}), len(keys))
    return dict(zip(keys, runs)), dict(zip(keys, era5))


def same_grid(payload: dict, expected) -> bool:
    """True if the forecast came from the grid cell the model was trained on."""
    return [payload["latitude"], payload["longitude"]] == list(expected)

"""Download the ERA5 target and archived forecasts, one file per source, district and year."""

from datetime import date, timedelta

from tqdm import tqdm

from aagahi.config import (DISTRICTS, ERA5_START, LEADS, MODELS, RAW_DIR, VARIABLES,
                           districts_for)
from aagahi.data.openmeteo import call_weight, fetch

ERA5_URL = "https://archive-api.open-meteo.com/v1/archive"
PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"


def forecast_columns() -> list:
    return [f"{variable}_previous_day{lead}" for variable in VARIABLES for lead in LEADS]


def year_chunks(start: date, end: date):
    for year in range(start.year, end.year + 1):
        yield max(start, date(year, 1, 1)), min(end, date(year, 12, 31))


def _requests_for(end: date):
    """Yield (url, params, cache path, weight) for everything we need."""
    for district, (latitude, longitude) in DISTRICTS.items():
        for first, last in year_chunks(date.fromisoformat(ERA5_START), end):
            params = {
                "latitude": latitude,
                "longitude": longitude,
                "start_date": first.isoformat(),
                "end_date": last.isoformat(),
                "daily": "temperature_2m_min",
                "timezone": "Asia/Kolkata",  # IST day boundary
                "models": "era5",  # the default mixes in other products
            }
            path = RAW_DIR / "era5" / district / f"{first}_{last}.json.gz"
            yield ERA5_URL, params, path, call_weight(1, (last - first).days + 1)

    columns = forecast_columns()
    for model, model_start in MODELS.items():
        for district in districts_for(model):
            latitude, longitude = DISTRICTS[district]
            for first, last in year_chunks(date.fromisoformat(model_start), end):
                params = {
                    "latitude": latitude,
                    "longitude": longitude,
                    "start_date": first.isoformat(),
                    "end_date": last.isoformat(),
                    "hourly": ",".join(columns),
                    "timezone": "GMT",
                    "models": model,
                }
                path = RAW_DIR / "previous_runs" / model / district / f"{first}_{last}.json.gz"
                yield PREVIOUS_RUNS_URL, params, path, call_weight(len(columns), (last - first).days + 1)


def download_all(end: date = None) -> None:
    end = end or date.today() - timedelta(days=1)
    jobs = list(_requests_for(end))
    pending = sum(weight for _, _, path, weight in jobs if not path.exists())
    print(f"{len(jobs)} files up to {end}; about {pending:.0f} weighted API calls still to make")
    for url, params, path, weight in tqdm(jobs, desc="download"):
        fetch(url, params, path, weight)

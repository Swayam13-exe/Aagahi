"""Shared settings for the data layer."""

from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
REPORTS_DIR = ROOT / "data" / "reports"

# (latitude, longitude) of each district headquarters town.
DISTRICTS = {
    "banaskantha": (24.17, 72.43),  # Palanpur
    "patan": (23.85, 72.12),
    "mehsana": (23.60, 72.37),
    "surendranagar": (22.73, 71.65),
    "rajkot": (22.30, 70.80),
    "kutch": (23.25, 69.67),  # Bhuj
}

VARIABLES = {
    "temperature_2m": "temp",
    "dew_point_2m": "dewpoint",
    "relative_humidity_2m": "rh",
    "cloud_cover": "cloud",
    "wind_speed_10m": "wind",
    "pressure_msl": "pressure",
}
LEADS = (1, 2)

# Previous Runs API models, mapped to the first date we request. Order is download priority.
# "best_match" is left out: it is a blend whose ingredients change over time.
MODELS = {
    "jma_gsm": "2016-01-01",
    "gfs_global": "2021-01-01",
    "ecmwf_ifs025": "2024-01-01",
    "icon_seamless": "2024-01-01",
    "gem_seamless": "2024-01-01",
    "meteofrance_seamless": "2024-01-01",
    "cma_grapes_global": "2024-01-01",
    "ukmo_seamless": "2024-01-01",
    "ecmwf_ifs": "2025-01-01",
    "ecmwf_aifs025_single": "2025-01-01",
}
# Too new to ever be the longest record, so fetched for one district only, to date their start.
SHORT_RECORD_MODELS = ("ecmwf_ifs", "ecmwf_aifs025_single")
PRIMARY_MODEL = "jma_gsm"
ERA5_START = "2016-01-01"

IST_OFFSET = timedelta(hours=5, minutes=30)
ISSUE_HOUR_IST = 18  # advisory goes out at 6 PM IST the evening before

# Forecast hours used as features, in hours after 00:00 UTC of the issue day.
# These are exact 6-hourly points; hours in between are interpolated across model runs.
FEATURE_HOURS = {
    "eve": 12,  # 17:30 IST, issue day
    "night": 18,  # 23:30 IST, issue day
    "dawn": 24,  # 05:30 IST, target day
}
# Assumed worst-case time between a model run's start and its data being downloadable.
PUBLISH_DELAY = timedelta(hours=6)

# ERA5 is published about 5 days late. The newest past observation we use is target - 7 days.
OBS_LAG_DAYS = 7
OBS_WINDOW_DAYS = 7

WINTER_MONTHS = (11, 12, 1, 2)


def districts_for(model: str) -> list:
    return ["rajkot"] if model in SHORT_RECORD_MODELS else list(DISTRICTS)

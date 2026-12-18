"""Shared settings for the data layer."""

from dataclasses import dataclass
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


# --- Stations: the current scope (see docs/DECISIONS.md). DISTRICTS above is the earlier study. ---


@dataclass(frozen=True)
class Station:
    noaa_id: str
    latitude: float
    longitude: float
    elevation_m: float
    deployed: bool  # False: used for training only
    crops: tuple  # crops the advisory covers there; sources in docs/SOURCES.md


STATIONS = {
    "churu": Station("42170099999", 28.250, 74.917, 291, True, ("mustard",)),
    "bikaner": Station("42165099999", 28.000, 73.300, 224, True, ("mustard", "jeera")),
    "jaisalmer": Station("42328099999", 26.900, 70.917, 231, True, ("mustard", "jeera")),
    "jodhpur": Station("42339099999", 26.251, 73.049, 219, True, ("mustard", "jeera")),
    "barmer": Station("42435099999", 25.750, 71.383, 194, True, ("mustard", "jeera")),
    "deesa": Station("42539099999", 24.200, 72.200, 136, True, ("mustard", "jeera")),
    "naliya": Station("42631099999", 23.250, 68.850, 21, False, ()),
    "bhuj": Station("42634099999", 23.288, 69.670, 82, False, ()),
}
STATION_YEARS = range(2016, 2026)  # NOAA daily files stop on 2025-08-24
STATION_WINTERS = range(2016, 2025)  # first year of each winter: 2016-17 to 2024-25

# Forecast minimum air temperature (C, at screen height) at or below which a tier applies.
# These are assumptions informed by docs/SOURCES.md, not validated damage thresholds.
TIERS = {"watch": 6.0, "frost_possible": 4.0, "frost_likely": 2.0}
TIER_NAMES = {"watch": "Watch", "frost_possible": "Frost possible", "frost_likely": "Frost likely"}
# Issue a tier's warning when its calibrated probability is at least this. Fixed before any results.
WARN_PROBABILITY = 0.30

# Model and evaluation, fixed before any model exists.
QUANTILES = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95)
FINAL_TEST_WINTERS = ("2023-24", "2024-25")
# Evidence label per station and tier, from the temporal (leave-one-winter-out) evaluation.
EVIDENCE_MIN_SPELLS = 10
EVIDENCE_MIN_WINTERS = 3
# Integer codes for the station feature; never reorder, saved models depend on them.
STATION_CODES = {key: code for code, key in enumerate(
    ("churu", "bikaner", "jaisalmer", "jodhpur", "barmer", "deesa", "naliya", "bhuj"))}

# Evaluation design, fixed before any model exists.
HELD_OUT_STATIONS = ("churu", "bikaner", "jaisalmer", "jodhpur", "naliya")
SENSITIVITY_EXCLUDE = ("churu", "bikaner")


def districts_for(model: str) -> list:
    return ["rajkot"] if model in SHORT_RECORD_MODELS else list(DISTRICTS)

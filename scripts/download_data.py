"""Download raw data into data/raw. Safe to re-run: cached files are skipped.

By default: NOAA station files, then ERA5 and JMA forecasts at the station points.
--feasibility fetches the earlier six-district, ten-model study instead (large).
"""

import argparse
from datetime import date

from aagahi.data.download import download_all, download_stations
from aagahi.data.stations import download_station_files

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--noaa-only", action="store_true", help="skip Open-Meteo")
parser.add_argument("--feasibility", action="store_true", help="the six-district study")
parser.add_argument("--end", type=date.fromisoformat, help="with --feasibility: last date to request")
args = parser.parse_args()

if args.feasibility:
    download_all(args.end)
else:
    download_station_files()
    if not args.noaa_only:
        download_stations()

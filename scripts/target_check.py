"""Is ERA5 cold enough to learn frost from? Compare winter minima with weather stations.

Station data: NOAA Global Summary of the Day. Its day is counted in UTC, which still
puts an Indian morning on the right date. Values are not quality-controlled by us.
"""

from io import StringIO

import pandas as pd
import requests
from tqdm import tqdm

from aagahi.config import DISTRICTS, RAW_DIR, REPORTS_DIR, WINTER_MONTHS
from aagahi.data.download import ERA5_URL
from aagahi.data.load import load_era5
from aagahi.data.openmeteo import call_weight, fetch

GSOD_URL = "https://www.ncei.noaa.gov/data/global-summary-of-the-day/access/{year}/{station}.csv"
# district: (station name, station id). No nearby station for Patan or Mehsana, and the
# archive has no files for Surendranagar.
STATIONS = {
    "banaskantha": ("Deesa", "42539099999"),
    "kutch": ("Bhuj", "42634099999"),
    "rajkot": ("Rajkot", "42737099999"),
}
# Colder places, to see whether frost shows up in thermometer records anywhere nearby.
COLD_STATIONS = {
    "Naliya (Kutch)": "42631099999",
    "Barmer (Rajasthan)": "42435099999",
    "Jodhpur (Rajasthan)": "42339099999",
    "Jaisalmer (Rajasthan)": "42328099999",
    "Bikaner (Rajasthan)": "42165099999",
    "Churu (Rajasthan)": "42170099999",
}
WINTERS = range(2016, 2025)  # 2016-17 to 2024-25
THRESHOLDS = (10, 8, 6, 4)


def station_minima(station: str) -> pd.Series:
    frames = []
    for year in range(WINTERS[0], WINTERS[-1] + 2):
        path = RAW_DIR / "noaa_gsod" / f"{station}_{year}.csv"
        if not path.exists():
            response = requests.get(GSOD_URL.format(year=year, station=station), timeout=120)
            if response.status_code == 404:
                continue
            response.raise_for_status()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(response.content)
        frames.append(pd.read_csv(StringIO(path.read_text()), usecols=["DATE", "MIN"]))
    data = pd.concat(frames)
    fahrenheit = data.set_index(pd.to_datetime(data.DATE)).MIN.astype(float)
    return ((fahrenheit[fahrenheit < 9000] - 32) * 5 / 9).round(1)  # 9999.9 means missing


def era5_land_minima(district: str) -> pd.Series:
    latitude, longitude = DISTRICTS[district]
    parts = []
    for year in WINTERS:
        first, last = pd.Timestamp(year, 11, 1), pd.Timestamp(year + 1, 3, 1) - pd.Timedelta(days=1)
        params = {"latitude": latitude, "longitude": longitude, "start_date": str(first.date()),
                  "end_date": str(last.date()), "daily": "temperature_2m_min",
                  "timezone": "Asia/Kolkata", "models": "era5_land"}
        path = RAW_DIR / "era5_land" / district / f"{first.date()}_{last.date()}.json.gz"
        daily = fetch(ERA5_URL, params, path, call_weight(1, (last - first).days + 1))["daily"]
        parts.append(pd.Series(daily["temperature_2m_min"], index=pd.to_datetime(daily["time"])))
    return pd.concat(parts).astype(float)


def cold_station_counts() -> pd.DataFrame:
    rows = []
    for name, station in tqdm(COLD_STATIONS.items(), desc="cold stations"):
        minima = station_minima(station)
        in_range = (minima.index >= f"{WINTERS[0]}-11-01") & (minima.index < f"{WINTERS[-1] + 1}-03-01")
        winter = minima[in_range & minima.index.month.isin(WINTER_MONTHS)]
        rows.append({"station": name, "mornings": len(winter), "lowest_c": winter.min(),
                     **{f"<= {t} C": int((winter <= t).sum()) for t in (8, 6, 4, 2)}})
    return pd.DataFrame(rows)


def main():
    rows = []
    for district, (name, station) in tqdm(STATIONS.items(), desc="stations"):
        table = pd.DataFrame({"station": station_minima(station), "era5": load_era5(district),
                              "era5_land": era5_land_minima(district)}).dropna()
        table = table[table.index.month.isin(WINTER_MONTHS)]
        coldest = table[table.station <= table.station.quantile(0.1)]
        for source in table.columns:
            row = {"district": district, "station": name, "source": source, "mornings": len(table),
                   "lowest_c": table[source].min(),
                   "minus_station_c": round((table[source] - table.station).mean(), 1),
                   "minus_station_coldest_tenth_c": round((coldest[source] - coldest.station).mean(), 1)}
            row.update({f"<= {t} C": int((table[source] <= t).sum()) for t in THRESHOLDS})
            rows.append(row)
    result = pd.DataFrame(rows)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    result.to_csv(REPORTS_DIR / "target_check.csv", index=False)
    print(result.to_string(index=False))

    colder = cold_station_counts()
    colder.to_csv(REPORTS_DIR / "cold_stations.csv", index=False)
    print(colder.to_string(index=False))


if __name__ == "__main__":
    main()

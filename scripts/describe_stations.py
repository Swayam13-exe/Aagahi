"""Describe the station data and write docs/station_data.md plus CSVs in data/reports.

No model is involved. The ERA5 and feature-table sections appear once those inputs exist.
"""

import pandas as pd
import pyarrow.parquet as pq
from tqdm import tqdm

from aagahi.config import (PROCESSED_DIR, REPORTS_DIR, ROOT, STATIONS, TIERS, WINTER_MONTHS)
from aagahi.data.load import load_station_era5
from aagahi.data.stations import gaps, load_dawn_minima, load_gsod_minima
from aagahi.evaluate import splits
from aagahi.evaluate.events import count_events
from aagahi.features.dataset import winter_dates


def markdown(frame: pd.DataFrame) -> str:
    lines = ["| " + " | ".join(map(str, frame.columns)) + " |", "|" + " --- |" * len(frame.columns)]
    for row in frame.astype(object).where(frame.notna(), "-").itertuples(index=False):
        lines.append("| " + " | ".join(map(str, row)) + " |")
    return "\n".join(lines)


def winter_label(dates: pd.DatetimeIndex) -> list:
    return [f"{y}-{(y + 1) % 100:02d}" for y in dates.year - (dates.month < 7)]


def main():
    dates = winter_dates()
    days = pd.Series(winter_label(dates), index=dates)
    coverage, quality, missing, alignment, march, rows = [], [], [], [], [], []

    for key, station in tqdm(STATIONS.items(), desc="stations"):
        minima = load_dawn_minima(key)
        target = minima.tmin_c.reindex(dates)
        per_winter = target.groupby(days).count()
        coverage.append({"station": key, "role": "deployed" if station.deployed else "training only",
                         "mornings": int(target.notna().sum()), "of": len(dates),
                         **per_winter.to_dict()})
        flags = minima.flag.reindex(dates).fillna("")
        quality.append({"station": key,
                        **{name: int((flags == name).sum()) for name in
                           ("noaa_quality", "impossible_value", "above_current_temperature", "spike")}})
        for first, last, length in gaps(target, dates):
            missing.append({"station": key, "from": first, "to": last, "mornings": length})

        both = load_gsod_minima(key).join(minima.tmin_c, how="inner").dropna()
        both = both[both.index.isin(dates)]
        difference = both.gsod_c - both.tmin_c
        alignment.append({"station": key, "mornings": len(both),
                          "gsod_rebuilt_pct": round(100 * both.derived.mean(), 1),
                          "same_pct": round(100 * (difference.abs() <= 0.15).mean(), 1),
                          "differ_over_1c_pct": round(100 * (difference.abs() > 1).mean(), 1),
                          "gsod_minus_report_c": round(difference.mean(), 2)})

        all_march = minima.tmin_c[(minima.index.month == 3) & minima.index.year.isin(range(2017, 2026))]
        march.append({"station": key, "march_mornings": int(all_march.notna().sum()),
                      **{f"<= {t:g} C": int((all_march <= t).sum()) for t in TIERS.values()}})
        rows.append(pd.DataFrame({"station": key, "target_date": dates, "winter": days.to_numpy(),
                                  "tmin_c": target.to_numpy()}))

    table = pd.concat(rows, ignore_index=True)

    def events(frame, label):
        out = dict(label)
        for name, threshold in TIERS.items():
            counts = count_events(frame, threshold)
            out[f"{name} mornings"] = counts["mornings"]
            out[f"{name} spells"] = counts["station_spells"]
        return out

    by_station = [events(table[table.station == s], {"station": s}) for s in STATIONS]
    by_station.append(events(table, {"station": "all (spells summed)"}))
    regional = pd.DataFrame([
        {"tier": name, "at_or_below_c": t,
         "all stations": count_events(table, t)["regional_episodes"],
         "without churu and bikaner": count_events(
             table[~table.station.isin(["churu", "bikaner"])], t)["regional_episodes"]}
        for name, t in TIERS.items()])

    observed = table[table.tmin_c.notna()]
    folds = []
    for scheme in (splits.leave_one_station_out, splits.leave_one_winter_out):
        for fold in scheme(observed):
            folds.append(events(observed.loc[fold.test], {"test fold": fold.name,
                                                          "test mornings": len(fold.test)}))

    reports = {"station_coverage": pd.DataFrame(coverage), "station_quality": pd.DataFrame(quality),
               "station_gaps": pd.DataFrame(missing), "station_alignment": pd.DataFrame(alignment),
               "station_events": pd.DataFrame(by_station), "station_march": pd.DataFrame(march),
               "regional_episodes": regional, "fold_events": pd.DataFrame(folds)}

    offsets = []
    for key in STATIONS:
        try:
            era5 = load_station_era5(key)
        except FileNotFoundError:
            continue
        pair = pd.DataFrame({"station": load_dawn_minima(key).tmin_c.reindex(dates),
                             "era5": era5.reindex(dates)}).dropna()
        cold = pair[pair.station <= pair.station.quantile(0.1)]
        daily = pair.reindex(pd.date_range(pair.index.min(), pair.index.max()))
        anomaly = daily - daily.rolling(31, center=True, min_periods=10).mean()
        offsets.append({
            "station": key, "mornings": len(pair),
            "era5_minus_station_c": round((pair.era5 - pair.station).mean(), 2),
            "on_coldest_tenth_c": round((cold.era5 - cold.station).mean(), 2),
            # Alignment check: the station should match ERA5 best on the same date.
            "r_era5_day_before": round(anomaly.station.corr(anomaly.era5.shift(1)), 2),
            "r_same_day": round(anomaly.station.corr(anomaly.era5), 2),
            "r_era5_day_after": round(anomaly.station.corr(anomaly.era5.shift(-1)), 2),
            **{f"era5 <= {t:g} C": int((pair.era5 <= t).sum()) for t in TIERS.values()},
            **{f"station <= {t:g} C": int((pair.station <= t).sum()) for t in TIERS.values()},
        })
    if offsets:
        reports["station_era5_offset"] = pd.DataFrame(offsets)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    for name, frame in reports.items():
        frame.to_csv(REPORTS_DIR / f"{name}.csv", index=False)

    offset_text = (markdown(reports["station_era5_offset"]) if offsets
                   else "Not yet computed: ERA5 at the station points has not been downloaded.")
    features = PROCESSED_DIR / "features.parquet"
    built = ""
    if features.exists() and "station" in pq.read_schema(features).names:
        counts = pd.read_parquet(features, columns=["station"]).groupby("station").size()
        built = "\n## Feature table\n\nRows with a target and every forecast feature:\n\n" + markdown(
            counts.rename("rows").reset_index()) + "\n"

    text = f"""# Station data

Generated by `scripts/describe_stations.py`. Do not edit by hand.

Station observations: NOAA NCEI Integrated Surface Database and Global Summary of the Day.
Contains modified Copernicus Climate Change Service information (ERA5), via
[Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).

Target: the minimum in the 08:30 IST report, November to February, 2016-17 to 2024-25.
Tiers (forecast minimum air temperature, an assumption, see [SOURCES.md](SOURCES.md)):
{", ".join(f"{name} <= {t:g} C" for name, t in TIERS.items())}.

## Mornings with a target, by winter

{markdown(reports["station_coverage"])}

## Quality checks

Counts of winter values dropped, except "spike" (more than 8 C from the surrounding week), kept.

{markdown(reports["station_quality"])}

Gaps of 7 or more mornings:

{markdown(reports["station_gaps"])}

## Why not the daily summary's MIN

`same_pct`: daily-summary MIN equals the 08:30 report. `gsod_rebuilt_pct`: NOAA rebuilt MIN from
readings over the UTC day.

{markdown(reports["station_alignment"])}

## ERA5 against each station

Offsets are ERA5 minus station. The `r_` columns correlate day-to-day anomalies.

{offset_text}

## Cold mornings and spells

A spell is a run of consecutive cold mornings at one station.

{markdown(reports["station_events"])}

A regional episode is a run of dates with any station cold, so one cold wave counts once:

{markdown(regional)}

## What each test fold contains

{markdown(reports["fold_events"])}

## March (outside the season used)

{markdown(reports["station_march"])}
{built}"""
    (ROOT / "docs" / "station_data.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()

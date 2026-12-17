"""Measure what data we have and write docs/data_coverage.md plus CSVs in data/reports."""

from itertools import combinations

import pandas as pd
from tqdm import tqdm

from aagahi.config import (DISTRICTS, MODELS, PRIMARY_MODEL, REPORTS_DIR, ROOT, SHORT_RECORD_MODELS,
                           WINTER_MONTHS, districts_for)
from aagahi.data.load import grid_point, load_era5, load_forecast
from aagahi.features.build import complete_rows
from aagahi.features.dataset import district_table

THRESHOLDS = (10, 8, 6, 4)
FULL_WINTER_DAYS = 110  # a Nov-Feb season has 120 or 121
COMPARE_MIN_WINTER_DAYS = 250  # shorter records would shrink the shared comparison to a few weeks


def coverage_row(model, district, table):
    usable = table[complete_rows(table)]
    temperature = load_forecast(model, district)["temperature_2m_previous_day1"]
    row = {"model": model, "district": district,
           "temperature_from": temperature.first_valid_index().date()}
    if usable.empty:
        return {**row, "usable_days": 0}
    first, last = usable.target_date.min(), usable.target_date.max()
    expected = (last - first).days + 1
    per_winter = usable[usable.is_winter].groupby("winter").size()
    return {**row, "all_variables_from": first.date(), "to": last.date(),
            "usable_days": len(usable), "missing_days": expected - len(usable),
            "missing_pct": round(100 * (1 - len(usable) / expected), 1),
            "winter_days": int(per_winter.sum()),
            "full_winters": int((per_winter >= FULL_WINTER_DAYS).sum())}


def markdown(frame: pd.DataFrame) -> str:
    lines = ["| " + " | ".join(map(str, frame.columns)) + " |", "|" + " --- |" * len(frame.columns)]
    for row in frame.astype(object).where(frame.notna(), "-").itertuples(index=False):
        lines.append("| " + " | ".join(map(str, row)) + " |")
    return "\n".join(lines)


def raw_errors(tables: dict) -> pd.DataFrame:
    """Uncorrected 05:30 forecast temperature minus ERA5 minimum."""
    frames = []
    for (model, district), table in tables.items():
        usable = table[complete_rows(table) & table.is_winter]
        for lead in (1, 2):
            frames.append(pd.DataFrame({
                "model": model, "district": district, "lead": lead,
                "winter": usable.winter, "target_date": usable.target_date,
                "error": usable[f"d{lead}_temp_dawn"] - usable.tmin_c}))
    return pd.concat(frames, ignore_index=True)


def summarise_error(errors: pd.DataFrame, by: list) -> pd.DataFrame:
    # "after bias" removes each district's average offset within the group (in-sample).
    centred = errors.error - errors.groupby(by + ["district"]).error.transform("mean")
    grouped = errors.assign(abs_error=errors.error.abs(), abs_centred=centred.abs()).groupby(by)
    return grouped.agg(mornings=("target_date", "nunique"), bias_c=("error", "mean"),
                       mae_c=("abs_error", "mean"), mae_after_bias_c=("abs_centred", "mean")
                       ).round(2).reset_index()


def cold_nights(dates: pd.DatetimeIndex) -> tuple:
    series = pd.DataFrame({district: load_era5(district) for district in DISTRICTS})
    winter = series.reindex(dates)
    winter = winter[winter.index.month.isin(WINTER_MONTHS)]
    rows = []
    for name, values in [*winter.items(), ("any district", winter.min(axis=1))]:
        rows.append({"district": name, "winter_mornings": int(values.notna().sum()),
                     "lowest_c": values.min(),
                     **{f"<= {t} C": int((values <= t).sum()) for t in THRESHOLDS}})
    monthly_mean = winter.groupby([winter.index.month]).transform("mean")
    correlation = (winter - monthly_mean).corr()
    pairs = [correlation.loc[a, b] for a, b in combinations(DISTRICTS, 2)]
    return pd.DataFrame(rows), min(pairs), max(pairs)


def shared_series() -> list:
    lines = []
    for model in (m for m in MODELS if m not in SHORT_RECORD_MODELS):
        data = {district: load_forecast(model, district) for district in DISTRICTS}
        for a, b in combinations(DISTRICTS, 2):
            columns = [c for c in data[a] if not c.startswith("temperature")]
            if data[a][columns].equals(data[b][columns]):
                lines.append(f"{model}: {a} and {b}")
    return lines


def main():
    tables = {(m, d): district_table(m, d)
              for m in tqdm(MODELS, desc="models") for d in districts_for(m)}
    coverage = pd.DataFrame([coverage_row(m, d, t) for (m, d), t in tqdm(tables.items(), desc="coverage")])
    primary_dates = pd.DatetimeIndex(sorted(set().union(*[
        t[complete_rows(t)].target_date for (m, _), t in tables.items() if m == PRIMARY_MODEL])))
    cold, lowest_r, highest_r = cold_nights(primary_dates)

    compared = coverage[(coverage.winter_days >= COMPARE_MIN_WINTER_DAYS)
                        & ~coverage.model.isin(SHORT_RECORD_MODELS)].model.unique()
    errors = raw_errors({k: t for k, t in tables.items() if k[0] in compared})
    keys = ["district", "target_date", "lead"]
    in_all = errors.groupby(keys).model.transform("nunique") == errors.model.nunique()
    by_model = summarise_error(errors[in_all], ["model", "lead"]).sort_values(["lead", "mae_after_bias_c"])
    by_winter = summarise_error(errors[errors.model == PRIMARY_MODEL], ["winter", "lead"])
    grid = pd.DataFrame([{"district": d, "requested": DISTRICTS[d],
                          "forecast_cell": grid_point(PRIMARY_MODEL, d)} for d in DISTRICTS])
    shared = shared_series()

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    coverage.to_csv(REPORTS_DIR / "coverage.csv", index=False)
    cold.to_csv(REPORTS_DIR / "cold_nights.csv", index=False)
    by_model.to_csv(REPORTS_DIR / "raw_error_by_model.csv", index=False)
    by_winter.to_csv(REPORTS_DIR / "raw_error_by_winter.csv", index=False)

    report = f"""# Data coverage

Generated by `scripts/coverage_report.py`. Do not edit by hand.

Sources: weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0). Contains modified
Copernicus Climate Change Service information (ERA5).

## Forecast archive by model and district

A day is **usable** when the ERA5 target and all six variables, at both leads and all three
forecast hours, are present. Winter is November to February. Models too new to be the longest
record ({", ".join(SHORT_RECORD_MODELS)}) were fetched for Rajkot only and are left out of the
error comparison.

{markdown(coverage)}

## ERA5 winter minimum temperature

Over the winter mornings covered by `{PRIMARY_MODEL}`. Columns count mornings at or below each value.

{markdown(cold)}

Day-to-day winter anomalies are correlated between districts (r = {lowest_r:.2f} to {highest_r:.2f}),
so six districts are far less than six independent samples.

## Raw forecast error, winter mornings

The forecast temperature at 05:30 IST minus the ERA5 daily minimum, with **no model or correction
of ours**. "After bias" removes each district's average offset, measured on the same data.

Models with at least {COMPARE_MIN_WINTER_DAYS} winter mornings, on the mornings they all have:

{markdown(by_model)}

`{PRIMARY_MODEL}` by winter, to check the archive behaves consistently:

{markdown(by_winter)}

## Target check: ERA5 against weather stations

Same mornings for all three sources, winters 2016-17 to 2024-25. Station data: NOAA Global Summary
of the Day, not quality-controlled by us. From `scripts/target_check.py`.

{markdown(pd.read_csv(REPORTS_DIR / "target_check.csv"))}

Winter mornings at colder stations, same winters:

{markdown(pd.read_csv(REPORTS_DIR / "cold_stations.csv"))}

## Grid cells

{markdown(grid)}

District pairs with identical non-temperature forecasts (same coarse grid cell):
{"".join(chr(10) + "- " + line for line in shared) or " none."}
"""
    (ROOT / "docs" / "data_coverage.md").write_text(report, encoding="utf-8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()

"""Cold mornings, cold spells and warning scores.

A spell is a run of consecutive cold mornings at one station. A regional episode is a run of
dates on which any station was cold: one cold wave hitting five stations counts once.
"""

import pandas as pd


def spells(dates) -> list:
    """Group dates into runs of consecutive days: [(first, last, mornings), ...]."""
    runs = []
    for day in sorted(pd.DatetimeIndex(dates).unique()):
        if runs and day - runs[-1][1] == pd.Timedelta(days=1):
            runs[-1] = (runs[-1][0], day, runs[-1][2] + 1)
        else:
            runs.append((day, day, 1))
    return runs


def count_events(table: pd.DataFrame, threshold: float) -> dict:
    cold = table[table.tmin_c <= threshold]
    return {
        "mornings": len(cold),
        "station_spells": sum(len(spells(g.target_date)) for _, g in cold.groupby("station")),
        "regional_episodes": len(spells(cold.target_date)),
    }


def tier_scores(table: pd.DataFrame, warned: pd.Series, threshold: float) -> dict:
    """Score warnings (True/False per row) against observed minima at or below `threshold`."""
    scored = table[table.tmin_c.notna()]
    observed = scored.tmin_c <= threshold
    warned = warned.reindex(scored.index).astype(bool)
    hits = int((observed & warned).sum())
    misses = int((observed & ~warned).sum())
    false_alarms = int((~observed & warned).sum())

    seen = caught = 0
    for _, group in scored[observed].groupby("station"):
        for first, last, _ in spells(group.target_date):
            seen += 1
            caught += bool(warned[group.index[group.target_date.between(first, last)]].any())
    return {
        "mornings": len(scored), "cold_mornings": hits + misses, "hits": hits, "misses": misses,
        "false_alarms": false_alarms,
        "recall": hits / (hits + misses) if hits + misses else None,
        "precision": hits / (hits + false_alarms) if hits + false_alarms else None,
        "spells": seen, "spells_caught": caught,
    }


def interval_coverage(observed: pd.Series, low: pd.Series, high: pd.Series) -> float:
    """Share of observations inside the forecast interval, for checking calibration."""
    known = observed.notna()
    return float(observed[known].between(low[known], high[known]).mean())

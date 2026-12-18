"""Cold mornings, cold spells and warning scores.

A spell is a run of consecutive cold mornings at one station. A regional episode is a run of
dates on which any station was cold: one cold wave hitting five stations counts once.
"""

import pandas as pd


def spells(dates, observed=None) -> list:
    """Group dates into runs of consecutive days: [(first, last, mornings), ...].

    With `observed` (all dates that have an observation), days with no observation do not
    break a run: a missing reading in the middle of a cold spell does not split it in two.
    """
    seen = None if observed is None else set(pd.DatetimeIndex(observed))
    runs = []
    for day in sorted(pd.DatetimeIndex(dates).unique()):
        if runs:
            between = pd.date_range(runs[-1][1] + pd.Timedelta(days=1), day - pd.Timedelta(days=1))
            joined = len(between) == 0 or (seen is not None and not any(d in seen for d in between))
            if joined and len(between) <= 3:
                runs[-1] = (runs[-1][0], day, runs[-1][2] + 1)
                continue
        runs.append((day, day, 1))
    return runs


def count_events(table: pd.DataFrame, threshold: float) -> dict:
    known = table[table.tmin_c.notna()]
    cold = known[known.tmin_c <= threshold]
    return {
        "mornings": len(cold),
        "station_spells": sum(
            len(spells(g.target_date, known.target_date[known.station == s]))
            for s, g in cold.groupby("station")),
        "regional_episodes": len(spells(cold.target_date, known.target_date)),
    }


def winter_of(day) -> str:
    year = day.year - (day.month < 7)
    return f"{year}-{(year + 1) % 100:02d}"


def tier_scores(table: pd.DataFrame, warned: pd.Series, threshold: float) -> dict:
    """Score warnings (True/False per row) against observed minima at or below `threshold`.

    Counts mornings and distinct spells. A false-alarm spell is a run of warned mornings at
    one station in which no morning was cold.
    """
    scored = table[table.tmin_c.notna()]
    observed = scored.tmin_c <= threshold
    warned = warned.reindex(scored.index).fillna(False).astype(bool)
    hits = int((observed & warned).sum())
    misses = int((observed & ~warned).sum())
    false_alarms = int((~observed & warned).sum())

    seen = caught = false_spells = 0
    winters = set()
    for station, group in scored.groupby("station"):
        dates = group.target_date
        for first, last, _ in spells(dates[observed[group.index]], dates):
            inside = group.index[dates.between(first, last)]
            seen += 1
            caught += bool(warned[inside].any())
            winters.add(winter_of(first))
        for first, last, _ in spells(dates[warned[group.index]], dates):
            inside = group.index[dates.between(first, last)]
            false_spells += not bool(observed[inside].any())
    return {
        "mornings": len(scored), "cold_mornings": hits + misses, "hits": hits, "misses": misses,
        "false_alarm_mornings": false_alarms,
        "recall": hits / (hits + misses) if hits + misses else None,
        "precision": hits / (hits + false_alarms) if hits + false_alarms else None,
        "spells": seen, "spells_caught": caught, "spells_missed": seen - caught,
        "false_alarm_spells": false_spells, "winters_with_spells": len(winters),
    }


def interval_coverage(observed: pd.Series, low: pd.Series, high: pd.Series) -> float:
    """Share of observations inside the forecast interval, for checking calibration."""
    known = observed.notna()
    return float(observed[known].between(low[known], high[known]).mean())

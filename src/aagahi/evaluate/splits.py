"""Cross-validation folds, fixed before any model exists.

Three schemes: leave one winter out, leave one station out, and both together (the held-out
station in a winter the model has not seen anywhere). Neighbouring stations see the same cold
waves, so leave-one-station-out alone is optimistic.

Never tune on a test fold: choose settings with `tuning_folds`, which only sees training rows.
"""

from dataclasses import dataclass

import pandas as pd

from aagahi.config import HELD_OUT_STATIONS


@dataclass(frozen=True)
class Fold:
    name: str
    train: pd.Index
    test: pd.Index


def _without(table: pd.DataFrame, exclude) -> pd.DataFrame:
    return table[~table.station.isin(exclude)]


def leave_one_winter_out(table: pd.DataFrame, exclude=()):
    table = _without(table, exclude)
    for winter in sorted(table.winter.unique()):
        held = table.winter == winter
        yield Fold(f"winter={winter}", table.index[~held], table.index[held])


def leave_one_station_out(table: pd.DataFrame, held_out=HELD_OUT_STATIONS, exclude=()):
    table = _without(table, exclude)
    for station in held_out:
        held = table.station == station
        if held.any():
            yield Fold(f"station={station}", table.index[~held], table.index[held])


def station_and_winter_out(table: pd.DataFrame, held_out=HELD_OUT_STATIONS, exclude=()):
    table = _without(table, exclude)
    for station in held_out:
        for winter in sorted(table.winter.unique()):
            test = (table.station == station) & (table.winter == winter)
            train = (table.station != station) & (table.winter != winter)
            if test.any():
                yield Fold(f"station={station},winter={winter}", table.index[train], table.index[test])


def tuning_folds(table: pd.DataFrame, fold: Fold, by: str = "winter"):
    """Inner folds drawn only from `fold.train`, leaving out one winter or one station at a time."""
    inner = table.loc[fold.train]
    for value in sorted(inner[by].unique()):
        held = inner[by] == value
        yield Fold(f"{fold.name}/tune {by}={value}", inner.index[~held], inner.index[held])


def final_test(table: pd.DataFrame, test_winters):
    """Train on every winter before `test_winters`, test on them."""
    held = table.winter.isin(test_winters)
    first_test = min(test_winters)
    train = table.winter < first_test
    yield Fold(f"final_test={'+'.join(test_winters)}", table.index[train], table.index[held])

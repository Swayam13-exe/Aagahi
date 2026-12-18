"""Baselines the model has to beat. Each is fitted on training rows only."""

import numpy as np
import pandas as pd

from aagahi.config import QUANTILES


def raw_min(table: pd.DataFrame) -> pd.Series:
    """JMA's own forecast minimum: the colder of its 23:30 and 05:30 IST values (lead 1)."""
    return table[["d1_temp_night", "d1_temp_dawn"]].min(axis=1)


class BiasCorrected:
    """Raw minimum + each station's average error, with that station's error spread.

    A station missing from training (new-site transfer) gets the pooled offset and spread.
    """

    def __init__(self, levels=QUANTILES):
        self.levels = np.asarray(levels)

    def fit(self, train: pd.DataFrame):
        error = train.tmin_c - raw_min(train)
        self.pooled = self._summarise(error)
        self.by_station = {s: self._summarise(e) for s, e in error.groupby(train.station)}
        return self

    def _summarise(self, error):
        offset = error.mean()
        return offset, np.quantile(error - offset, self.levels)

    def predict(self, table: pd.DataFrame) -> np.ndarray:
        base = raw_min(table).to_numpy()
        out = np.empty((len(table), len(self.levels)))
        for i, station in enumerate(table.station):
            offset, spread = self.by_station.get(station, self.pooled)
            out[i] = base[i] + offset + spread
        return out


def climatology(train: pd.DataFrame, test: pd.DataFrame, threshold: float) -> np.ndarray:
    """Share of training mornings at or below `threshold`, by station and month."""
    known = train[train.tmin_c.notna()]
    month = known.target_date.dt.month
    rate = (known.tmin_c <= threshold).groupby([known.station, month]).mean()
    fallback = (known.tmin_c <= threshold).groupby(month).mean()
    keys = zip(test.station, test.target_date.dt.month)
    return np.array([rate.get((s, m), fallback.get(m, 0.0)) for s, m in keys])

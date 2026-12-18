"""Load the saved model and turn inputs into calibrated forecasts.

Depends only on numpy and lightgbm, so Lambda can use it as is. The distribution functions
here are also used in training, so training and serving compute probabilities the same way.
"""

import json
from pathlib import Path

import lightgbm as lgb
import numpy as np


def _strictly_increasing(values: np.ndarray) -> np.ndarray:
    """Sorted quantile values with ties nudged apart, so interpolation is well defined."""
    values = np.sort(values)
    return values + np.arange(len(values)) * 1e-6


def _extrapolate(x, xp, fp):
    """np.interp with straight-line tails instead of flat ones."""
    y = np.interp(x, xp, fp)
    low_slope = (fp[1] - fp[0]) / (xp[1] - xp[0])
    high_slope = (fp[-1] - fp[-2]) / (xp[-1] - xp[-2])
    y = np.where(x < xp[0], fp[0] + (x - xp[0]) * low_slope, y)
    return np.where(x > xp[-1], fp[-1] + (x - xp[-1]) * high_slope, y)


def cdf(quantile_values: np.ndarray, levels, thresholds) -> np.ndarray:
    """P(min <= threshold) for each row of quantile values: shape (rows, thresholds)."""
    levels, thresholds = np.asarray(levels, float), np.atleast_1d(np.asarray(thresholds, float))
    out = np.empty((len(quantile_values), len(thresholds)))
    for i, row in enumerate(quantile_values):
        out[i] = _extrapolate(thresholds, _strictly_increasing(row), levels)
    return np.clip(out, 0.0, 1.0)


def inverse_cdf(quantile_values: np.ndarray, levels, probabilities) -> np.ndarray:
    """Temperature at each probability for each row: shape (rows, probabilities)."""
    levels = np.asarray(levels, float)
    probabilities = np.atleast_2d(probabilities)
    if probabilities.shape[0] == 1:
        probabilities = np.repeat(probabilities, len(quantile_values), axis=0)
    out = np.empty(probabilities.shape)
    for i, row in enumerate(quantile_values):
        out[i] = _extrapolate(probabilities[i], levels, _strictly_increasing(row))
    return out


class Calibration:
    """Recalibrates the predictive distribution: calibrated P = G(F(t)).

    G is the empirical distribution of F(observed) on out-of-fold predictions, kept on a grid.
    """

    GRID = np.linspace(0.0, 1.0, 101)

    def __init__(self, values):
        self.values = np.maximum.accumulate(np.clip(np.asarray(values, float), 0.0, 1.0))

    @classmethod
    def fit(cls, quantile_values, levels, observed):
        pit = np.sort(np.array([cdf(q[None, :], levels, y)[0, 0]
                                for q, y in zip(quantile_values, observed)]))
        ranks = np.arange(1, len(pit) + 1) / (len(pit) + 1)
        xp, fp = np.concatenate([[0.0], pit, [1.0]]), np.concatenate([[0.0], ranks, [1.0]])
        xp = np.maximum.accumulate(xp) + np.arange(len(xp)) * 1e-9
        return cls(np.interp(cls.GRID, xp, fp))

    @classmethod
    def identity(cls):
        return cls(cls.GRID.copy())

    def probability(self, raw_probability):
        return np.interp(raw_probability, self.GRID, self.values)

    def raw_level(self, calibrated_level):
        values = self.values + np.arange(len(self.values)) * 1e-9
        return np.interp(calibrated_level, values, self.GRID)


def calibrated(quantile_values, levels, calibration: Calibration, thresholds, out_levels):
    """Tier probabilities and calibrated quantiles from raw quantile predictions."""
    probabilities = calibration.probability(cdf(quantile_values, levels, thresholds))
    raw_levels = calibration.raw_level(np.asarray(out_levels, float))
    return probabilities, inverse_cdf(quantile_values, levels, raw_levels[None, :])


class SavedModel:
    """A model saved by aagahi.model.quantile.save: LightGBM text files plus model_meta.json."""

    def __init__(self, folder):
        folder = Path(folder)
        self.meta = json.loads((folder / "model_meta.json").read_text(encoding="utf-8"))
        self.levels = self.meta["quantiles"]
        self.calibration = Calibration(self.meta["calibration"])
        self.boosters = {name: lgb.Booster(model_file=str(folder / name))
                         for name in self.meta["booster_files"].values()}

    def _booster(self, station, level):
        key = f"{level}" if self.meta["family"] == "pooled" else f"{station}|{level}"
        return self.boosters[self.meta["booster_files"][key]]

    def raw_quantiles(self, rows: list) -> np.ndarray:
        """`rows` are dicts with every name in meta['features'] plus 'station'."""
        features = self.meta["features"]
        codes = self.meta["station_codes"]
        matrix = np.array([[codes[r["station"]] if f == "station_code" else r[f] for f in features]
                           for r in rows], dtype=float)
        out = np.empty((len(rows), len(self.levels)))
        stations = np.array([r["station"] for r in rows])
        for station in np.unique(stations):
            pick = stations == station
            for j, level in enumerate(self.levels):
                out[pick, j] = self._booster(station, level).predict(matrix[pick])
        return np.sort(out, axis=1)

    def forecast(self, rows: list) -> list:
        quantiles = self.raw_quantiles(rows)
        tiers = self.meta["tiers"]
        out_levels = [0.05, 0.1, 0.5, 0.9, 0.95]
        probabilities, temps = calibrated(quantiles, self.levels, self.calibration,
                                          list(tiers.values()), out_levels)
        results = []
        for p_row, t_row in zip(probabilities, temps):
            p = {name: float(v) for name, v in zip(tiers, p_row)}
            results.append({
                "median_c": float(t_row[2]), "interval_80_c": [float(t_row[1]), float(t_row[3])],
                "interval_90_c": [float(t_row[0]), float(t_row[4])], "probabilities": p,
                "warned": [name for name in tiers if p[name] >= self.meta["warn_probability"]],
            })
        return results

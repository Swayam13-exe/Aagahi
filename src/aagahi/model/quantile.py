"""LightGBM quantile regression for the next morning's minimum, with calibration.

Families:
- "pooled": one model for all stations, station identity as a categorical feature.
- "per_station": a separate model per station, no station feature.
- "transfer": pooled without station identity, using latitude, longitude and elevation;
  only for predicting a station the model has never seen.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from aagahi.config import QUANTILES, STATION_CODES, TIERS, WARN_PROBABILITY
from aagahi.features.build import forecast_feature_names
from aagahi.model.baselines import raw_min
from aagahi.model.serve import Calibration

BASE_FEATURES = [*forecast_feature_names(), "obs_tmin_recent", "doy_sin", "doy_cos", "raw_min"]
FAMILY_FEATURES = {
    "pooled": BASE_FEATURES + ["station_code"],
    "per_station": BASE_FEATURES,
    "transfer": BASE_FEATURES + ["latitude", "longitude", "elevation_m"],
}
CONFIGS = {
    "small": {"num_leaves": 4, "learning_rate": 0.05, "num_boost_round": 200, "min_data_in_leaf": 60},
    "medium": {"num_leaves": 8, "learning_rate": 0.05, "num_boost_round": 300, "min_data_in_leaf": 30},
    "large": {"num_leaves": 16, "learning_rate": 0.05, "num_boost_round": 400, "min_data_in_leaf": 20},
}
FIXED_PARAMS = {"objective": "quantile", "feature_fraction": 0.9, "deterministic": True,
                "force_row_wise": True, "num_threads": 4, "seed": 13, "verbose": -1}


def design(table: pd.DataFrame, family: str) -> pd.DataFrame:
    frame = table.assign(raw_min=raw_min(table), station_code=table.station.map(STATION_CODES))
    return frame[FAMILY_FEATURES[family]].astype(float)


def _train(frame, target, family, config, level):
    params = {**FIXED_PARAMS, **{k: v for k, v in config.items() if k != "num_boost_round"},
              "alpha": level}
    categorical = ["station_code"] if family == "pooled" else []
    data = lgb.Dataset(frame, label=target, categorical_feature=categorical, free_raw_data=False)
    return lgb.train(params, data, num_boost_round=config["num_boost_round"])


@dataclass
class QuantileModel:
    family: str
    config_name: str
    levels: tuple = QUANTILES
    boosters: dict = field(default_factory=dict)  # (station or None, level) -> Booster

    def fit(self, train: pd.DataFrame):
        train = train[train.tmin_c.notna()]
        config = CONFIGS[self.config_name]
        groups = train.groupby("station") if self.family == "per_station" else [(None, train)]
        for station, rows in groups:
            frame = design(rows, self.family)
            for level in self.levels:
                self.boosters[(station, level)] = _train(frame, rows.tmin_c, self.family, config, level)
        return self

    def predict(self, table: pd.DataFrame) -> np.ndarray:
        frame = design(table, self.family)
        out = np.full((len(table), len(self.levels)), np.nan)
        if self.family == "per_station":
            for station in table.station.unique():
                pick = (table.station == station).to_numpy()
                if (station, self.levels[0]) not in self.boosters:
                    continue  # no training data for this station: no forecast
                for j, level in enumerate(self.levels):
                    out[pick, j] = self.boosters[(station, level)].predict(frame[pick])
        else:
            for j, level in enumerate(self.levels):
                out[:, j] = self.boosters[(None, level)].predict(frame)
        return np.sort(out, axis=1)

    def save(self, folder, calibration: Calibration, extra: dict = None):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        files = {}
        for (station, level), booster in self.boosters.items():
            key = f"{level}" if station is None else f"{station}|{level}"
            name = f"q{level:.2f}.txt" if station is None else f"{station}_q{level:.2f}.txt"
            booster.save_model(str(folder / name))
            files[key] = name
        meta = {
            "family": self.family, "config": self.config_name, "quantiles": list(self.levels),
            "features": FAMILY_FEATURES[self.family], "station_codes": STATION_CODES,
            "calibration": calibration.values.round(6).tolist(), "tiers": TIERS,
            "warn_probability": WARN_PROBABILITY, "booster_files": files,
            "lightgbm_version": lgb.__version__, **(extra or {}),
        }
        (folder / "model_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


def pinball(observed: np.ndarray, quantile_values: np.ndarray, levels=QUANTILES) -> float:
    """Mean pinball (quantile) loss over all levels and rows; lower is better."""
    levels = np.asarray(levels)
    diff = observed[:, None] - quantile_values
    return float(np.mean(np.maximum(levels * diff, (levels - 1) * diff)))

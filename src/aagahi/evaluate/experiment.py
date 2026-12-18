"""Model selection, calibration and out-of-sample predictions for each evaluation scheme.

Rule: everything chosen or fitted (family, configuration, calibration, baseline offsets) comes
from the training rows of a fold. The test rows are only predicted.
"""

import time

import numpy as np
import pandas as pd
from tqdm import tqdm

from aagahi.config import QUANTILES, TIERS
from aagahi.evaluate import splits
from aagahi.model.baselines import BiasCorrected, climatology, raw_min
from aagahi.model.quantile import CONFIGS, QuantileModel, pinball
from aagahi.model.serve import Calibration, calibrated, cdf

THRESHOLDS = list(TIERS.values())


def _inner_oof(train: pd.DataFrame, family: str, config: str) -> np.ndarray:
    """Out-of-fold predictions on `train`, leaving out one training winter at a time."""
    outer = splits.Fold("train", train.index, pd.Index([]))
    oof = np.full((len(train), len(QUANTILES)), np.nan)
    position = pd.Series(np.arange(len(train)), index=train.index)
    for inner in splits.tuning_folds(train, outer, by="winter"):
        model = QuantileModel(family, config).fit(train.loc[inner.train])
        oof[position[inner.test].to_numpy()] = model.predict(train.loc[inner.test])
    return oof


def select(train: pd.DataFrame, families, configs=tuple(CONFIGS), scored=None, progress=None):
    """Choose family and configuration by out-of-fold pinball loss on training winters.

    `scored` marks the training rows the choice is judged on (default: deployed stations).
    Returns (family, config, calibration, table of candidate scores).
    """
    scored = train.deployed.to_numpy() if scored is None else np.asarray(scored)
    candidates = {(f, c): _inner_oof(train, f, c) for f in families for c in configs
                  if progress is None or progress.update(1) or True}
    y = train.tmin_c.to_numpy()
    common = scored & ~np.isnan(y) & np.all([~np.isnan(o[:, 0]) for o in candidates.values()], axis=0)
    results = pd.DataFrame([{"family": f, "config": c, "oof_pinball_c": pinball(y[common], o[common])}
                            for (f, c), o in candidates.items()]).sort_values("oof_pinball_c")
    family, config = results.iloc[0][["family", "config"]]
    best = candidates[(family, config)]
    keep = scored & ~np.isnan(y) & ~np.isnan(best[:, 0])
    calibration = Calibration.fit(best[keep], QUANTILES, y[keep])
    return family, config, calibration, results


def _columns(prefix: str, quantile_values: np.ndarray, probabilities: np.ndarray) -> dict:
    out = {f"{prefix}_q{level:.2f}": quantile_values[:, j] for j, level in enumerate(QUANTILES)}
    out.update({f"{prefix}_p_{tier}": probabilities[:, k] for k, tier in enumerate(TIERS)})
    return out


def predict_fold(train, test, family, config, calibration) -> pd.DataFrame:
    """Predictions of the model and every baseline for `test`, fitted on `train` only."""
    model = QuantileModel(family, config).fit(train)
    raw_q = model.predict(test)
    p_cal, q_cal = calibrated(raw_q, QUANTILES, calibration, THRESHOLDS, QUANTILES)
    p_raw = cdf(raw_q, QUANTILES, THRESHOLDS)

    bias = BiasCorrected().fit(train)
    bias_q = bias.predict(test)
    base = raw_min(test).to_numpy()
    raw_point = np.repeat(base[:, None], len(QUANTILES), axis=1)
    raw_p = np.stack([(base <= t).astype(float) for t in THRESHOLDS], axis=1)

    columns = {
        **_columns("model", q_cal, p_cal),
        **_columns("model_uncalibrated", raw_q, p_raw),
        **_columns("bias_corrected", bias_q, cdf(bias_q, QUANTILES, THRESHOLDS)),
        **_columns("raw_jma", raw_point, raw_p),
        **{f"climatology_p_{tier}": climatology(train, test, t) for tier, t in TIERS.items()},
    }
    keep = ["station", "target_date", "winter", "tmin_c", "deployed", "issue_time_utc"]
    return test[keep].assign(raw_min_c=base, family=family, config=config, **columns)


def run_scheme(table, folds, families, scored_fn=None, label="") -> tuple:
    """Run nested selection and prediction for each fold. Returns (predictions, choices)."""
    folds = list(folds)
    predictions, choices = [], []
    n_candidates = len(families) * len(CONFIGS)
    with tqdm(total=len(folds) * n_candidates, desc=f"{label} candidates") as progress:
        for fold in folds:
            started = time.time()
            train, test = table.loc[fold.train], table.loc[fold.test]
            scored = None if scored_fn is None else scored_fn(train)
            family, config, calibration, results = select(train, families, scored=scored,
                                                          progress=progress)
            predictions.append(predict_fold(train, test, family, config, calibration)
                               .assign(fold=fold.name))
            choices.append({"fold": fold.name, "family": family, "config": config,
                            "seconds": round(time.time() - started, 1),
                            "candidates": results.round(4).to_dict("records")})
    return pd.concat(predictions), choices

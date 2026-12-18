"""Scores for one method's predictions on a set of rows."""

import numpy as np
import pandas as pd

from aagahi.config import QUANTILES, TIERS, WARN_PROBABILITY
from aagahi.evaluate.events import tier_scores
from aagahi.model.quantile import pinball

LEVELS = np.asarray(QUANTILES)


def level_index(level: float) -> int:
    return int(np.argmin(np.abs(LEVELS - level)))


def quantiles_of(frame: pd.DataFrame, method: str) -> np.ndarray:
    return frame[[f"{method}_q{level:.2f}" for level in QUANTILES]].to_numpy()


def reliability(probability: np.ndarray, outcome: np.ndarray, bins: int = 10) -> list:
    edges = np.linspace(0, 1, bins + 1)
    which = np.clip(np.digitize(probability, edges[1:-1]), 0, bins - 1)
    rows = []
    for b in range(bins):
        pick = which == b
        if pick.any():
            rows.append({"bin": f"{edges[b]:.1f}-{edges[b + 1]:.1f}", "forecasts": int(pick.sum()),
                         "mean_probability": round(float(probability[pick].mean()), 3),
                         "observed_frequency": round(float(outcome[pick].mean()), 3)})
    return rows


def score(frame: pd.DataFrame, method: str, with_reliability: bool = False) -> dict:
    """`frame` has tmin_c, station, target_date, climatology_p_{tier} and the method's columns."""
    frame = frame[frame.tmin_c.notna() & frame[f"{method}_q0.50"].notna()]
    if frame.empty:
        return {"mornings": 0}
    y = frame.tmin_c.to_numpy()
    q = quantiles_of(frame, method)
    out = {
        "mornings": len(frame),
        "mae_c": round(float(np.abs(y - q[:, level_index(0.5)]).mean()), 3),
        "pinball_c": round(pinball(y, q), 4),
        "coverage_80": round(float(((y >= q[:, level_index(0.1)]) & (y <= q[:, level_index(0.9)])).mean()), 3),
        "coverage_90": round(float(((y >= q[:, level_index(0.05)]) & (y <= q[:, level_index(0.95)])).mean()), 3),
        "tiers": {},
    }
    for tier, threshold in TIERS.items():
        p = frame[f"{method}_p_{tier}"].to_numpy()
        outcome = (y <= threshold).astype(float)
        brier = float(np.mean((p - outcome) ** 2))
        reference = float(np.mean((frame[f"climatology_p_{tier}"].to_numpy() - outcome) ** 2))
        events = tier_scores(frame, pd.Series(p >= WARN_PROBABILITY, index=frame.index), threshold)
        entry = {"brier": round(brier, 4),
                 "brier_skill_vs_climatology": round(1 - brier / reference, 3) if reference > 0 else None,
                 **events}
        if with_reliability:
            entry["reliability"] = reliability(p, outcome)
        out["tiers"][tier] = entry
    return out

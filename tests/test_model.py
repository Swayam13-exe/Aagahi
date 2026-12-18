import numpy as np
import pandas as pd

from aagahi.config import QUANTILES
from aagahi.evaluate import experiment, splits
from aagahi.model.baselines import BiasCorrected
from aagahi.model.serve import Calibration, calibrated, cdf, inverse_cdf

LEVELS = np.asarray(QUANTILES)
THRESHOLDS = [6.0, 4.0, 2.0]


def random_quantiles(rows=50, seed=0):
    rng = np.random.default_rng(seed)
    centre = rng.normal(5, 3, rows)[:, None]
    return np.sort(centre + rng.normal(0, 1.5, (rows, len(LEVELS))), axis=1)


def test_tier_probabilities_fall_as_the_threshold_falls():
    q = random_quantiles()
    rng = np.random.default_rng(1)
    calibration = Calibration.fit(q, LEVELS, q[:, 5] + rng.normal(0, 2.5, len(q)))
    for cal in (calibration, Calibration.identity()):
        p, temps = calibrated(q, LEVELS, cal, THRESHOLDS, LEVELS)
        assert (p[:, 0] >= p[:, 1]).all() and (p[:, 1] >= p[:, 2]).all()
        assert ((p >= 0) & (p <= 1)).all()
        assert (np.diff(temps, axis=1) >= 0).all()


def test_cdf_and_inverse_cdf_agree():
    q = random_quantiles(5)
    probabilities = cdf(q, LEVELS, [3.0])[:, 0]
    back = inverse_cdf(q, LEVELS, probabilities[:, None])[:, 0]
    inside = (probabilities > 0) & (probabilities < 1)
    assert np.allclose(back[inside], 3.0, atol=1e-4)


def test_identity_calibration_changes_nothing():
    q = random_quantiles(10)
    p, _ = calibrated(q, LEVELS, Calibration.identity(), THRESHOLDS, LEVELS)
    assert np.allclose(p, cdf(q, LEVELS, THRESHOLDS))


def synthetic_table():
    rng = np.random.default_rng(3)
    rows = []
    for station in ["churu", "bikaner", "naliya"]:
        for winter in ["2019-20", "2020-21", "2021-22", "2022-23"]:
            start = pd.Timestamp(f"{winter[:4]}-12-01")
            for day in range(20):
                raw = rng.normal(6, 3)
                rows.append({"station": station, "winter": winter, "deployed": station != "naliya",
                             "target_date": start + pd.Timedelta(days=day),
                             "issue_time_utc": start, "d1_temp_night": raw + 1, "d1_temp_dawn": raw,
                             "tmin_c": raw - 2 + rng.normal(0, 1)})
    return pd.DataFrame(rows)


class RecordingModel:
    seen = []

    def __init__(self, family, config):
        pass

    def fit(self, train):
        RecordingModel.seen.append(set(train.winter))
        return self

    def predict(self, table):
        base = table[["d1_temp_night", "d1_temp_dawn"]].min(axis=1).to_numpy()[:, None]
        return base + np.linspace(-3, 3, len(QUANTILES))


def test_no_model_selection_or_fit_ever_sees_the_test_winter(monkeypatch):
    monkeypatch.setattr(experiment, "QuantileModel", RecordingModel)
    table = synthetic_table()
    for fold in splits.leave_one_winter_out(table):
        RecordingModel.seen = []
        experiment.run_scheme(table, [fold], ["pooled", "per_station"], label="test")
        test_winter = set(table.loc[fold.test].winter)
        assert RecordingModel.seen
        assert all(not (winters & test_winter) for winters in RecordingModel.seen)


def test_bias_correction_uses_training_rows_only():
    table = synthetic_table()
    train, test = table[table.winter != "2022-23"], table[table.winter == "2022-23"].copy()
    before = BiasCorrected().fit(train).predict(test)
    test["tmin_c"] = -50.0  # the test targets must not matter
    assert np.array_equal(before, BiasCorrected().fit(train).predict(test))

"""The serve-time feature builder must give exactly the rows the model was trained on.

Builds features through aagahi.live (stdlib + numpy path) from the cached raw API responses and
compares them with data/processed/features.parquet. Deployment is gated on this test.
"""

import json
from datetime import date, timedelta

import pandas as pd
import pytest

from aagahi.config import PROCESSED_DIR
from aagahi.features.build import forecast_feature_names
from aagahi.live.features import MissingInputs, build_row
from serve_fixtures import all_payloads

TABLE = PROCESSED_DIR / "features.parquet"
pytestmark = pytest.mark.skipif(not TABLE.exists(), reason="features.parquet not built")


@pytest.fixture(scope="module")
def payloads():
    return all_payloads()


@pytest.fixture(scope="module")
def sample():
    table = pd.read_parquet(TABLE)
    complete = table[table[forecast_feature_names()].notna().all(axis=1) & table.obs_tmin_recent.notna()]
    rows = []
    for _, group in complete.groupby("station"):
        rows.append(group.iloc[::max(1, len(group) // 12)])
    return pd.concat(rows)


def test_at_least_thirty_station_days(sample):
    assert len(sample) >= 30 and sample.station.nunique() >= 6


def test_serve_path_equals_training_rows(payloads, sample):
    worst = 0.0
    for row in sample.itertuples():
        runs, era5 = payloads[row.station]
        built = build_row(row.station, row.target_date.date(), runs, era5)
        expected = {name: getattr(row, name) for name in forecast_feature_names()}
        expected.update(obs_tmin_recent=row.obs_tmin_recent, doy_sin=row.doy_sin, doy_cos=row.doy_cos,
                        raw_min=min(row.d1_temp_night, row.d1_temp_dawn))
        for name, value in expected.items():
            worst = max(worst, abs(built[name] - value))
            assert built[name] == pytest.approx(value, abs=1e-6), (row.station, row.target_date, name)
        assert len(expected) == 40  # 36 forecast + obs_tmin_recent + doy_sin + doy_cos + raw_min
    assert worst < 1e-6


def test_missing_input_raises_instead_of_filling(payloads):
    runs, era5 = payloads["churu"]
    broken = json.loads(json.dumps(runs))
    index = broken["hourly"]["time"].index("2024-12-09T12:00")
    broken["hourly"]["temperature_2m_previous_day1"][index] = None
    with pytest.raises(MissingInputs):
        build_row("churu", date(2024, 12, 10), broken, era5)


def test_too_few_era5_days_raises(payloads):
    runs, era5 = payloads["churu"]
    thin = json.loads(json.dumps(era5))
    for i, t in enumerate(thin["daily"]["time"]):
        if date(2024, 11, 27) <= date.fromisoformat(t) <= date(2024, 12, 1):
            thin["daily"]["temperature_2m_min"][i] = None
    with pytest.raises(MissingInputs):
        build_row("churu", date(2024, 12, 10), runs, thin)


def test_row_has_every_model_feature(payloads):
    meta = json.loads((PROCESSED_DIR.parents[1] / "data" / "artifacts" / "model" / "model_meta.json").read_text())
    runs, era5 = payloads["churu"]
    row = build_row("churu", date(2024, 12, 10), runs, era5)
    missing = [f for f in meta["features"] if f != "station_code" and f not in row]
    assert not missing

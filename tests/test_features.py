"""Leakage tests on made-up data: no network or downloads needed."""

import pandas as pd
import pytest

from aagahi.config import LEADS, VARIABLES
from aagahi.features import build
from aagahi.features.build import build_features, complete_rows

TARGET = pd.DatetimeIndex(["2025-01-15"])
ISSUE_UTC = pd.Timestamp("2025-01-14 12:30")  # 6 PM IST the evening before
USED_HOURS = pd.DatetimeIndex(["2025-01-14 12:00", "2025-01-14 18:00", "2025-01-15 00:00"])


def make_inputs():
    hours = pd.date_range("2025-01-01", "2025-01-20", freq="h")
    columns = [f"{v}_previous_day{lead}" for v in VARIABLES for lead in LEADS]
    forecast = pd.DataFrame({c: range(len(hours)) for c in columns}, index=hours, dtype=float)
    days = pd.date_range("2024-12-01", "2025-01-20")
    tmin = pd.Series(range(len(days)), index=days, dtype=float)
    return forecast, tmin


def features_only(table):
    return table.drop(columns="tmin_c")


def test_issue_time_is_6pm_ist_the_evening_before():
    assert build.issue_time_utc(TARGET)[0] == ISSUE_UTC


def test_feature_values_come_from_the_named_hours():
    forecast, tmin = make_inputs()
    row = build_features(forecast, tmin, TARGET).iloc[0]
    for label, hour in zip(["eve", "night", "dawn"], USED_HOURS):
        assert row[f"d1_temp_{label}"] == forecast.loc[hour, "temperature_2m_previous_day1"]
    assert row["tmin_c"] == tmin.loc["2025-01-15"]


def test_other_forecast_hours_cannot_change_features():
    forecast, tmin = make_inputs()
    before = build_features(forecast, tmin, TARGET)
    forecast.loc[~forecast.index.isin(USED_HOURS)] = -999.0
    pd.testing.assert_frame_equal(before, build_features(forecast, tmin, TARGET))


def test_observations_newer_than_the_lag_cannot_change_features():
    forecast, tmin = make_inputs()
    before = features_only(build_features(forecast, tmin, TARGET))
    tmin.loc[tmin.index > TARGET[0] - pd.Timedelta(days=7)] = -999.0
    pd.testing.assert_frame_equal(before, features_only(build_features(forecast, tmin, TARGET)))


def test_recent_observation_window():
    forecast, tmin = make_inputs()
    row = build_features(forecast, tmin, TARGET).iloc[0]
    assert row["obs_tmin_recent"] == tmin.loc["2025-01-02":"2025-01-08"].mean()


def test_a_forecast_hour_from_a_later_run_is_rejected(monkeypatch):
    monkeypatch.setattr(build, "FEATURE_HOURS", {"afternoon": 36})  # 12 UTC on the target day
    with pytest.raises(ValueError, match="look-ahead"):
        build.check_no_lookahead(TARGET)


def test_missing_hour_marks_row_incomplete():
    forecast, tmin = make_inputs()
    forecast.loc[USED_HOURS[1], "cloud_cover_previous_day2"] = None
    assert not complete_rows(build_features(forecast, tmin, TARGET)).iloc[0]


def test_winter_label_spans_new_year():
    forecast, tmin = make_inputs()
    table = build_features(forecast, tmin, pd.DatetimeIndex(["2024-12-31", "2025-01-01"]))
    assert list(table.winter) == ["2024-25", "2024-25"]

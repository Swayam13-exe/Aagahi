"""The station target must be the dawn minimum of its own date, and must never leak into features."""

import pandas as pd

from aagahi.config import LEADS, VARIABLES
from aagahi.data.stations import dawn_minima, gaps
from aagahi.features.build import build_features, issue_time_utc


def reports(*rows):
    """Rows of (UTC time, air temperature field, KA1 field)."""
    return pd.DataFrame(rows, columns=["DATE", "TMP", "KA1"])


def test_minimum_is_taken_from_the_0830_ist_report_of_the_same_date():
    table = dawn_minima(reports(
        ("2019-01-06T03:00:00", "+0094,1", "240,N,+0090,1"),
        ("2019-01-06T21:00:00", "+0074,1", None),  # 02:30 IST on the 7th: the next night
        ("2019-01-07T03:00:00", "+0080,1", "240,N,+0055,1"),
    ))
    assert table.tmin_c["2019-01-06"] == 9.0  # not the 7.4 read later that UTC day
    assert table.tmin_c["2019-01-07"] == 5.5


def test_reports_at_other_hours_and_maximum_groups_are_ignored():
    table = dawn_minima(reports(
        ("2019-01-05T12:00:00", "+0210,1", "240,N,+0010,1"),
        ("2019-01-05T03:00:00", "+0084,1", "240,M,+0218,1"),
    ))
    assert table.empty


def test_twenty_four_hour_value_is_preferred_over_twelve():
    frame = reports(("2019-01-05T03:00:00", "+0084,1", "120,N,+0080,1"))
    frame["KA2"] = "240,N,+0070,1"
    assert dawn_minima(frame).tmin_c.iloc[0] == 7.0
    assert dawn_minima(frame.drop(columns="KA2")).tmin_c.iloc[0] == 8.0


def test_bad_values_are_dropped_with_a_reason():
    table = dawn_minima(reports(
        ("2019-01-01T03:00:00", "+0100,1", "240,N,+0050,3"),  # NOAA marks it erroneous
        ("2019-01-02T03:00:00", "+0100,1", "240,N,-0400,1"),  # -40 C
        ("2019-01-03T03:00:00", "+0060,1", "240,N,+0090,1"),  # "minimum" above current air
        ("2019-01-04T03:00:00", "+0100,1", "240,N,+9999,9"),  # missing
    ))
    assert list(table.flag) == ["noaa_quality", "impossible_value", "above_current_temperature"]
    assert table.tmin_c.isna().all()


def test_target_values_never_appear_in_features():
    hours = pd.date_range("2025-01-01", "2025-01-20", freq="h")
    forecast = pd.DataFrame(
        {f"{v}_previous_day{lead}": range(len(hours)) for v in VARIABLES for lead in LEADS},
        index=hours, dtype=float)
    days = pd.date_range("2024-12-01", "2025-01-20")
    target, observed = pd.Series(5.0, index=days), pd.Series(12.0, index=days)
    dates = pd.DatetimeIndex(["2025-01-15"])
    before = build_features(forecast, target, dates, observed=observed)
    after = build_features(forecast, target * -100, dates, observed=observed)
    pd.testing.assert_frame_equal(before.drop(columns="tmin_c"), after.drop(columns="tmin_c"))
    assert before.obs_tmin_recent.iloc[0] == 12.0


def test_forecast_is_issued_the_evening_before_the_target_report():
    target = pd.DatetimeIndex(["2025-01-15"])
    report = target[0] + pd.Timedelta(hours=3)  # 08:30 IST on the target date
    assert report - issue_time_utc(target)[0] == pd.Timedelta(hours=14, minutes=30)


def test_long_gaps_are_listed_and_do_not_run_across_summers():
    dates = pd.DatetimeIndex([*pd.date_range("2019-02-20", "2019-02-28"),
                              *pd.date_range("2019-11-01", "2019-11-10")])
    values = pd.Series(1.0, index=dates).drop(dates[2:13])  # 7 days of Feb, 4 of Nov
    assert [run[2] for run in gaps(values, dates)] == [7]

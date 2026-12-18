import itertools

import pandas as pd

from aagahi.evaluate import splits
from aagahi.evaluate.events import count_events, spells, tier_scores

STATIONS = ["churu", "bikaner", "deesa", "naliya"]
WINTERS = ["2022-23", "2023-24", "2024-25"]


def make_table():
    rows = [{"station": s, "winter": w} for s, w in itertools.product(STATIONS, WINTERS)]
    return pd.DataFrame(rows)


def test_held_out_winter_and_station_never_reach_training():
    table = make_table()
    for fold in splits.leave_one_winter_out(table):
        assert not set(table.loc[fold.train].winter) & set(table.loc[fold.test].winter)
    for fold in splits.leave_one_station_out(table):
        assert not set(table.loc[fold.train].station) & set(table.loc[fold.test].station)
    for fold in splits.station_and_winter_out(table):
        train, test = table.loc[fold.train], table.loc[fold.test]
        assert not set(train.winter) & set(test.winter)
        assert not set(train.station) & set(test.station)


def test_tuning_never_sees_the_test_fold():
    table = make_table()
    for scheme in (splits.leave_one_winter_out, splits.leave_one_station_out):
        for fold, by in itertools.product(scheme(table), ["winter", "station"]):
            for inner in splits.tuning_folds(table, fold, by=by):
                assert not inner.train.intersection(fold.test).size
                assert not inner.test.intersection(fold.test).size


def test_excluded_stations_leave_both_sides():
    table = make_table()
    for fold in splits.leave_one_winter_out(table, exclude=("churu", "bikaner")):
        used = table.loc[fold.train.union(fold.test)].station
        assert not set(used) & {"churu", "bikaner"}


def cold_table():
    days = pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-03", "2025-01-05"])
    return pd.DataFrame({
        "station": ["churu"] * 4 + ["naliya"] * 4,
        "target_date": list(days) * 2,
        "tmin_c": [3.0, 3.0, 9.0, 3.0, 9.0, 3.0, 9.0, 9.0],
    })


def test_spells_need_consecutive_days():
    assert [run[2] for run in spells(["2025-01-01", "2025-01-02", "2025-01-05"])] == [2, 1]


def test_spells_are_counted_per_station_and_regionally():
    assert count_events(cold_table(), 4) == {"mornings": 4, "station_spells": 3, "regional_episodes": 2}


def test_a_spell_is_caught_if_any_of_its_mornings_was_warned():
    table = cold_table()
    warned = pd.Series([False, True, True, False, False, False, False, False])
    score = tier_scores(table, warned, 4)
    assert (score["hits"], score["misses"], score["false_alarm_mornings"]) == (1, 3, 1)
    assert (score["spells"], score["spells_caught"], score["spells_missed"]) == (3, 1, 2)
    # Churu was warned on 2 and 3 January: one run, and it includes a cold morning.
    assert score["false_alarm_spells"] == 0


def test_a_warned_run_with_no_cold_morning_is_one_false_alarm_spell():
    table = cold_table()
    warned = pd.Series([False, False, True, False, True, False, True, True])
    # Churu 3 Jan (warm). Naliya 1 Jan, then 3 and 5 Jan joined across the unobserved 4th.
    assert tier_scores(table, warned, 4)["false_alarm_spells"] == 3


def test_a_missing_morning_does_not_split_a_spell():
    observed = pd.to_datetime(["2025-01-01", "2025-01-03", "2025-01-04"])
    assert [run[2] for run in spells(observed, observed)] == [3]
    assert [run[2] for run in spells(["2025-01-01", "2025-01-03"],
                                     ["2025-01-01", "2025-01-02", "2025-01-03"])] == [1, 1]

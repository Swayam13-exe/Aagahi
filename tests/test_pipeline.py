"""The nightly pipeline with fake AWS and cached Open-Meteo responses: no network, no AWS."""

import json
import re
from datetime import datetime, timezone

import pytest
from serve_fixtures import FakePolly, FakeS3, FakeSns, FakeTable, all_payloads, fake_fetch

from aagahi.config import PROCESSED_DIR, ROOT
from aagahi.live.advisory import LANGUAGES, load_templates
from aagahi.live.pipeline import Deps, deployed_stations, run
from aagahi.model.serve import SavedModel

ARTIFACTS = ROOT / "data" / "artifacts"
pytestmark = pytest.mark.skipif(not (PROCESSED_DIR / "features.parquet").exists(), reason="no cached raw data")
# 12:30 UTC on 9 Dec 2024 is 18:00 IST: the forecast for the morning of 10 Dec 2024.
NOW = datetime(2024, 12, 9, 12, 30, tzinfo=timezone.utc)
ORDER = list(deployed_stations())


@pytest.fixture(scope="module")
def payloads():
    return all_payloads()


def make_deps(payloads, fail_fetch=False, polly_fail=False, table=None):
    return Deps(
        table=table or FakeTable(), model=SavedModel(ARTIFACTS / "model"),
        grid=json.loads((ARTIFACTS / "model" / "grid.json").read_text()),
        evidence=json.loads((ARTIFACTS / "evidence_labels.json").read_text(encoding="utf-8")),
        templates=load_templates(ROOT / "data" / "advisories"),
        fetch=fake_fetch(payloads, ORDER, NOW.date(), fail=fail_fetch),
        polly=FakePolly(fail=polly_fail), s3=FakeS3(), sns=FakeSns(), audio_bucket="b", topic_arn="arn")


def test_writes_one_complete_item_per_station(payloads):
    deps = make_deps(payloads)
    result = run(deps, now=NOW)
    assert result["failed"] == 0 and result["target_date"] == "2024-12-10"
    assert len(deps.table.items) == 6
    for (station, date), item in deps.table.items.items():
        assert date == "2024-12-10" and item["status"] == "ok"
        low, high = item["interval_80_c"]
        assert low <= item["median_c"] <= high
        probs = item["probabilities"]
        assert probs["frost_likely"] <= probs["frost_possible"] <= probs["watch"]
        assert set(item["advisory"]) == {"en", "hi", "gu"} and set(item["audio"]) == {"en", "hi"}
        assert "ground frost" in item["advisory"]["en"].lower()
        assert item["expires_at"] > NOW.timestamp()
    assert all(len(v) > 0 for v in deps.s3.objects.values())


def test_alert_only_for_warned_tiers(payloads):
    deps = make_deps(payloads)
    run(deps, now=NOW)
    warned = [i for i in deps.table.items.values() if i["warned_tier"] != "safe"]
    assert len(deps.sns.published) == len(warned)


def test_rerun_does_not_duplicate_or_realert(payloads):
    deps = make_deps(payloads)
    run(deps, now=NOW)
    sent = len(deps.sns.published)
    second = run(deps, now=NOW)
    assert all(s["result"] == "already_issued" for s in second["stations"].values())
    assert len(deps.sns.published) == sent


def test_fetch_failure_marks_stale_and_invents_nothing(payloads):
    table = FakeTable()
    ok = make_deps(payloads, table=table)
    run(ok, now=NOW)
    before = {k: dict(v) for k, v in table.items.items()}
    later = datetime(2024, 12, 10, 12, 30, tzinfo=timezone.utc)
    broken = make_deps(payloads, fail_fetch=True, table=table)
    result = run(broken, now=later)
    assert result["failed"] == 6
    assert set(table.items) == set(before)  # no new item for 11 Dec
    for key, item in table.items.items():
        assert item["status"] == "stale" and "unreachable" in item["stale_reason"]
        assert item["median_c"] == before[key]["median_c"]  # values untouched


def test_missing_input_fails_only_that_station(payloads):
    broken = {k: (json.loads(json.dumps(v[0])), v[1]) for k, v in payloads.items()}
    index = broken["churu"][0]["hourly"]["time"].index("2024-12-09T18:00")
    broken["churu"][0]["hourly"]["pressure_msl_previous_day2"][index] = None
    deps = make_deps(broken)
    result = run(deps, now=NOW)
    assert result["stations"]["churu"]["result"] == "failed"
    assert result["failed"] == 1 and len(deps.table.items) == 5


def test_changed_grid_cell_is_refused(payloads):
    moved = {k: (dict(v[0], latitude=v[0]["latitude"] + 0.5), v[1]) for k, v in payloads.items()}
    deps = make_deps(moved)
    assert run(deps, now=NOW)["failed"] == 6 and not deps.table.items


def test_polly_outage_does_not_block_the_forecast(payloads):
    deps = make_deps(payloads, polly_fail=True)
    assert run(deps, now=NOW)["failed"] == 0
    assert all(i["audio_status"] == "unavailable" for i in deps.table.items.values())


def test_templates_keep_every_placeholder_in_every_language():
    templates = load_templates(ROOT / "data" / "advisories")
    fields = lambda text: sorted(re.findall(r"\{(\w+)\}", text))  # noqa: E731

    def walk(node, path=()):
        if isinstance(node, str):
            yield path, fields(node)
        elif isinstance(node, dict):
            for key, value in node.items():
                if not key.startswith("_"):
                    yield from walk(value, path + (key,))

    english = dict(walk(templates["en"]))
    for lang in LANGUAGES:
        assert dict(walk(templates[lang])) == english, lang


def test_no_template_gives_unsourced_irrigation_advice():
    """Advice follows docs/SOURCES.md only; it has no source for irrigation."""
    for lang in LANGUAGES:
        text = (ROOT / "data" / "advisories" / f"templates_{lang}.json").read_text(encoding="utf-8").lower()
        for word in ("irrigat", "सिंचाई", "સિંચાઈ"):
            assert word not in text, (lang, word)

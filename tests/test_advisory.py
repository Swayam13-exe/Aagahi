"""The displayed percentage never contradicts the 30% warning trigger, in text, audio script and alert."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from aagahi.config import ROOT, WARN_PROBABILITY
from aagahi.live.advisory import LANGUAGES, compose, display_percent, load_templates

CASES = [0.296, 0.2999, 0.30, 0.304, 0.2951, 0.3049, 0.294, 0.7066, 0.0, 1.0, 0.285, 0.125, 0.995, 0.9999]


def test_boundary_values():
    assert display_percent(0.296) == 29      # would round to 30, but no warning at this level
    assert display_percent(0.2999) == 29
    assert display_percent(0.30) == 30
    assert display_percent(0.304) == 30
    assert display_percent(0.2951) == 29
    assert display_percent(0.3049) == 30
    assert display_percent(0.7066) == 71     # otherwise normal rounding
    assert display_percent(0.0) == 0 and display_percent(1.0) == 100


def test_rule_uses_the_warning_constant():
    assert WARN_PROBABILITY == 0.30
    just_below = WARN_PROBABILITY - 1e-9
    assert display_percent(just_below) == 29 and display_percent(WARN_PROBABILITY) == 30
    # never contradicts the decision made with the same constant
    for p in CASES:
        assert (display_percent(p) >= 30) == (p >= WARN_PROBABILITY), p


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_matches_the_javascript_formatter():
    lib = (ROOT / "web" / "assets" / "lib.js").as_posix()
    out = subprocess.run(["node", "-e", f"const L=require({json.dumps(lib)});console.log(JSON.stringify({json.dumps(CASES)}.map(L.pct)))"],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [display_percent(p) for p in CASES]


EVIDENCE = {"label": "tested", "winters_with_spells": 9, "spells": 93, "spells_caught": 81, "false_alarm_spells": 14}
FORECAST = {"median_c": 5.4, "interval_80_c": [3.1, 7.9]}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_templates_never_print_30_below_the_trigger(lang):
    templates = load_templates(ROOT / "data" / "advisories")
    t = templates[lang]
    for p, shown in [(0.296, "29%"), (0.2999, "29%"), (0.30, "30%"), (0.304, "30%")]:
        for tier in ("watch", "frost_possible", "frost_likely"):
            out = compose(t, "churu", ["mustard"], tier, FORECAST, EVIDENCE, 6.0, p, "20/12/2026")
            for key in ("text", "spoken"):
                assert shown in out[key], (lang, tier, p, key)
                if p < WARN_PROBABILITY:
                    assert "30%" not in out[key], (lang, tier, p, key)


def test_alert_email_uses_the_same_rule():
    from types import SimpleNamespace
    from aagahi.live.pipeline import alert
    sent = []
    deps = SimpleNamespace(templates=load_templates(ROOT / "data" / "advisories"), topic_arn="arn:test",
                           sns=SimpleNamespace(publish=lambda **kw: sent.append(kw)))
    item = {"warned_tier": "frost_possible", "warned_tier_name": "Frost possible", "forecast_date": "2026-12-20",
            "median_c": 3.5, "interval_80_c": [0.2, 5.7], "probabilities": {"frost_possible": 0.2999}, "advisory": {"en": "text"}}
    alert(deps, "churu", item)
    assert "chance of this tier: 29%" in sent[0]["Message"] and "30%" not in sent[0]["Message"]

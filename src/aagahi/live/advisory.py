"""Deterministic advisory text from fixed templates. No language model is involved.

Templates live in data/advisories/templates_{en,hi,gu}.json. Numbers are inserted at runtime.
"""

import hashlib
import json
import math
from pathlib import Path

from aagahi.config import WARN_PROBABILITY

LANGUAGES = ("en", "hi", "gu")
SEVERITY = ("watch", "frost_possible", "frost_likely")  # least to most severe


def display_percent(probability: float) -> int:
    """A probability as a whole-number percentage that never contradicts the warning decision.

    Below the warning probability (0.30) the number is at most 29; at or above it, at least 30;
    otherwise it rounds half up. Same rule as `pct` in web/assets/lib.js. Only displayed text
    uses it: the stored probability and the tier decision are not changed.
    """
    rounded = math.floor(100 * float(probability) + 0.5)
    if probability < WARN_PROBABILITY:
        return min(rounded, round(100 * WARN_PROBABILITY) - 1)
    return max(rounded, round(100 * WARN_PROBABILITY))


def load_templates(folder) -> dict:
    folder = Path(folder)
    return {lang: json.loads((folder / f"templates_{lang}.json").read_text(encoding="utf-8"))
            for lang in LANGUAGES}


def warned_tier(warned: list) -> str:
    """Most severe warned tier, or 'safe' if none reached the trigger."""
    picked = [t for t in SEVERITY if t in warned]
    return picked[-1] if picked else "safe"


def compose(template: dict, station: str, crops, tier: str, forecast: dict, evidence: dict,
            threshold: float, probability: float, date_text: str) -> dict:
    """Return {'text': full advisory, 'spoken': text for audio} in one language."""
    values = {
        "station": template["stations"][station],
        "crops": template["join"].join(template["crops"][c] for c in crops),
        "date": date_text, "median": f"{forecast['median_c']:.1f}",
        "low": f"{forecast['interval_80_c'][0]:.1f}", "high": f"{forecast['interval_80_c'][1]:.1f}",
        "threshold": f"{threshold:g}", "pct": f"{display_percent(probability)}",
    }
    headline = template["headline"][tier].format(**values)
    numbers = template["numbers"].format(**values)
    body = template["body"][tier]
    caveat = template["caveat"]
    label = evidence["label"]
    note = template["evidence"][label].format(
        label=template["label_names"][label], winters=evidence["winters_with_spells"],
        spells=evidence["spells"], caught=evidence["spells_caught"],
        false_alarms=evidence["false_alarm_spells"])
    text = " ".join([headline, numbers, body, caveat, note])
    # Safe nights have a number-free spoken text, so its audio is generated once and reused.
    spoken = " ".join([headline, body, caveat]) if tier == "safe" else " ".join([headline, numbers, body, caveat])
    return {"text": text, "spoken": spoken}


def audio_key(language: str, voice: str, text: str) -> str:
    digest = hashlib.sha256(f"{language}|{voice}|{text}".encode("utf-8")).hexdigest()
    return f"audio/{digest}.mp3"

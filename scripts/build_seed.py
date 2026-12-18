"""Build web/assets/seed.json: a saved snapshot the app falls back to when the API cannot be reached.

It is fetched from the live API (no number is invented) and marked as sample data. The app always shows
a "Sample data, not live" banner when it uses it. Run after a deploy, then redeploy to ship the file.

    python scripts/build_seed.py [--api https://...]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from tqdm import tqdm

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "assets" / "seed.json"
STATIONS = ["churu", "bikaner", "jaisalmer", "jodhpur", "barmer", "deesa"]
METHODS = ["model", "bias_corrected", "raw_jma"]
TIERS = ["watch", "frost_possible", "frost_likely"]
KEEP_BLOCK = ["mae_c", "pinball_c", "coverage_80"]
KEEP_TIER = ["brier", "spells", "spells_caught", "false_alarm_spells", "winters_with_spells"]


def get(base: str, path: str):
    with urllib.request.urlopen(urllib.request.Request(base + path, headers={"user-agent": "aagahi-seed-builder"}), timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def trim_block(block: dict) -> dict:
    out = {}
    for m in METHODS:
        src = block[m]
        out[m] = {k: src[k] for k in KEEP_BLOCK if k in src}
        out[m]["tiers"] = {t: {k: src["tiers"][t][k] for k in KEEP_TIER if k in src["tiers"][t]} for t in TIERS}
    return out


def trim_metrics(metrics: dict) -> dict:
    primary = {}
    for ev in ("leave_one_winter_out", "final_test"):
        primary[ev] = {s: trim_block(metrics["primary"][ev][s]) for s in ("all_deployed", "without_churu_bikaner")}
    primary["final_test"]["test_winters"] = metrics["primary"]["final_test"].get("test_winters", [])
    return {"warn_probability": metrics["warn_probability"], "primary": primary,
            "tradeoff_descriptive": metrics["tradeoff_descriptive"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default=json.loads((ROOT / "web" / "config.json").read_text(encoding="utf-8"))["apiBaseUrl"])
    base = ap.parse_args().api.rstrip("/")
    seed = {"sample": True, "note": "Sample data, not live. A saved snapshot of the API used only when the API cannot be reached.",
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "forecasts": {}}
    try:
        for s in tqdm(STATIONS, desc="forecasts"):
            seed["forecasts"][s] = get(base, f"/forecast/{s}")
        seed["locations"] = get(base, "/locations")
        seed["replay"] = get(base, "/replay")
        seed["metrics"] = trim_metrics(get(base, "/metrics"))
        seed["health"] = get(base, "/health")
    except (urllib.error.URLError, KeyError) as e:
        print(f"cannot build the seed: {e}", file=sys.stderr)
        return 1
    for s, item in seed["forecasts"].items():
        if item.get("status") != "ok" or item.get("freshness") != "current":
            print(f"warning: {s} is not a current forecast; the seed would show it as {item.get('freshness')}", file=sys.stderr)
    text = json.dumps(seed, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(text.encode('utf-8')):,} bytes, forecasts for {', '.join(seed['forecasts'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

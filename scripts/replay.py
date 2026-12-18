"""Backtest replay of real held-out cold nights -> data/artifacts/replay.json.

The nights are chosen by the fixed rule below, written before any model predictions existed.
Step 1 picks the nights from observations only and logs them; step 2 attaches predictions.
Outcomes are reported exactly as they came out.

Rule:
- Churu, 14, 17 and 28 January 2023 (leave-one-winter-out fold with 2022-23 held out):
  the onset and coldest morning of the 14-18 January spell, and the coldest morning of the
  26-28 January spell.
- The coldest observed morning at Churu, Bikaner and Jaisalmer in each final-test winter
  (2023-24, 2024-25).
- The final-test forecast with the highest Frost possible probability whose morning was
  not at or below 4 C (the worst false alarm). This one is chosen from predictions by design.
"""

import json

import pandas as pd

from aagahi.config import FINAL_TEST_WINTERS, PROCESSED_DIR, ROOT, TIER_NAMES, TIERS

ARTIFACTS = ROOT / "data" / "artifacts"
FIXED = [("churu", "2023-01-14", "onset of the 14-18 Jan 2023 spell"),
         ("churu", "2023-01-17", "coldest morning of the 14-18 Jan 2023 spell"),
         ("churu", "2023-01-28", "coldest morning of the 26-28 Jan 2023 spell")]
COLDEST_AT = ("churu", "bikaner", "jaisalmer")


def select_nights(features: pd.DataFrame) -> list:
    """Step 1: observations only."""
    nights = [{"station": s, "target_date": d, "why": why, "evaluation": "lowo"} for s, d, why in FIXED]
    observed = features[features.tmin_c.notna()]
    for winter in FINAL_TEST_WINTERS:
        for station in COLDEST_AT:
            rows = observed[(observed.station == station) & (observed.winter == winter)]
            if rows.empty:
                continue
            coldest = rows.loc[rows.tmin_c.idxmin()]
            nights.append({"station": station, "target_date": str(coldest.target_date.date()),
                           "why": f"coldest observed morning at {station} in {winter}",
                           "evaluation": "final_test"})
    return nights


def outcome(warned: bool, cold: bool) -> str:
    if cold:
        return "hit" if warned else "miss"
    return "false alarm" if warned else "correct no-warning"


def entry(row, night) -> dict:
    issue = pd.Timestamp(row.issue_time_utc) + pd.Timedelta(hours=5, minutes=30)
    probabilities = {t: round(float(getattr(row, f"model_p_{t}")), 3) for t in TIERS}
    warned = {t: p >= json.loads((ARTIFACTS / "metrics.json").read_text())["warn_probability"]
              for t, p in probabilities.items()}
    return {
        **night,
        "issued_ist": f"{issue:%Y-%m-%d %H:%M}",
        "inputs": {"jma_raw_min_c": round(float(row.raw_min_c), 1)},
        "forecast": {"median_c": round(float(row._asdict()["model_q0.50"]), 1),
                     "interval_80_c": [round(float(row._asdict()["model_q0.10"]), 1),
                                       round(float(row._asdict()["model_q0.90"]), 1)],
                     "probabilities": probabilities,
                     "warned_tiers": [TIER_NAMES[t] for t, w in warned.items() if w]},
        "baselines": {"bias_corrected_median_c": round(float(row._asdict()["bias_corrected_q0.50"]), 1)},
        "observed_min_c": float(row.tmin_c),
        "outcome": {TIER_NAMES[t]: outcome(warned[t], row.tmin_c <= threshold)
                    for t, threshold in TIERS.items()},
    }


def main():
    features = pd.read_parquet(PROCESSED_DIR / "features.parquet")
    nights = select_nights(features)
    print("Nights selected from observations, before predictions are read:")
    for night in nights:
        print(f"  {night['station']:10s} {night['target_date']}  {night['why']}")

    predictions = {name: pd.read_parquet(PROCESSED_DIR / f"predictions_{name}.parquet")
                   for name in ("lowo", "final_test")}
    for frame in predictions.values():
        frame["key"] = frame.station + "|" + frame.target_date.dt.strftime("%Y-%m-%d")
    entries = []
    for night in nights:
        frame = predictions[night["evaluation"]].set_index("key")
        row = frame.loc[f"{night['station']}|{night['target_date']}"]
        entries.append(entry(next(pd.DataFrame([row]).itertuples(index=False)), night))

    final = predictions["final_test"]
    candidates = final[final.deployed & final.tmin_c.notna() & (final.tmin_c > TIERS["frost_possible"])]
    worst = candidates.loc[candidates.model_p_frost_possible.idxmax()]
    night = {"station": worst.station, "target_date": str(worst.target_date.date()),
             "why": "highest Frost possible probability on a morning above 4 C (final test)",
             "evaluation": "final_test"}
    entries.append(entry(next(pd.DataFrame([worst]).itertuples(index=False)), night))

    tally = {}
    for e in entries:
        for tier, result in e["outcome"].items():
            tally.setdefault(tier, {}).setdefault(result, 0)
            tally[tier][result] += 1
    replay = {"rule": __doc__.split("Rule:")[1].strip(), "nights": entries, "outcome_counts": tally}
    (ARTIFACTS / "replay.json").write_text(json.dumps(replay, indent=1), encoding="utf-8")
    for e in entries:
        print(f"{e['station']:10s} {e['target_date']} obs {e['observed_min_c']:5.1f}  "
              f"median {e['forecast']['median_c']:5.1f}  JMA {e['inputs']['jma_raw_min_c']:5.1f}  "
              f"P {e['forecast']['probabilities']}  {e['outcome']}")
    print(json.dumps(tally, indent=1))


if __name__ == "__main__":
    main()

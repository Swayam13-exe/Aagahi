"""Score saved predictions and write the results.

Reads data/processed/predictions_{lowo,final_test,loso}.parquet and data/artifacts/selection.json.
Writes data/artifacts/metrics.json, data/artifacts/evidence_labels.json,
docs/model_results.md and docs/figures/reliability.png.
"""

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from tqdm import tqdm  # noqa: E402

from aagahi.config import (EVIDENCE_MIN_SPELLS, EVIDENCE_MIN_WINTERS, PROCESSED_DIR, ROOT,  # noqa: E402
                           SENSITIVITY_EXCLUDE, STATIONS, TIER_NAMES, TIERS, WARN_PROBABILITY)
from aagahi.evaluate.events import tier_scores  # noqa: E402
from aagahi.evaluate.metrics import score  # noqa: E402

ARTIFACTS = ROOT / "data" / "artifacts"
METHODS = {"model": "Model (calibrated)", "model_uncalibrated": "Model (before calibration)",
           "bias_corrected": "Baseline: bias-corrected JMA", "raw_jma": "Baseline: raw JMA"}
TRIGGERS = (0.10, 0.20, 0.30, 0.50)
DEPLOYED = [k for k, s in STATIONS.items() if s.deployed]


def load(name):
    return pd.read_parquet(PROCESSED_DIR / f"predictions_{name}.parquet")


def scores_by(frame, groups, methods=METHODS, reliability=False):
    return {group: {m: score(rows, m, with_reliability=reliability) for m in methods}
            for group, rows in groups}


def label(spells, winters):
    if spells >= EVIDENCE_MIN_SPELLS and winters >= EVIDENCE_MIN_WINTERS:
        return "tested"
    return "thin" if spells else "untested"


def tradeoff(frame):
    """Spells caught, missed and false-alarm spells at several probability triggers.

    Descriptive only: computed on the same out-of-sample predictions as the headline results,
    and the product trigger stays at WARN_PROBABILITY.
    """
    frame = frame[frame.tmin_c.notna()]
    out = {}
    for tier, threshold in TIERS.items():
        out[tier] = {}
        for method in ("model", "bias_corrected"):
            p = frame[f"{method}_p_{tier}"]
            out[tier][method] = {}
            for trigger in TRIGGERS:
                t = tier_scores(frame, p >= trigger, threshold)
                out[tier][method][f"{trigger:.2f}"] = {
                    "spells": t["spells"], "caught": t["spells_caught"], "missed": t["spells_missed"],
                    "false_alarm_spells": t["false_alarm_spells"]}
    return out


def tradeoff_table(result):
    rows = []
    for tier in TIERS:
        for method in ("model", "bias_corrected"):
            row = {"tier": TIER_NAMES[tier], "method": METHODS[method],
                   "spells": result[tier][method]["0.30"]["spells"]}
            for trigger in TRIGGERS:
                v = result[tier][method][f"{trigger:.2f}"]
                row[f">= {trigger:.0%}"] = f"{v['caught']} / {v['missed']} / {v['false_alarm_spells']}"
            rows.append(row)
    return pd.DataFrame(rows)


def summary_text(t, winters_total=9):
    if not t["spells"]:
        return (f"No {t['name']} cold spell (<= {t['threshold_c']:g} C) in {winters_total} winters of "
                "testing, so this warning has never been checked at this location.")
    return (f"Tested on {t['spells']} cold spell{'s' if t['spells'] != 1 else ''} in "
            f"{t['winters_with_spells']} of {winters_total} winters; caught {t['spells_caught']}; "
            f"{t['false_alarm_spells']} false-alarm spell{'s' if t['false_alarm_spells'] != 1 else ''}.")


def markdown(frame):
    lines = ["| " + " | ".join(map(str, frame.columns)) + " |", "|" + " --- |" * len(frame.columns)]
    for row in frame.astype(object).where(frame.notna(), "-").itertuples(index=False):
        lines.append("| " + " | ".join(map(str, row)) + " |")
    return "\n".join(lines)


def headline(result):
    rows = []
    for method, name in METHODS.items():
        s = result[method]
        row = {"method": name, "mornings": s["mornings"], "MAE (C)": s["mae_c"],
               "pinball (C)": s["pinball_c"], "80% interval coverage": s["coverage_80"],
               "90% interval coverage": s["coverage_90"]}
        for tier in TIERS:
            row[f"Brier {TIER_NAMES[tier]} (BSS)"] = (
                f"{s['tiers'][tier]['brier']} ({s['tiers'][tier]['brier_skill_vs_climatology']})")
        rows.append(row)
    return pd.DataFrame(rows)


def events_table(result, methods=("model", "bias_corrected", "raw_jma")):
    rows = []
    for tier, threshold in TIERS.items():
        for method in methods:
            t = result[method]["tiers"][tier]
            rows.append({"tier": f"{TIER_NAMES[tier]} (<= {threshold:g} C)", "method": METHODS[method],
                         "cold mornings": t["cold_mornings"], "spells": t["spells"],
                         "spells caught": t["spells_caught"], "spells missed": t["spells_missed"],
                         "false-alarm spells": t["false_alarm_spells"],
                         "mornings hit / missed / false alarm":
                             f"{t['hits']} / {t['misses']} / {t['false_alarm_mornings']}"})
    return pd.DataFrame(rows)


def per_station_table(by_station, method="model"):
    rows = []
    for station, result in by_station.items():
        s = result[method]
        if not s["mornings"]:
            continue
        row = {"station": station, "mornings": s["mornings"], "MAE (C)": s["mae_c"],
               "bias-corrected MAE (C)": result["bias_corrected"]["mae_c"],
               "raw JMA MAE (C)": result["raw_jma"]["mae_c"], "80% coverage": s["coverage_80"]}
        for tier in TIERS:
            t = s["tiers"][tier]
            row[f"{TIER_NAMES[tier]}: caught/spells, false-alarm spells"] = (
                f"{t['spells_caught']}/{t['spells']}, {t['false_alarm_spells']}")
        rows.append(row)
    return pd.DataFrame(rows)


def reliability_figure(result, path):
    # Two series (model, bias-corrected): categorical slots 1 and 2 of the reference palette.
    colours = {"model": "#257de0", "bias_corrected": "#f47230"}
    fig, axes = plt.subplots(1, len(TIERS), figsize=(12, 4.2), sharey=True)
    for ax, (tier, threshold) in zip(axes, TIERS.items()):
        ax.plot([0, 1], [0, 1], linestyle=(0, (6, 4)), linewidth=1.5, color="#666666")
        ax.text(0.97, 0.04, "dashed: perfect calibration", color="#666666", fontsize=8, ha="right")
        for method, colour in colours.items():
            bins = result[method]["tiers"][tier]["reliability"]
            x = [b["mean_probability"] for b in bins]
            y = [b["observed_frequency"] for b in bins]
            ax.plot(x, y, color=colour, linewidth=2, marker="o", markersize=7,
                    markeredgecolor="white", markeredgewidth=1.5, label=METHODS[method])
        spells = result["model"]["tiers"][tier]["spells"]
        ax.set_title(f"{TIER_NAMES[tier]} (min <= {threshold:g} C)\n{spells} cold spells",
                     fontsize=10, color="#191919")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_xlabel("Forecast probability", color="#666666")
        ax.grid(color="#e5e5e5", linewidth=0.8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("Observed frequency", color="#666666")
    axes[0].legend(frameon=False, fontsize=8, loc="upper left")
    fig.suptitle("Reliability, leave-one-winter-out, deployed stations (10 probability bins)",
                 fontsize=11, color="#191919")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    selection = json.loads((ARTIFACTS / "selection.json").read_text(encoding="utf-8"))
    lowo, final, loso = load("lowo"), load("final_test"), load("loso")
    lowo_d, final_d = lowo[lowo.deployed], final[final.deployed]
    keep = lambda f: f[~f.station.isin(SENSITIVITY_EXCLUDE)]  # noqa: E731

    metrics = {"warn_probability": WARN_PROBABILITY, "tiers": TIERS, "primary": {}, "secondary": {}}
    with tqdm(total=6, desc="scoring") as bar:
        metrics["primary"]["leave_one_winter_out"] = {
            "all_deployed": scores_by(lowo_d, [("all", lowo_d)], reliability=True)["all"],
            "without_churu_bikaner": scores_by(keep(lowo_d), [("x", keep(lowo_d))])["x"],
            "by_station": scores_by(lowo_d, lowo_d.groupby("station")),
            "by_winter": {w: score(rows, "model") for w, rows in lowo_d.groupby("winter")},
        }
        bar.update(2)
        metrics["primary"]["final_test"] = {
            "test_winters": sorted(final_d.winter.unique()),
            "all_deployed": scores_by(final_d, [("all", final_d)], reliability=True)["all"],
            "without_churu_bikaner": scores_by(keep(final_d), [("x", keep(final_d))])["x"],
            "by_station": scores_by(final_d, final_d.groupby("station")),
        }
        bar.update(2)
        metrics["secondary"]["leave_one_station_out"] = scores_by(loso, loso.groupby("station"))
        bar.update(2)
    metrics["tradeoff_descriptive"] = {
        "note": "Descriptive. Computed on the same out-of-sample predictions as the headline "
                f"results, not a pre-declared claim. The product trigger stays at {WARN_PROBABILITY:.0%}.",
        "triggers": list(TRIGGERS),
        "leave_one_winter_out": tradeoff(lowo_d), "final_test": tradeoff(final_d)}
    metrics["selection"] = {k: v for k, v in selection.items()}

    # Evidence labels: temporal evaluation only, deployed stations.
    lowo_station = metrics["primary"]["leave_one_winter_out"]["by_station"]
    evidence = {
        "source": "leave-one-winter-out over 2016-17 to 2024-25 (primary, temporal)",
        "note": "A 'tested' label means enough cold spells to judge the warning, not that the warning "
                "works. Always show `summary` next to the label.",
        "rule": f"tested: >= {EVIDENCE_MIN_SPELLS} distinct cold spells over >= "
                f"{EVIDENCE_MIN_WINTERS} winters; thin: at least 1 spell; untested: none",
        "warn_probability": WARN_PROBABILITY, "stations": {}}
    for station in DEPLOYED:
        tiers = {}
        for tier, threshold in TIERS.items():
            t = lowo_station[station]["model"]["tiers"][tier]
            tiers[tier] = {"name": TIER_NAMES[tier], "threshold_c": threshold,
                           "label": label(t["spells"], t["winters_with_spells"]),
                           "spells": t["spells"], "winters_with_spells": t["winters_with_spells"],
                           "cold_mornings": t["cold_mornings"], "spells_caught": t["spells_caught"],
                           "spells_missed": t["spells_missed"],
                           "false_alarm_spells": t["false_alarm_spells"]}
            tiers[tier]["summary"] = summary_text(tiers[tier])
        evidence["stations"][station] = {"crops": list(STATIONS[station].crops),
                                         "mornings_tested": lowo_station[station]["model"]["mornings"],
                                         "tiers": tiers}

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS / "metrics.json").write_text(json.dumps(metrics, indent=1, default=str), encoding="utf-8")
    (ARTIFACTS / "evidence_labels.json").write_text(json.dumps(evidence, indent=1), encoding="utf-8")
    reliability_figure(metrics["primary"]["leave_one_winter_out"]["all_deployed"],
                       ROOT / "docs" / "figures" / "reliability.png")

    p_lowo = metrics["primary"]["leave_one_winter_out"]
    p_final = metrics["primary"]["final_test"]
    evidence_rows = [{"station": s, "crops": ", ".join(e["crops"]),
                      **{TIER_NAMES[t]: f"{v['label']} ({v['spells']} spells, {v['winters_with_spells']} winters)"
                         for t, v in e["tiers"].items()}} for s, e in evidence["stations"].items()]
    choices = pd.DataFrame([{"fold": c["fold"], "family": c["family"], "config": c["config"]}
                            for scheme in ("lowo", "final_test") for c in selection[scheme]])
    loso_rows = []
    for station, result in metrics["secondary"]["leave_one_station_out"].items():
        for method in ("model", "bias_corrected", "raw_jma"):
            s = result[method]
            loso_rows.append({"held-out station": station, "method": METHODS[method],
                              "mornings": s["mornings"], "MAE (C)": s["mae_c"],
                              "pinball (C)": s["pinball_c"], "80% coverage": s["coverage_80"],
                              **{f"{TIER_NAMES[t]}: caught/spells": f"{v['spells_caught']}/{v['spells']}"
                                 for t, v in s["tiers"].items()}})

    text = f"""# Model results

Generated by `scripts/report_results.py` from saved out-of-sample predictions. Do not edit by hand.

The model is LightGBM quantile regression on JMA GSM forecasts available at 6 PM IST the
evening before, ERA5 lagged 7 days and station identity, then recalibrated. A tier is warned
when its calibrated probability is at least {WARN_PROBABILITY:.0%}. Scores are on the six
deployed stations; Naliya and Bhuj are used for training only.

A **spell** is a run of consecutive cold mornings at one station (a missing reading inside a
run does not split it). A **false-alarm spell** is a run of warned mornings with no cold
morning. BSS is the Brier skill score against each station's monthly climatology (above 0 is
better than climatology). The tiers are assumptions, see [SOURCES.md](SOURCES.md).

## Primary 1: leave one winter out (nine winters)

Each winter is predicted by a model that never saw it. Family, configuration and calibration
were chosen inside each fold from its training winters only.

{markdown(headline(p_lowo["all_deployed"]))}

{markdown(events_table(p_lowo["all_deployed"]))}

Without Churu and Bikaner:

{markdown(headline(p_lowo["without_churu_bikaner"]))}

{markdown(events_table(p_lowo["without_churu_bikaner"]))}

Per station (model):

{markdown(per_station_table(p_lowo["by_station"]))}

![Reliability](figures/reliability.png)

## Primary 2: final test, trained on 2016-17 to 2022-23, tested on 2023-24 and 2024-25

This is the cleanest single figure: no test-winter information was used for any choice.

{markdown(headline(p_final["all_deployed"]))}

{markdown(events_table(p_final["all_deployed"]))}

Without Churu and Bikaner:

{markdown(events_table(p_final["without_churu_bikaner"]))}

Per station (model):

{markdown(per_station_table(p_final["by_station"]))}

## Trigger trade-off (descriptive)

Cells are spells caught / spells missed / false-alarm spells at each probability trigger. This
is **descriptive**: it is computed on the same out-of-sample predictions as the headline
results, so it is not a pre-declared claim. The product trigger stays at
{WARN_PROBABILITY:.0%}; nothing here changes it. Raw JMA gives only 0 or 1, so it has no
trigger to vary.

Leave one winter out:

{markdown(tradeoff_table(metrics["tradeoff_descriptive"]["leave_one_winter_out"]))}

Final test (2023-24 and 2024-25):

{markdown(tradeoff_table(metrics["tradeoff_descriptive"]["final_test"]))}

## Evidence labels (from Primary 1)

{evidence["rule"]}. "Tested" means enough cold spells to judge the warning, not that the
warning works: read the counts in the summary.

{markdown(pd.DataFrame(evidence_rows))}

## Secondary: new-site transfer (leave one station out)

Not used for evidence labels. The held-out station is predicted without its own history, so
the model has no station identity and the bias-corrected baseline uses the pooled offset.
ERA5 and the forecast grid miss the local cold at Churu and Naliya, so poor results there
are expected.

{markdown(pd.DataFrame(loso_rows))}

## What each fold chose

{markdown(choices)}

Deployable model (all nine winters): {selection["deployable"]["family"]} /
{selection["deployable"]["config"]}. Its skill is estimated by the evaluations above, not
measured on itself.
"""
    (ROOT / "docs" / "model_results.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()

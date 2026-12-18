"""Train and evaluate the cold-night model. Heavy: about an hour.

Writes predictions for each scheme to data/processed/, the deployable model to
data/artifacts/model/, and the selection log to data/artifacts/selection.json.
Scores and documents come from scripts/report_results.py.
"""

import json
import time

import numpy as np
import pandas as pd

from aagahi.config import FINAL_TEST_WINTERS, PROCESSED_DIR, ROOT
from aagahi.evaluate import splits
from aagahi.evaluate.experiment import run_scheme, select
from aagahi.model.quantile import QuantileModel
from aagahi.model.serve import SavedModel

ARTIFACTS = ROOT / "data" / "artifacts"
FAMILIES = ["pooled", "per_station"]

table = pd.read_parquet(PROCESSED_DIR / "features.parquet")
log = {}
started = time.time()

schemes = {
    "lowo": (splits.leave_one_winter_out(table), FAMILIES, None),
    "final_test": (splits.final_test(table, FINAL_TEST_WINTERS), FAMILIES, None),
    # New-site transfer: no station identity; judged on all training stations.
    "loso": (splits.leave_one_station_out(table), ["transfer"],
             lambda train: np.ones(len(train), bool)),
}
for name, (folds, families, scored_fn) in schemes.items():
    predictions, choices = run_scheme(table, folds, families, scored_fn, label=name)
    predictions.to_parquet(PROCESSED_DIR / f"predictions_{name}.parquet", index=False)
    log[name] = choices
    print(f"{name}: done at {(time.time() - started) / 60:.1f} min", flush=True)

# Deployable model: chosen and calibrated by leave-one-winter-out over all nine winters.
family, config, calibration, results = select(table, FAMILIES)
model = QuantileModel(family, config).fit(table)
folder = ARTIFACTS / "model"
for old in folder.glob("*.txt"):
    old.unlink()
model.save(folder, calibration, extra={"trained_on_winters": sorted(table.winter.unique())})
log["deployable"] = {"family": family, "config": config,
                     "candidates": results.round(4).to_dict("records")}

# Reference predictions for the portability test: every 150th deployed row.
saved = SavedModel(folder)
sample = table[table.deployed].iloc[::150]
rows = [{"station": r.station, **{f: float(getattr(r, f)) for f in saved.meta["features"]
                                  if f not in ("station_code", "raw_min")},
         "raw_min": float(min(r.d1_temp_night, r.d1_temp_dawn))}
        for r in sample.itertuples()]
reference = {"rows": rows, "raw_quantiles": saved.raw_quantiles(rows).tolist(),
             "forecasts": saved.forecast(rows)}
(folder / "reference.json").write_text(json.dumps(reference), encoding="utf-8")

log["total_minutes"] = round((time.time() - started) / 60, 1)
(ARTIFACTS / "selection.json").write_text(json.dumps(log, indent=1, default=str), encoding="utf-8")
print(f"all done in {log['total_minutes']} min; deployable model {family}/{config}")

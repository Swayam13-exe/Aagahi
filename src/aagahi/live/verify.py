"""Check that the saved model reproduces reference.json in this environment.

Run during the image build (a failure stops the build). The reference was produced on Windows with
Python 3.10; accepted here: raw quantiles within 1e-9 and no warned tier changing.
Usage: python -m aagahi.live.verify [model_folder]
"""

import json
import os
import sys
from pathlib import Path

import numpy as np

from aagahi.model.serve import SavedModel

TOLERANCE = 1e-9


def main(folder: Path) -> dict:
    model = SavedModel(folder)
    reference = json.loads((folder / "reference.json").read_text(encoding="utf-8"))
    rows = reference["rows"]
    quantiles = model.raw_quantiles(rows)
    diff = float(np.max(np.abs(quantiles - np.array(reference["raw_quantiles"]))))
    forecasts = model.forecast(rows)
    flips = [i for i, (a, b) in enumerate(zip(forecasts, reference["forecasts"])) if a["warned"] != b["warned"]]
    prob_diff = max(abs(a["probabilities"][t] - b["probabilities"][t])
                    for a, b in zip(forecasts, reference["forecasts"]) for t in a["probabilities"])
    result = {"rows": len(rows), "max_abs_diff_raw_quantiles": diff, "max_abs_diff_probabilities": prob_diff,
              "exact": diff == 0.0, "warned_tier_flips": len(flips)}
    print(json.dumps(result), flush=True)
    if diff > TOLERANCE or flips:
        raise SystemExit(f"model does not reproduce reference.json: {result}")
    return result


if __name__ == "__main__":
    default = os.environ.get("AAGAHI_ARTIFACTS", "/var/task/artifacts") + "/model"
    main(Path(sys.argv[1] if len(sys.argv) > 1 else default))

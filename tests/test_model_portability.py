"""The saved model must give identical predictions on Python 3.12 (the Lambda runtime).

Setup (once):  uv venv --python 3.12 .venv312
               uv pip install --python .venv312/Scripts/python.exe lightgbm==4.7.0 numpy==2.2.6
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "data" / "artifacts" / "model"
PY312 = ROOT / ".venv312" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

SCRIPT = """
import json, sys
from aagahi.model.serve import SavedModel
reference = json.load(open(sys.argv[2], encoding="utf-8"))
model = SavedModel(sys.argv[1])
print(json.dumps({"version": sys.version.split()[0],
                  "raw_quantiles": model.raw_quantiles(reference["rows"]).tolist(),
                  "forecasts": model.forecast(reference["rows"])}))
"""

needs_model = pytest.mark.skipif(not (MODEL / "reference.json").exists(),
                                 reason="no saved model: run scripts/train_evaluate.py")


@needs_model
def test_python_3_12_reproduces_saved_predictions_exactly():
    if not PY312.exists():
        pytest.skip(f"{PY312} missing: see the setup lines at the top of this file")
    result = subprocess.run(
        [str(PY312), "-c", SCRIPT, str(MODEL), str(MODEL / "reference.json")],
        capture_output=True, text=True, check=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    out = json.loads(result.stdout)
    reference = json.loads((MODEL / "reference.json").read_text(encoding="utf-8"))
    assert out["version"].startswith("3.12")
    assert out["raw_quantiles"] == reference["raw_quantiles"]
    assert out["forecasts"] == reference["forecasts"]


@needs_model
def test_this_interpreter_reproduces_saved_predictions_exactly():
    from aagahi.model.serve import SavedModel
    reference = json.loads((MODEL / "reference.json").read_text(encoding="utf-8"))
    model = SavedModel(MODEL)
    assert model.raw_quantiles(reference["rows"]).tolist() == reference["raw_quantiles"]
    assert model.forecast(reference["rows"]) == reference["forecasts"]


@needs_model
def test_model_is_saved_as_lightgbm_text_not_pickle():
    files = list(MODEL.iterdir())
    assert not [f for f in files if f.suffix in (".pkl", ".pickle", ".joblib")]
    for booster in (f for f in files if f.suffix == ".txt"):
        assert booster.read_text(encoding="utf-8").startswith("tree")

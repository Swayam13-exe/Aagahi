"""Record the forecast grid cell each station was trained on, so serving can check it."""

import gzip
import json

from aagahi.config import RAW_DIR, ROOT, STATIONS

grid = {}
for key in STATIONS:
    first = sorted((RAW_DIR / "station_runs" / "jma_gsm" / key).glob("*.json.gz"))[0]
    payload = json.loads(gzip.open(first).read())
    grid[key] = [payload["latitude"], payload["longitude"]]
(ROOT / "data" / "artifacts" / "model" / "grid.json").write_text(json.dumps(grid, indent=1), encoding="utf-8")
print(grid)

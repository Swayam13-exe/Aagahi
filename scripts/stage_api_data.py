"""Copy the public JSON the API serves into lambdas/api/data/ (gitignored), so its zip is self-contained."""

import json
import shutil

from aagahi.config import ROOT, STATIONS

target = ROOT / "lambdas" / "api" / "data"
target.mkdir(parents=True, exist_ok=True)
for name in ("evidence_labels.json", "metrics.json", "replay.json"):
    shutil.copyfile(ROOT / "data" / "artifacts" / name, target / name)
stations = {k: {"latitude": s.latitude, "longitude": s.longitude, "elevation_m": s.elevation_m,
                "crops": list(s.crops)} for k, s in STATIONS.items() if s.deployed}
(target / "stations.json").write_text(json.dumps(stations, indent=1), encoding="utf-8")
web = ROOT / "lambdas" / "api" / "web"
shutil.rmtree(web, ignore_errors=True)
shutil.copytree(ROOT / "web", web)
print("staged web:", sorted(str(p.relative_to(web)) for p in web.rglob("*") if p.is_file()))
print("staged", sorted(p.name for p in target.iterdir()))

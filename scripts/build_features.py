"""Write data/processed/features.parquet: one row per station and winter morning."""

from aagahi.config import PRIMARY_MODEL, PROCESSED_DIR
from aagahi.features.build import complete_rows
from aagahi.features.dataset import station_dataset

table = station_dataset()
keep = complete_rows(table)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
path = PROCESSED_DIR / "features.parquet"
table[keep].assign(model=PRIMARY_MODEL).to_parquet(path, index=False)

print(f"{keep.sum()} rows written to {path}; {(~keep).sum()} dropped for missing target or forecast")
print(table[keep].groupby("station").target_date.agg(["count", "min", "max"]))

"""Write data/processed/features.parquet for the chosen forecast model."""

from aagahi.config import PRIMARY_MODEL, PROCESSED_DIR
from aagahi.features.build import complete_rows
from aagahi.features.dataset import model_table

table = model_table(PRIMARY_MODEL)
keep = complete_rows(table)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
path = PROCESSED_DIR / "features.parquet"
table[keep].assign(model=PRIMARY_MODEL).to_parquet(path, index=False)

print(f"{keep.sum()} rows written to {path}; {(~keep).sum()} dropped for missing target or forecast")
print(table[keep].groupby("district").target_date.agg(["count", "min", "max"]))

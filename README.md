<div align="center">

# Aagahi

**A nightly frost early-warning for jeera (cumin) farmers in Gujarat**

Team Cold Start · WeMakeDevs × AWS Builder Center Winter Hacks 2026

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![AWS SAM](https://img.shields.io/badge/deploy-AWS%20SAM-orange)
![Status: in development](https://img.shields.io/badge/status-in%20development-yellow)

</div>

## What we are building

For 6 districts in Gujarat, Aagahi will forecast the next night's minimum temperature with calibrated uncertainty, turn it into **Safe**, **Watch** or **Danger**, and give a plain-language advisory in English, Gujarati and Hindi, with Hindi audio.

**Status:** the data layer is built. There is no model, no forecast skill result and no deployment yet.
See the [data coverage report](docs/data_coverage.md) for what the data can and cannot support.

## Layout

| Folder | Contents |
| --- | --- |
| `src/aagahi/` | Data, features, model and evaluation code |
| `lambdas/` | AWS Lambda handlers |
| `infra/` | AWS SAM template |
| `web/` | Web page |
| `scripts/` | Command-line tools |
| `tests/` | Tests |
| `docs/` | [Decisions](docs/DECISIONS.md) and other notes |
| `data/` | Local data, see [data/README.md](data/README.md) |

## Setup (PowerShell)

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
pip install -e .
```

## Data pipeline

```powershell
python scripts/download_data.py      # cached in data/raw; over an hour on an empty cache (rate limits)
python scripts/build_features.py     # writes data/processed/features.parquet
python scripts/verify_lead_time.py   # checks no forecast value comes from after issue time
python scripts/target_check.py       # ERA5 against weather stations
python scripts/coverage_report.py    # writes docs/data_coverage.md (run target_check.py first)
pytest
```

## Data attribution

- Weather data by [Open-Meteo.com](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Contains modified Copernicus Climate Change Service information 2026 (ERA5 and ERA5-Land). Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
- Station observations from [NOAA NCEI Global Summary of the Day](https://www.ncei.noaa.gov/data/global-summary-of-the-day/).

## License

[MIT](LICENSE)

<div align="center">

# Aagahi

**A nightly cold and frost warning for mustard and jeera (cumin) farmers in western Rajasthan and north Gujarat**

Team Cold Start · WeMakeDevs × AWS Builder Center Winter Hacks 2026

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![AWS SAM](https://img.shields.io/badge/deploy-AWS%20SAM-orange)
![Status: in development](https://img.shields.io/badge/status-in%20development-yellow)

</div>

## What we are building

For Churu, Bikaner, Jaisalmer, Jodhpur, Barmer and Deesa, Aagahi will forecast the next morning's minimum temperature with calibrated uncertainty, turn it into a risk tier, and give a crop-specific advisory in plain English, Gujarati and Hindi, with Hindi audio.

| Tier | Forecast minimum air temperature |
| --- | --- |
| Safe | above 6 °C |
| Watch | 6 °C or lower |
| Danger | 4 °C or lower |
| Severe | 2 °C or lower |

The tiers are [assumptions](docs/SOURCES.md), not validated damage thresholds. Ground frost can occur while a thermometer still reads above zero.

**Status:** the data layer is built. There is no model, no forecast skill result and no deployment yet.
See the [station data report](docs/station_data.md) for what the data can and cannot support, and the
earlier [feasibility study](docs/data_coverage.md) for why the scope changed.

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
python scripts/download_data.py      # NOAA station files, then ERA5 and forecasts; cached in data/raw
python scripts/build_features.py     # writes data/processed/features.parquet
python scripts/describe_stations.py  # writes docs/station_data.md
python scripts/verify_lead_time.py   # checks no forecast value comes from after issue time
pytest

# The earlier six-district feasibility study (large download)
python scripts/download_data.py --feasibility
python scripts/target_check.py; python scripts/coverage_report.py
```

## Data attribution

- Weather data by [Open-Meteo.com](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Contains modified Copernicus Climate Change Service information 2026 (ERA5 and ERA5-Land). Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
- Station observations from NOAA NCEI: [Integrated Surface Database](https://registry.opendata.aws/noaa-isd/) and [Global Summary of the Day](https://registry.opendata.aws/noaa-gsod/), read from the AWS Open Data buckets.

## License

[MIT](LICENSE)

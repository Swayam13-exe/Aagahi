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
| Frost possible | 4 °C or lower |
| Frost likely | 2 °C or lower |

The tiers are [assumptions](docs/SOURCES.md), not validated damage thresholds. Ground frost can occur while a thermometer still reads above zero.

**Status:** the model, the nightly backend and the web app are deployed and running (ap-south-1): https://1uqqrlj7sl.execute-api.ap-south-1.amazonaws.com

## Why each station needs its own history

ERA5 and the forecast grids are blind to local cold pockets. ERA5 reads warmer than the thermometer by 3.2 °C on average at Churu (4.8 °C on the coldest tenth of mornings) and by 5.1 °C at Naliya (7.0 °C). The model therefore learns each station's offset from that station's own thermometer record, and it cannot be used at a place with no such record. Details: [station data report](docs/station_data.md).

## Results so far

Out-of-sample forecasts for the next morning's minimum at the six deployed stations, issued at 6 PM IST the evening before. Full tables: [model results](docs/model_results.md).

| Evaluation | Method | MAE | 80% interval coverage | Brier: Watch / Frost possible / Frost likely |
| --- | --- | --- | --- | --- |
| Leave one winter out, 9 winters, 5,587 mornings | **Model** | **1.24 °C** | 0.81 | **0.036 / 0.017 / 0.009** |
| | Bias-corrected JMA | 1.71 °C | 0.77 | 0.049 / 0.025 / 0.013 |
| | Raw JMA | 1.97 °C | - | 0.062 / 0.034 / 0.017 |
| Final test: trained to 2022-23, tested on 2023-24 and 2024-25, 1,401 mornings | **Model** | **1.30 °C** | 0.78 | **0.034 / 0.010 / 0.003** |
| | Bias-corrected JMA | 1.66 °C | 0.80 | 0.041 / 0.017 / 0.005 |
| | Raw JMA | 1.90 °C | - | 0.047 / 0.019 / 0.006 |

Cold spells caught when a tier is warned at 30% probability, leave one winter out:

| Tier | Spells | Model: caught / false-alarm spells | Bias-corrected JMA | Raw JMA |
| --- | --- | --- | --- | --- |
| Watch (<= 6 °C) | 163 | 110 / 35 | 118 / 104 | 88 / 54 |
| Frost possible (<= 4 °C) | 70 | 45 / 23 | 52 / 57 | 44 / 39 |
| Frost likely (<= 2 °C) | 38 | 24 / 6 | 30 / 41 | 29 / 23 |

**The model is more accurate, but it does not catch more cold spells.** At the fixed 30% trigger it misses more spells than the bias-corrected baseline, in exchange for far fewer false alarms. Most cold spells are at Churu; elsewhere the model catches few of the rare cold mornings.

Each location shows how well each tier has been tested:

| Station | Crops | Watch | Frost possible | Frost likely |
| --- | --- | --- | --- | --- |
| Churu | mustard | tested (93 spells) | tested (58) | tested (35) |
| Bikaner | mustard, jeera | tested (28) | tested (10) | thin (3) |
| Jaisalmer | mustard, jeera | tested (26) | thin (2) | untested |
| Jodhpur | mustard, jeera | tested (12) | untested | untested |
| Barmer | mustard, jeera | thin (3) | untested | untested |
| Deesa | mustard, jeera | thin (1) | untested | untested |

"Tested" means at least 10 cold spells over at least 3 winters; "thin" means at least one.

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
python scripts/check_live_features.py  # every model input is fetchable at 6 PM IST
python scripts/train_evaluate.py     # about 50 minutes; predictions and data/artifacts/model
python scripts/report_results.py     # metrics.json, evidence_labels.json, docs/model_results.md
python scripts/replay.py             # data/artifacts/replay.json
python scripts/verify_lead_time.py   # checks no forecast value comes from after issue time
pytest                               # includes a Python 3.12 check, see tests/test_model_portability.py

# The earlier six-district feasibility study (large download)
python scripts/download_data.py --feasibility
python scripts/target_check.py; python scripts/coverage_report.py
```

## Backend (AWS, ap-south-1)

Deployed with SAM: `powershell -File scripts/deploy.ps1 -AlertEmail you@example.com` (profile `coldstart`);
remove everything with `scripts/teardown.ps1`. When only `web/` changed, `powershell -File scripts/deploy_web.ps1`
runs the tests and replaces just the API function's code (app, data and web files) in about a minute; it needs no alert email.

| Piece | What it does |
| --- | --- |
| EventBridge Scheduler | Starts the forecast at 18:00 IST every day |
| Forecast Lambda (container image) | Fetches live inputs (two Open-Meteo calls), builds the 37 model inputs, predicts, writes one DynamoDB item per station and target date, makes Polly audio, publishes SNS alerts |
| DynamoDB | One item per station and morning, deleted after 90 days |
| API (HTTP API + Lambda) | `GET /locations`, `/forecast/{station}`, `/replay`, `/metrics`, `/health` |
| S3 (private) | Polly audio files, handed out as short-lived links by the API |
| API Lambda | Also serves the web app from the same address (CloudFront is blocked on this account) |
| SNS | Email alert when a tier is warned |

If an input is missing, nothing is invented: the station's last good forecast is marked stale and the API says so.
The serve-time feature builder is checked against the training table by `tests/test_serve_parity.py`.
Hindi and Gujarati advisory text was drafted by Claude and needs proofreading
([TRANSLATION_STATUS.md](data/advisories/TRANSLATION_STATUS.md)).

## The web app

Plain HTML, CSS and JavaScript in `web/`, no build step and no framework, served by the API Lambda from the same
address as the API. Four screens in English, Hindi and Gujarati (the language is remembered on the phone):

| Screen | What it shows |
| --- | --- |
| Tonight | Pick a place; warning level, most likely lowest temperature with its 80% range, chance of reaching each level, what to do, Hindi and English audio, how well this warning was tested, and the air-temperature caveat. If the nightly forecast did not complete, the screen says so and shows no forecast as current |
| Replay | Ten real cold nights from past winters, replayed with models that had not seen them: the hits, the misses and the false alarms |
| Accuracy | Model against two baselines on held-out and final-test winters, cold spells caught and false alarms with and without Churu and Bikaner, the descriptive trade-off at other triggers, a test label for every place and level, and a Limits list |
| About | What Aagahi is, who it is for, how it is built, credits |

If the API cannot be reached the app falls back to `web/assets/seed.json`, a saved snapshot built by `python scripts/build_seed.py`
and always labelled "Sample data, not live". Chart.js 4.4.7 (MIT) is vendored in `web/assets/` and loads only on the Replay screen.
Hindi and Gujarati text is drafted by Claude and needs proofreading ([TRANSLATION_STATUS.md](data/advisories/TRANSLATION_STATUS.md)).
On a laptop (1000 px and wider) Tonight is a dashboard: a schematic map of the six places, each marked with its
warning level, beside the forecast summary. On a phone the places are chips and everything stacks in one column.
Replay and Accuracy are grouped in the navigation as "How much to trust this".

![Tonight on a laptop](docs/figures/app-tonight-desktop-en.png)

Desktop (1920x1080): [Tonight](docs/figures/app-tonight-desktop-en.png) (also [Hindi](docs/figures/app-tonight-desktop-hi.png),
[Gujarati](docs/figures/app-tonight-desktop-gu.png), [a Safe place](docs/figures/app-tonight-desktop-safe.png),
[out of date](docs/figures/app-tonight-desktop-stale.png)), [Replay](docs/figures/app-replay-desktop-en.png),
[Accuracy](docs/figures/app-accuracy-desktop-en.png), [About](docs/figures/app-about-desktop-en.png).
Phone (390 px): [Tonight](docs/figures/app-tonight-en.png), [Replay](docs/figures/app-replay-en.png),
[Accuracy](docs/figures/app-accuracy-en.png), [About](docs/figures/app-about-en.png), the same in Hindi (`-hi`),
[Gujarati Tonight](docs/figures/app-tonight-gu.png), [out of date](docs/figures/app-stale-en.png) and
[saved snapshot](docs/figures/app-seed-en.png). Logo at 16, 32 and 180 px: [logo-sizes](docs/figures/logo-sizes.png).

## Data attribution

- Weather data by [Open-Meteo.com](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Contains modified Copernicus Climate Change Service information 2026 (ERA5 and ERA5-Land). Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
- Station observations from NOAA NCEI: [Integrated Surface Database](https://registry.opendata.aws/noaa-isd/) and [Global Summary of the Day](https://registry.opendata.aws/noaa-gsod/), read from the AWS Open Data buckets.

## License

[MIT](LICENSE)

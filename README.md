<div align="center">

<h1 align="center"><img src="docs/figures/readme-lockup.png" alt="Aagahi" height="72"></h1>

**A nightly cold and frost warning for mustard and cumin (jeera) farmers in western Rajasthan and north Gujarat**

Team Cold Start · WeMakeDevs × AWS Builder Center Winter Hacks 2026

**[Live](https://1uqqrlj7sl.execute-api.ap-south-1.amazonaws.com) · [Video](https://youtu.be/JquYlCnqU6g) · [Writeup](docs/SUBMISSION.md)**

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![AWS SAM](https://img.shields.io/badge/deploy-AWS%20SAM-orange)
![Status: deployed](https://img.shields.io/badge/status-deployed-brightgreen)

![Tonight screen on a laptop: Churu, Watch](docs/figures/app-tonight-desktop-en-crop.png)

*The Tonight screen, forecast issued 18 December for the morning of 19 December.*

</div>

## Quick start

1. Try the live site, no setup needed: https://1uqqrlj7sl.execute-api.ap-south-1.amazonaws.com
2. Install: `pip install -r requirements-dev.txt` then `pip install -e .` (see [Setup](#setup-powershell) for the virtual environment)
3. Test: `pytest`

## What Aagahi is

Every evening at 18:00 IST, Aagahi forecasts the next morning's lowest air temperature at six places (Churu, Bikaner, Jaisalmer, Jodhpur, Barmer and Deesa), with an honest 80% range and the chance of reaching each cold level. It turns that into a plain warning, gives short advice for mustard and cumin, speaks it in Hindi and English, and emails an alert when a level is warned. The text is in English, Hindi and Gujarati. Next to every warning it shows how well that warning has actually been tested at that place.

| Level | Forecast minimum air temperature |
| --- | --- |
| Safe | above 6 °C |
| Watch | 6 °C or lower |
| Frost possible | 4 °C or lower |
| Frost likely | 2 °C or lower |

A level is warned when its calibrated chance is 30% or more. The levels are [assumptions](docs/SOURCES.md), not validated damage thresholds, and the numbers are air temperature: ground frost can occur while a thermometer still reads above zero. Safe means no level reached 30%; it does not mean frost is impossible.

The app is one address for the page and the API. [Design and defence](docs/DESIGN.md) · [Decisions](docs/DECISIONS.md) · [AWS evidence](docs/aws_evidence.md) · [Submission text](docs/SUBMISSION.md) · [Demo script](docs/DEMO_SCRIPT.md)

**Tonight** is the first screen (shown above), **Replay** steps back through past nights, and **Accuracy** shows what the forecasts got right and wrong.

## Architecture

```mermaid
flowchart LR
  subgraph nightly["Every evening, 18:00 IST"]
    SCH["EventBridge Scheduler"] --> FC["Lambda: aagahi-forecast<br/>(container image)"]
    OM[("Open-Meteo<br/>forecasts + ERA5")] --> FC
    FC --> DDB[("DynamoDB<br/>one item per place and morning")]
    FC --> POL["Amazon Polly<br/>Hindi + English audio"]
    POL --> S3[("S3 (private)<br/>audio files")]
    FC --> SNS["SNS<br/>email alert"]
  end
  subgraph reading["When someone opens the page"]
    B["Phone or laptop browser"] --> APIGW["API Gateway<br/>HTTP API"]
    APIGW --> API["Lambda: aagahi-api<br/>serves the site and the JSON"]
    API --> DDB
    API -. "short-lived link" .-> S3
  end
```

## How each AWS service is used, and why

| Service | What it does here | Why this and not something else |
| --- | --- | --- |
| EventBridge Scheduler | Starts the forecast at 18:00 Asia/Kolkata every day, with two retries | The model may only use what was published by 6 PM the evening before; Scheduler takes the time zone directly and costs nothing idle |
| Lambda (container image) | `aagahi-forecast`: fetches two Open-Meteo calls, builds the model inputs, predicts, writes DynamoDB, makes audio, sends alerts | The model needs LightGBM and its libraries, too big for a zip; one nightly run of about 19 s billed, so nothing runs all day |
| DynamoDB | One item per place and morning (on-demand, items expire after 90 days) | Tiny key-value reads by place and date; no server to keep running |
| Amazon Polly | Neural Hindi and English voice (Kajal), cached in S3 by a hash of the text | Gives spoken advice for farmers who would rather listen than read; Gujarati has text only |
| SNS | Email alert once per place and morning when a level is first warned or changes | Simple, free-tier alerting |
| API Gateway (HTTP API) | The one public address | Cheapest managed front door for a few JSON routes |
| Lambda (zip, python3.12) | `aagahi-api`: the JSON routes, the web page and the audio redirects | Static files through the same function mean no CORS and one origin |
| S3 (private bucket) | Only `audio/{hash}.mp3`; the API hands out 15-minute links | No public bucket |

Not used, and why: CloudFront and Amazon Translate were refused on this account (a verification and a subscription error; see [DECISIONS](docs/DECISIONS.md)). The API Lambda serves the site instead, and the Hindi and Gujarati text was drafted by Claude. Cost so far is a few cents: the AWS console showed $0.08 for December 2026 on the evening of 20 December, all of it Amazon Polly (the other services showed $0.00). Billing data lags by up to a day, so the console is the source of truth.

## Headline results, and their limits

Out-of-sample forecasts of the next morning's minimum at the six deployed places, issued at 6 PM IST the evening before. Full tables: [model results](docs/model_results.md).

**Each of 9 winters held out in turn, 5,587 mornings**

| Method | MAE | 80% interval coverage | Brier: Watch / Frost possible / Frost likely |
| --- | --- | --- | --- |
| **Aagahi model** | **1.24 °C** | 0.81 | **0.036 / 0.017 / 0.009** |
| Bias-corrected JMA | 1.71 °C | 0.77 | 0.049 / 0.025 / 0.013 |
| Raw JMA | 1.97 °C | - | 0.062 / 0.034 / 0.017 |

**Final test: trained to 2022-23, tested on 2023-24 and 2024-25, 1,401 mornings**

| Method | MAE | 80% interval coverage | Brier: Watch / Frost possible / Frost likely |
| --- | --- | --- | --- |
| **Aagahi model** | **1.30 °C** | 0.78 | **0.034 / 0.010 / 0.003** |
| Bias-corrected JMA | 1.66 °C | 0.80 | 0.041 / 0.017 / 0.005 |
| Raw JMA | 1.90 °C | - | 0.047 / 0.019 / 0.006 |

\- means raw JMA gives a single number with no range, so there is no coverage to report.

Cold spells caught when a level is warned at 30%, across the six places with each winter held out (a spell is a run of consecutive cold mornings; a false-alarm spell is a run of warned mornings with no cold morning). Counts are per level and are not added together:

| Level | Cold spells | Aagahi: caught / false-alarm spells | Bias-corrected JMA | Raw JMA |
| --- | --- | --- | --- | --- |
| Watch (6 °C or lower) | 163 | 110 / 35 | 118 / 104 | 88 / 54 |
| Frost possible (4 °C or lower) | 70 | 45 / 23 | 52 / 57 | 44 / 39 |
| Frost likely (2 °C or lower) | 38 | 24 / 6 | 30 / 41 | 29 / 23 |

**Read these limits together with the table.**

- **More accurate, not better at catching.** The model's forecasts are closer and its probabilities better, with far fewer false alarms, but at the 30% trigger it catches fewer cold spells than bias-corrected JMA at every level.
- **It works at Churu and is weak elsewhere.** Churu has most of the cold. At Churu the model caught 81 of 93 Watch spells, 43 of 58 Frost possible and 24 of 35 Frost likely. At Bikaner Frost possible caught 1 of 10. In the final test at the four places other than Churu and Bikaner, Watch caught 0 of 10 spells (it also raised no false alarms: it stayed quiet).
- **Most places have little or no frost to test on.** Jodhpur, Barmer and Deesa never reached 4 °C in nine winters, so their frost levels are labelled untested in the app. "Tested" means at least 10 cold spells over at least 3 winters; it does not mean the warning works.
- **A new place without thermometer history cannot be served.** ERA5 and the forecast grid read warmer than the thermometer on cold mornings (3.2 °C on average at Churu, 4.8 °C on the coldest tenth), so the model learns each station's offset from its own record. Without a record there is nothing to learn.
- **The levels are assumptions.** No crop-specific damage temperature for cumin or Indian mustard could be cited ([sources](docs/SOURCES.md)).
- **The weather model drifts.** JMA ran warmer than ERA5 in winter 2025-26 than in any of nine earlier winters at four stations, and Churu and Deesa sit near the warm end again in 2026-27, so forecasts there may be too warm. The check is against ERA5, not a thermometer (NOAA's station files stop in August 2025).
- Hindi and Gujarati text is a Claude draft that no native speaker or agronomist has checked.

Each place shows how well each level has been tested:

| Station | Crops | Watch | Frost possible | Frost likely |
| --- | --- | --- | --- | --- |
| Churu | mustard | tested (93 spells) | tested (58) | tested (35) |
| Bikaner | mustard, jeera | tested (28) | tested (10) | thin (3) |
| Jaisalmer | mustard, jeera | tested (26) | thin (2) | untested |
| Jodhpur | mustard, jeera | tested (12) | untested | untested |
| Barmer | mustard, jeera | thin (3) | untested | untested |
| Deesa | mustard, jeera | thin (1) | untested | untested |

"Thin" means at least one cold spell.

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

The pieces are in the architecture diagram above. If an input is missing, nothing is invented: the place's last good forecast is marked stale and the API says so. The serve-time feature builder is checked against the training table by `tests/test_serve_parity.py`. Hindi and Gujarati advisory text was drafted by Claude and needs proofreading ([TRANSLATION_STATUS.md](data/advisories/TRANSLATION_STATUS.md)). Live evidence of what is deployed: [docs/aws_evidence.md](docs/aws_evidence.md).

## Tests and deployment

```powershell
pytest -q                                   # Python: model, features, serve parity, API, site files
node --test tests/web/lib.test.mjs          # web helpers: map layout, evidence lines, strings in all three languages

$env:AAGAHI_ACCOUNT_ID = "<your 12-digit AWS account id>"   # kept out of the current files; the scripts refuse to run on any other account
powershell -File scripts/deploy.ps1 -AlertEmail you@example.com   # full SAM deploy (profile coldstart, Docker running)
powershell -File scripts/deploy_web.ps1     # only web/ or the API code changed: tests, then replace the API function's code (no alert email)
powershell -File scripts/aws_evidence.ps1   # read-only: rewrites docs/aws_evidence.md
powershell -File scripts/teardown.ps1       # removes everything in the stack
```

Do not run a deploy around 18:00 IST, when the nightly run fires.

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

| Replay: a forecast card for a real past night (17 January 2023, Churu) | Accuracy: "What it does well" |
| --- | --- |
| <a href="docs/figures/app-replay-card-churu-2023-01-17-en-crop.png"><img src="docs/figures/app-replay-card-churu-2023-01-17-en-crop.png" alt="Replay forecast card, Churu, 17 January 2023"></a> | <a href="docs/figures/app-accuracy-desktop-en-crop.png"><img src="docs/figures/app-accuracy-desktop-en-crop.png" alt="Accuracy: What it does well"></a> |

Desktop (1920x1080): [Tonight](docs/figures/app-tonight-desktop-en.png) (also [Hindi](docs/figures/app-tonight-desktop-hi.png),
[Gujarati](docs/figures/app-tonight-desktop-gu.png), [a Safe place](docs/figures/app-tonight-desktop-safe.png),
[out of date](docs/figures/app-tonight-desktop-stale.png)), [Replay](docs/figures/app-replay-desktop-en.png),
[Accuracy](docs/figures/app-accuracy-desktop-en.png), [About](docs/figures/app-about-desktop-en.png).
Phone (390 px): [Tonight](docs/figures/app-tonight-en.png), [Replay](docs/figures/app-replay-en.png),
[Accuracy](docs/figures/app-accuracy-en.png), [About](docs/figures/app-about-en.png), the same in Hindi (`-hi`),
[Gujarati Tonight](docs/figures/app-tonight-gu.png), [out of date](docs/figures/app-stale-en.png) and
[saved snapshot](docs/figures/app-seed-en.png). Logo at 16, 32 and 180 px: [logo-sizes](docs/figures/logo-sizes.png).

## AI tools used

Aagahi was built with **Claude Code** (Anthropic's coding agent): the data layer, model, evaluation, AWS template, API, web app and these documents were written in sessions with it, and every number in the docs comes from a run recorded in this repository. **The Hindi and Gujarati text was drafted by Claude and has not been checked by a native speaker or an agronomist**; it needs proofreading before real use (see [TRANSLATION_STATUS.md](data/advisories/TRANSLATION_STATUS.md)). The model itself is LightGBM trained on public weather data; no language model runs in the product.

## Data attribution

- Weather data by [Open-Meteo.com](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Contains modified Copernicus Climate Change Service information 2026 (ERA5 and ERA5-Land). Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
- Station observations from NOAA NCEI: [Integrated Surface Database](https://registry.opendata.aws/noaa-isd/) and [Global Summary of the Day](https://registry.opendata.aws/noaa-gsod/), read from the AWS Open Data buckets.

## License

This project is released under the MIT License (see [LICENSE](LICENSE)). The weather and station data it uses has its own licences: Open-Meteo (CC BY 4.0), ERA5 / Copernicus Climate Change Service, and NOAA station records. See the credits above.

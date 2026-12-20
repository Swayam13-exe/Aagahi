# Decisions

Why things are the way they are, in plain language. Newest entries go at the bottom.

## 2026-12-17: Code lives in one package, `src/aagahi/`

The data, features, model and evaluation steps are separate folders inside one package. The same code can then be used by scripts, tests and Lambda functions without copying it.

## 2026-12-17: Downloaded data stays out of git

Raw and processed data can be large and can be rebuilt from the source. Only small results worth keeping are committed.

## 2026-12-17: Mumbai region, and nothing that runs all the time

The users are in India, so the app is deployed to `ap-south-1`. We have $120 of credits and want to spend under $25, so we only use services that charge when used. There is no NAT gateway and no always-on server.

## 2026-12-17: Python 3.10 on the laptop, Python 3.12 on Lambda

The development machine has Python 3.10. AWS lists 31 October 2026 as the deprecation date for Lambda's Python 3.10 runtime, so a new project should not start on it. Code must run on both versions. Lambda packages are built in Docker (`sam build --use-container`) so they match the Lambda environment.

## 2026-12-17: Forecasts are stored in DynamoDB, one row per district per date

The app's main question is "what is the forecast for this district tonight?". Using district and date as the key answers it directly. On-demand billing means an idle table costs next to nothing.

## 2026-12-17: The target is ERA5's daily minimum, on the Indian calendar day

We predict `temperature_2m_min` from ERA5, with the day running midnight to midnight in IST. We name `era5` explicitly because the API's default mixes in other products. ERA5 is a 25 km reconstruction of past weather, not a thermometer in a field: ground-level crop temperatures on a clear, still night can be noticeably lower. Safe/Watch/Danger thresholds have to allow for that.

## 2026-12-17: Forecast inputs come from the Previous Runs API only

The model may only see what was available at 6 PM IST the evening before. The Previous Runs API says how old each value is (made 1 or 2 days ahead). The Historical Forecast API does not: it joins together the first hours of each new model run, so its value for tomorrow morning was made after our advisory would already have gone out. Training on it would look accurate and fail in real use.

## 2026-12-17: Only the 17:30, 23:30 and 05:30 IST forecast hours are used

These are 12:00, 18:00 and 00:00 UTC, where an archived value matches one model run exactly. Hours in between are interpolated and can blend in a later run. All three come from runs started at least 12 hours before 6 PM. `scripts/verify_lead_time.py` checks this against individual runs, and the feature code refuses any hour that breaks the rule.

## 2026-12-17: Recent observations are at least 7 days old

ERA5 is published about 5 days late, so yesterday's value does not exist when we forecast. The only past observation used is the average of days 7 to 13 before the target.

## 2026-12-17: Requests are cached and throttled

Every response is saved in `data/raw`, so re-running costs nothing. The client counts requests the way Open-Meteo does and stays under the free limits.

## 2026-12-17: JMA GSM is the forecast source, chosen for record length

It is the only source with all six variables at both leads back to January 2016: 10 complete winters. The next best full records start in 2024, giving two. The cost is accuracy. On the 261 winter mornings shared by the longer-running models, after removing each district's average offset, JMA's 05:30 temperature missed ERA5's minimum by 1.13 °C on average, against 0.88 °C for ECMWF and 0.91 °C for ICON. Its offset also shifts between winters (from -1.7 °C in 2020-21 to +1.8 °C in 2025-26), so calibration has to be checked winter by winter. Numbers: [data_coverage.md](data_coverage.md).

## 2026-12-17: The lead-time rule was checked against individual runs

48 archived values from 8 dates in 2026 were compared with single model runs: 42 matched one, none from a run published after 6 PM. The other 6 (10 May) could not be matched because those runs are not archived. Only April 2026 onwards can be checked, so for earlier years we assume the archive was built the same way.

## 2026-12-17: Splits are by whole winter

Neighbouring days and neighbouring districts look alike (winter correlation between districts is 0.74 to 0.97), so a random split would leak. Proposed: train 2016-17 to 2022-23, calibrate on 2023-24 and 2024-25, test on 2025-26, and keep 2026-27 as a live check.

## 2026-12-17: Open problem: the six districts have almost no frost to learn from

Over 1,300 winter mornings, ERA5's minimum never fell to 6 °C in any of the six districts. Station thermometers at Deesa, Bhuj and Rajkot agree that it is rare: one morning at or below 6 °C and none at or below 4 °C in nine winters. ERA5 also reads warm, by 0.7 to 1.9 °C on the coldest mornings. ERA5-Land is no better.

The record is long enough to forecast temperature, but not to test a Danger warning with a frost threshold at these points. Some nearby places do get frost (Naliya in Kutch: 26 mornings at or below 4 °C; Churu in Rajasthan: 173).

**Not yet decided.** No modelling has started.

## 2026-12-17: Scope changed to places that get cold (option 1, modified)

**What we found.** The six original points had no frost in nine winters. ERA5 never fell to 6 °C at any of them, and thermometers at Deesa, Bhuj and Rajkot never reached 4 °C. ERA5 also reads warmer than those stations on their coldest nights, by 0.7 to 1.9 °C, so it would hide some of the cold that does happen. A frost warning could not have been learned or tested there. Numbers: [data_coverage.md](data_coverage.md).

**Decision.** A cold and frost-night warning for mustard and cumin farmers in western Rajasthan and north Gujarat.

- Deployed: Churu, Bikaner, Jaisalmer, Jodhpur, Barmer (Rajasthan) and Deesa (Gujarat).
- Training only: Naliya and Bhuj.
- Dropped: Patan, Mehsana, Surendranagar and Rajkot.
- Target: the thermometer's dawn minimum, not ERA5.
- Season: November to February. No station had a morning of 6 °C or lower in March.
- The forecast table is now keyed by location and date, since not every location is a district.

## 2026-12-17: The target is the 08:30 IST minimum report, not the daily summary's MIN

We meant to use the MIN column of NOAA's daily summary (GSOD). Its day is counted in UTC, and where no minimum was reported NOAA rebuilds it from readings over that day, which can pick up the following night. At Churu on 6 January 2019 it gives 7.4 °C, read at 02:30 IST on the 7th, while the morning minimum reported for the 6th was 9.0 °C. It disagrees with the morning report by more than 1 °C on up to 6.8% of mornings.

So the target is the minimum-temperature group in the 03:00 UTC (08:30 IST) report, from NOAA's hourly files, which the daily summary is built from. It covers the 12 or 24 hours before the report, so it includes that date's dawn. Where there is no such report, the morning is left missing. NOAA's own documentation could not be opened (its server timed out), so this rests on comparing the two files.

Quality checks drop values NOAA marks suspect, values outside -10 to 35 °C, and "minimums" warmer than the air at the time of the report. None of those occurred. Unusual jumps are flagged and kept.

NOAA's files stop on 24 August 2025, so there is no station target for 2025-26.

## 2026-12-17: Tiers are assumptions

Watch at 6 °C, Danger at 4 °C, Severe at 2 °C or lower, for both crops. No crop-specific damage temperature for cumin or Indian mustard could be cited. See [SOURCES.md](SOURCES.md). Thermometer readings are air temperature above the ground; ground frost can occur at higher readings.

## 2026-12-17: Recent temperature comes from ERA5, never from the station

The station archive is months behind, so it will not exist when we forecast for real. The station reading is only ever the target.

## 2026-12-17: Evaluation is fixed before modelling

- Leave one winter out, over nine winters.
- Leave one station out: Churu, Bikaner, Jaisalmer, Jodhpur and Naliya in turn.
- Both at once. Stations share cold waves, so leaving out only the station flatters the model.
- Every result with and without Churu and Bikaner, at all three tiers, per station.
- Cold spells (consecutive cold mornings) and regional episodes are counted, not only mornings.
- Settings are chosen with folds taken from the training data only.

This replaces the earlier proposal to train on 2016-17 to 2022-23 and test on 2025-26.

**What the data already says about its limits.** Churu has most of the cold: 171 of 222 Danger mornings. Without Churu and Bikaner there are only 2 regional Severe episodes, too few to judge that tier. Barmer and Deesa have no Danger mornings at all, so Danger warnings there cannot be checked. Bikaner has large gaps before 2022-23.

## 2026-12-18: ERA5 and the forecast grid are blind to local cold pockets

At Churu, ERA5 reads 3.2 °C warmer than the thermometer on average, and 4.8 °C warmer on the coldest tenth of mornings. At Naliya the figures are 5.1 °C and 7.0 °C. Elsewhere the gap is under 1 °C on average. A 25 km grid averages over the cold hollow the thermometer sits in, and the JMA forecast grid is coarser still. So the model is given each station's identity and learns that station's offset from its own history. A new location with no thermometer history cannot get that correction. That is why new-site transfer is reported separately and not used for the evidence labels. Numbers: [station_data.md](station_data.md).

## 2026-12-18: Every model input can be fetched live

Checked on 18 December 2026 at 13:11 IST, before that evening's 6 PM issue, for all 8 stations (`scripts/check_live_features.py`, results in `data/reports/live_feature_check.csv`). All 37 inputs came back, and the forecast came from the same grid cell as the training data. No feature was dropped.

| Feature | How it is obtained at 6 PM IST |
| --- | --- |
| `d1_*`, `d2_*` (temperature, dew point, humidity, cloud, wind, pressure at 17:30, 23:30 and 05:30 IST) | Previous Runs API, `models=jma_gsm`, the station's coordinates, `_previous_day1` and `_previous_day2` at 12:00 and 18:00 UTC that day and 00:00 UTC the next |
| `raw_min` | The colder of `d1_temp_night` and `d1_temp_dawn` |
| `obs_tmin_recent` | Historical Weather API, `models=era5`, IST days, mean daily minimum from 13 to 7 days before the target morning |
| `doy_sin`, `doy_cos` | The calendar |
| Station identity | Configuration |

## 2026-12-18: Tier names, the warning trigger and evidence labels

- **Tier names.** The tiers are now Watch (6 °C or lower), Frost possible (4 °C or lower) and Frost likely (2 °C or lower), replacing Danger and Severe. They are still assumptions.
- **Warning trigger.** A tier is warned when its calibrated probability is 30% or more. This was fixed before any results and is not tuned. It leans towards catching cold spells, at the price of more false alarms.
- **Evidence labels.** Each deployed station and tier gets a label from the leave-one-winter-out evaluation only:
  - tested: at least 10 distinct cold spells over at least 3 winters;
  - thin: at least one spell;
  - untested: none.
  
  The API and the app must show the label next to the forecast.
- **Spell counting.** A missing reading inside a run of cold mornings (up to 3 days) no longer splits the run into two spells, so a gap cannot inflate the spell count.

## 2026-12-18: Calibration is fitted on out-of-fold training predictions

The quantile model's spread is checked on winters it did not train on. Within each fold, the training winters are predicted one at a time by models that left them out. The distribution of where each observed minimum fell in its forecast distribution is then used to stretch or shrink every later forecast. The same mapping turns into both the intervals and the tier probabilities, so they cannot disagree. The test winter is never used.

## 2026-12-18: Replay nights were fixed before the results

The nights and the rule for choosing them were set in the plan, before any model was trained. The replay script was committed before the full results existed. One exception: the one-fold timing run had already printed predictions for Churu on 13 to 18 January 2023 before that commit. The nights had been fixed before that run, and none was changed after it. Churu's worst spell of January 2023 was **14 to 18 January**: -0.7, -2.5, -2.5, -2.7 and -1.2 °C. This matches IMD figures reported in the press. That is mid-January, not late January. A second spell followed on 26 to 28 January (1.0, -0.5 and -1.1 °C), and both are replayed. Misses and false alarms are shown as they came out.

## 2026-12-18: One pooled model with station identity, not one model per station

Every fold's own cross-validation preferred the pooled model, at the medium setting: 8 leaves, 300 rounds, at least 30 mornings per leaf. Per-station models were worse because each station has too few cold mornings to learn from alone. The pooled model learns cold-night behaviour from all eight stations, and each station's offset from its identity. The full run took 49 minutes, so no cuts to the planned search were needed. Every leave-one-winter-out fold chose its settings from its own training winters.

## 2026-12-18: Results: better forecasts, but not more cold spells caught

All figures are out of sample, on the six deployed stations. Full tables: [model_results.md](model_results.md).

**Where the model wins.** In leave-one-winter-out (5,587 mornings), the median misses by 1.24 °C on average, against 1.71 °C for bias-corrected JMA and 1.97 °C for raw JMA. On the final test (1,401 mornings) the figures are 1.30, 1.66 and 1.90 °C. The Brier score is lower at every tier in both evaluations. Calibration moved 80% interval coverage from 0.71 to 0.81 in leave-one-winter-out. On the final test it is 0.78, and 90% coverage is 0.87, slightly narrow.

**Where it does not.** With a warning at 30% probability, it catches fewer cold spells than the bias-corrected baseline in leave-one-winter-out:

| Tier | Spells | Model: caught / false-alarm spells | Bias-corrected JMA |
| --- | --- | --- | --- |
| Watch | 163 | 110 / 35 | 118 / 104 |
| Frost possible | 70 | 45 / 23 | 52 / 57 |
| Frost likely | 38 | 24 / 6 | 30 / 41 |

Raw JMA caught 29 of the 38 Frost likely spells, also more than the model. On the final test, both caught 5 of 11 Frost possible spells, with 6 false-alarm spells for the model against 11 for the baseline.

**So the model is not better at catching cold spells.** It is more accurate and far more selective. We did not move the 30% trigger after seeing these results. Choosing a different trigger is a product decision, and it would have to be made on training folds.

**Away from Churu and Bikaner, it is too cautious.** In leave-one-winter-out it caught 15 of 42 Watch spells, against 27 for the bias-corrected baseline, with 7 false-alarm spells against 62. On the final test it caught none of the 10 Watch spells at Barmer, Deesa, Jaisalmer and Jodhpur. Cold mornings there are rare, so the model rarely gives them a high probability.

**A new site cannot be served.** With its own history left out, Naliya's error is 4.0 °C (bias-corrected JMA with the pooled offset: 3.6 °C), and all 17 of its Frost possible spells are missed. At Churu, 0 of 35 Frost likely spells are caught. This confirms that the offset has to be learned from the station's own record, and it is not used for the evidence labels.

**Evidence labels**, from leave-one-winter-out:

| Tier | tested | thin | untested |
| --- | --- | --- | --- |
| Watch | Churu, Bikaner, Jaisalmer, Jodhpur | Barmer, Deesa | |
| Frost possible | Churu, Bikaner | Jaisalmer | Jodhpur, Barmer, Deesa |
| Frost likely | Churu | Bikaner | the rest |

The deployable model is trained on all nine winters. Its skill is the evaluation above, not measured on itself.

**The replay** (10 nights, `data/artifacts/replay.json`): Churu's onset morning, 14 January 2023, was a miss. The forecast median was 6.7 °C and the thermometer read -0.7 °C. JMA said 6.7 °C too. The coldest mornings of both January 2023 spells were hits at every tier. The coldest mornings at Bikaner (2.4 °C) and Jaisalmer (4.7 °C) in 2023-24, and at Jaisalmer in 2024-25, were all missed. The worst Frost possible false alarm was Churu on 21 December 2024, at 75% probability, on a morning that reached 6.7 °C.

## 2026-12-18: Diagnostic: JMA ran warmer in winter 2025-26 (not used for training)

There is no station target for 2025-26, because NOAA's files stop in August 2025. So we compared JMA's raw forecast minimum with ERA5 at each station point, winter by winter, for 2016-17 to 2025-26 (`scripts/diagnose_2025.py`, `data/reports/jma_drift_2025.csv`). Nothing from 2025-26 is used for training.

In 2025-26, JMA minus ERA5 was higher than in any of the nine earlier winters at Churu, Deesa, Jodhpur and Bhuj:

| Station | Earlier winters | 2025-26 |
| --- | --- | --- |
| Churu | -6.5 to -2.0 °C | -1.7 °C |
| Deesa | -2.3 to +1.0 °C | +2.3 °C |
| Jodhpur | -2.5 to +0.6 °C | +1.4 °C |
| Bhuj | -2.7 to +0.4 °C | +0.5 °C |

It was also about 1.2 °C above the earlier average at Naliya. It was lower than average at Jaisalmer (2.0 °C lower) and Barmer (0.5 °C lower).

**What it means.** If JMA was also warmer than the thermometers that winter, the model would have forecast too warm, and missed cold mornings, at those stations. The comparison cannot say whether that happened. ERA5 is warm-biased against these stations, so this measures JMA's drift relative to ERA5, not its error at the thermometer. We did not look for a cause.

**What to do.** Check the model against station data for 2025-26 as soon as NOAA publishes it, before trusting the evidence labels for the current winter. Meanwhile, compare live forecasts with ERA5 as it arrives.

## 2026-12-18: Winter 2026-27 drift check: inside the earlier range, but Churu and Deesa sit near the top

Same method as the 2025-26 check, run on 1 November to 12 December 2026 (42 mornings; ERA5 publishes about five days late, so 12 December was the latest date available). Because this is a partial winter, each earlier winter is averaged over the same calendar window (1 November to 12 December), not the whole season. JMA's raw minimum minus ERA5, in °C (`scripts/diagnose_2025.py`, `data/reports/jma_drift_2026.csv`). It used about 55 weighted calls, well inside the daily allowance.

| Station | Earlier winters (min to max) | 2026-27 so far | Warmer than this many of 9 earlier winters |
| --- | --- | --- | --- |
| Churu | -7.20 to -1.50 | -2.62 | 8 |
| Deesa | -1.03 to 2.80 | 0.87 | 8 |
| Jodhpur | -2.73 to 2.13 | -0.56 | 6 |
| Naliya | -4.10 to 0.59 | -1.44 | 5 |
| Bikaner | -1.49 to 3.24 | -0.74 | 4 |
| Barmer | -1.40 to 4.16 | -1.15 | 2 |
| Bhuj | -2.03 to 1.03 | -1.36 | 2 |
| Jaisalmer | -0.05 to 3.42 | 0.33 | 1 |

At all eight stations the value is inside the range of the earlier winters, so unlike 2025-26 nothing is outside it. But Churu and Deesa are again close to the warm end (eighth highest of nine). The same two stations were outside the range last winter, so a warm lean in JMA at Churu and Deesa may be persisting. That would make forecasts there too warm and cold mornings more likely to be missed.

**Limits.** This is JMA against ERA5, not against a thermometer. ERA5 itself reads 3 to 5 °C warm at Churu, so it says JMA's drift relative to ERA5, not the error at the station. Six weeks is a short sample. Nothing here is used for training or to adjust the model. The real check is against station readings once NOAA publishes them.

## 2026-12-18: Where warnings are and are not evidenced

The evidence labels (leave one winter out, nine winters) say how many cold spells each warning was tested on. They do not say the warning works. From the labels file and the trigger table in [model_results.md](model_results.md):

- **Churu: strong.** Watch caught 81 of 93 spells, Frost possible 43 of 58, Frost likely 24 of 35, across all nine winters. This is the only place where the model's cold-night warnings are well supported, and Churu is the mustard-only station.
- **Bikaner: Watch is weak and Frost possible is nearly useless.** Frost possible was tested on 10 spells in 4 winters and caught 1 of 10. Watch caught 14 of 28. Frost likely has only 3 spells (thin), none caught.
- **Jaisalmer: Watch caught 11 of 26.** Frost possible has 2 spells (thin) and Frost likely none.
- **Jodhpur: Watch caught 4 of 12.** Frost tiers have never been tested because it never reached 4 °C in nine winters.
- **Barmer and Deesa:** Watch is thin (3 spells and 1 spell, none caught); frost tiers are untested.
- **Final test, away from Churu and Bikaner: 0 of 10 Watch spells caught.** That is the most recent evidence for the other four stations, and it is poor, with no false-alarm spells either, so the model simply stayed quiet.

So "tested" only means we had enough cold spells to judge, and in several places the judgement is that the warning mostly misses. The app has to show each station's summary text next to the label. The trigger table (a descriptive result, not a claim) shows that lowering the trigger from 30% to 10% catches more spells at the cost of many more false-alarm spells (all deployed stations, Watch: 141 caught and 106 false-alarm spells at 10%, against 110 and 35 at 30%). Changing the trigger is a product decision; it stays at 30% for now.

## 2026-12-18: Backend decisions (phase 2)

**Region.** Everything we need is available in ap-south-1 (Lambda container images, HTTP API, DynamoDB, EventBridge Scheduler, S3, CloudFront, SNS, Polly with the Hindi/English voice Kajal). No other region was needed.

**Amazon Translate is blocked on this account.** Every call, in ap-south-1, ap-southeast-1 and us-east-1, returned `SubscriptionRequiredException: The AWS Access Key Id needs a subscription for the service`. We did not upgrade the account. The Hindi and Gujarati advisory templates were instead drafted by Claude and are labelled that way in `data/advisories/TRANSLATION_STATUS.md` and in every stored item (`translation_note`). They need proofreading by Hindi and Gujarati speakers before real use. The light-irrigation sentence is generic: no crop-specific source was found (see SOURCES.md), and an agronomist should confirm or remove it.

**Cost Explorer is not enabled** on the account, so spend is read from the Budgets API.

**Two Open-Meteo calls a night.** One Previous Runs call and one ERA5 call cover all six stations (comma-separated coordinates). Four attempts with backoff. The returned grid cell must equal the one the model was trained on (`data/artifacts/model/grid.json`), or the station is refused. Open-Meteo is free for non-commercial use only, which fits a hackathon prototype but not a commercial service.

**Nothing is invented.** If any of the 36 forecast inputs is missing, or fewer than 5 of 7 ERA5 days are there, that station gets no new forecast. Its latest stored item is marked `stale` with the reason, values untouched. The API also derives staleness when a night's run never happened (a forecast older than the 18:00 IST issue plus 30 minutes). The Lambda raises when any station failed, so the failure is visible and Scheduler retries; stations already written are not duplicated, because a second write for the same station and date is refused unless the first was stale.

**Parity gate.** `tests/test_serve_parity.py` builds the inputs through the serve path from the cached raw responses for about 90 station-days across all eight stations and checks every input against `features.parquet` (tolerance 1e-6). It passed, along with tests that missing inputs raise.

**In-image model check** (run during the image build and recorded here): 38 reference rows, maximum absolute difference in raw quantiles 0.0 (bit-for-bit identical to the Windows reference), 0 changes to the warned tier. The accepted tolerance was 1e-9 with no warned-tier change.

**Audio.** Polly neural voice Kajal, Hindi and English, cached in S3 by a hash of the language, voice and text. Audio is made every night, but a "Safe" night uses a spoken text with no numbers or dates, so its audio is generated once per station and then reused. This replaces the plan to skip audio for Safe nights. The audio carries the forecast and the air-temperature caveat but not the evidence sentence, to save characters; the text next to it has the evidence sentence. Gujarati has text only.

**Alerts** go by email through SNS, once per station and morning, when the warned tier first appears or changes. The advisory in the email repeats the caveat that the reading is air temperature and ground frost can occur at higher readings.

**Estimated cost**, a few dollars at most per month: Lambda, DynamoDB, API Gateway, SNS and Scheduler are inside free tiers or cents; ECR for an image of about 1 GB uncompressed is cents; Polly neural is $16 per million characters, so at most about $1.50 a month if every night were a new text for every station.

## 2026-12-18: CloudFront is blocked on this account, so the API Lambda serves the site

The first deploy rolled back because CloudFront refused to create a distribution: "Your account must be verified before you can add new CloudFront resources. To verify your account, please contact AWS Support ... (Service: CloudFront, Status Code: 403)". We did not contact support and did not upgrade the account. Nothing else failed.

**What we did instead.** CloudFront is out of the template. The HTTP API Lambda serves the site: `GET /` (index.html), `GET /assets/{proxy+}` and `GET /config.json` from a `web/` folder packaged into the zip (staged by `scripts/stage_api_data.py`, called from `deploy.ps1`, like the JSON artifacts). Content types come from the file name, text is sent as text and everything else as base64, paths cannot leave the folder. The app and the API therefore share one address and one origin, so the app needs no CORS. `/config.json` answers with the address the request came to, so it is right whatever the API id is; `web/config.json` in git records the same values.

**Audio.** The S3 bucket stays private, with no public access and no website hosting, and holds only `audio/{sha256}.mp3`. `GET /audio/{sha256}.mp3` answers 302 to a presigned S3 link valid for 15 minutes. Only names that look like a 64-character hash plus `.mp3` are accepted. The API role can read `audio/*` and nothing else. Forecast items keep the S3 keys, and the forecast response adds `audio_urls` with the matching `/audio/...` paths. A request for a hash that does not exist redirects to an S3 error page, because the role has no list permission to tell "missing" from "forbidden"; this is harmless since hashes are not guessable.

**Cost of the change.** None worth counting: static files go through a Lambda (a few milliseconds per request), and API Gateway charges about $1 per million requests. There is no CDN caching, so heavy traffic would cost more; the cache headers let browsers cache assets for a day. If CloudFront is ever verified, the app can move there unchanged because it only uses relative URLs.

## 2026-12-18: Phase 2 deployed and verified

All three gates passed before the `phase-2-complete` tag:

1. **Parity.** Serve-path inputs equal the training rows (tolerance 1e-6) on about 90 station-days; the full suite (53 tests) ran again as the first step of every deploy.
2. **In-image model check.** The reference rows reproduce inside the Linux/Python 3.12 image with a maximum raw-quantile difference of 0.0 and no warned-tier change, so the 1e-9 allowance was not needed.
3. **Live invocation** (18 December 2026, 16:13 IST, before that evening's 18:00 run; the inputs are the same because the 6 PM rule only needs the 12Z and 18Z runs). Six stations written, none failed, 19 s billed including a 3 s cold start, 160 MB used. Churu: Watch at 71% (Frost possible 29%, just under the 30% trigger), median 4.7 °C, 80% range 3.0 to 8.0 °C; the other five stations Safe. A second invocation wrote nothing new ("already_issued") and sent no second alert.

Deployed addresses: the API and the site share one URL, written to `web/config.json`. Problems found and fixed on the way: the presigned audio link used S3's global endpoint, which does not work for an ap-south-1 bucket (now the regional endpoint is pinned); `teardown.ps1` deleted the image repository by hand, which confused SAM's companion stack (it now deletes the companion stack instead); `deploy.ps1` wrote a byte-order mark into `config.json` and mangled the ECR lifecycle policy JSON (both fixed).

**Cost.** Measured and estimated, per month: Lambda about 19 GB-seconds a day for the nightly run (free tier covers 400,000), API Gateway and DynamoDB cents, ECR about $0.10 for a 1 GB image, Polly neural about $0.07 for today's 12 files. Typical total under $1 a month; a worst case where all six stations warn every night and every text is new is about $3. The Budgets API shows $0.00 actual spend so far, but billing data lags by up to a day, and Cost Explorer is not enabled on this account (needs enabling in the console), so $0.00 should be read as "not yet billed". The console's Cost and usage page, viewed on the evening of 20 December 2026, showed $0.08 for December, all of it Amazon Polly (other services $0.00), with $159.92 of credits remaining; the console is the source of truth.

## 2026-12-18: The irrigation sentence was removed from the advisories

The frost advisories said "Light irrigation in the evening is commonly advised before a frost night; ask your local agriculture office...". `docs/SOURCES.md` has no source for it (no crop-specific or irrigation advice was found), so it was removed from the English, Hindi and Gujarati frost-tier templates. Advice content now follows `docs/SOURCES.md` only: frost forms on calm, clear nights, check fields at dawn, look for damage, and the air-temperature caveat. Nothing was added in its place. A test (`test_no_template_gives_unsourced_irrigation_advice`) fails if irrigation wording returns. No stored forecast contained the sentence (it only appears in the Frost possible and Frost likely texts, and today's items are Watch or Safe); the forecast image is rebuilt at the next deploy, so future frost-tier items use the shorter text. The earlier entry that mentions the sentence is left as history.

## 2026-12-18: The web app

**Plain files, no framework.** The app is HTML, CSS and JavaScript with no build step. Reason: the Lambda already serves a folder of files, nothing has to be compiled or kept in sync, and a farmer's phone downloads about 125 KB of our own files (about 30 KB gzipped; most of it is the three languages of text). The only library is Chart.js (MIT, vendored, pinned to 4.4.7), loaded only when the Replay screen opens.

**One address.** The app is served by the API Lambda next to the API, so it uses relative URLs and needs no CORS. Text files are gzipped when the browser asks (`Accept-Encoding`), which takes Chart.js from 205 KB to 70 KB and `/metrics` from 127 KB to 12 KB; JSON routes work with and without it (tested). Browsers cache the vendored library for a day and our own files for five minutes, so a redeploy shows quickly.

**Crops: chips, no selector.** The sourced advice is the same for mustard and cumin (we found no crop-specific temperature limits), so a crop selector would imply a difference we cannot support. Each place shows the crops it covers as chips, with a line saying the same advice applies to every crop listed.

**Honesty built into the screens.** The tier name is always written next to its colour and shape (circle, triangle, diamond, square); the colours were checked for colour-blind separation against the page background, and the amber tier is only used as a fill beside dark text because it is too light to read alone on paper. Every forecast shows how well that warning was tested next to it. Evidence wording says "tested" means enough cold spells to judge, not that it works. The Churu and Deesa note about the weather model running warm is on the Tonight screen, not only in these notes. A stale or missing forecast shows no number as current. The Accuracy screen shows the model catching fewer cold spells than the bias-corrected baseline in most rows, and the rows without Churu and Bikaner, where the model caught far fewer of the cold spells that happened.

**Advice text.** Short action sentences are shown first; the full advisory (the same text as the alert) is in an expander so the numbers and the evidence sentence appear once.

**Saved snapshot.** `web/assets/seed.json` (about 56 KB) is fetched from the live API by `scripts/build_seed.py`, nothing is typed in. It is under `assets/` because the API only serves `/`, `/assets/*` and `/config.json`. It can be days old, so it is always marked "Sample data, not live" and each forecast carries a "Sample, not live" label.

**Gujarati last.** Hindi and Gujarati UI text is drafted by Claude and listed in `data/advisories/TRANSLATION_STATUS.md`. Missing keys would fall back to English per key; none are missing, and a test fails if one is.

**Screenshots.** Headless Chrome refuses windows narrower than about 500 px, so pages are shown in a 390 px frame and cropped. Captures use a saved copy of the API output so they do not depend on timing; the figures were checked by eye.

## 2026-12-18: Web app redesign: pre-dawn look, desktop dashboard

The first version worked but was one narrow column even on a laptop, and the demo is recorded at 1920x1080. The redesign changed how the screens look and how they are laid out, not what they say: every caveat, the stale handling and all strings stayed, and the tests were extended rather than loosened.

**The look.** A deep indigo night sky over a field silhouette with a dawn glow, which is when frost happens and when the advice says to check the fields. The sky tint follows tonight's level at the selected place (calm blue for Safe, darker and warmer as the level rises, neutral slate when the forecast is out of date, so a stale page never looks like a warning). Everything below the sky is white cards on a frost-white page. One accent colour (dawn orange) marks focus and the current page.

**Colours, checked rather than eyeballed.** The four level colours stay the colour-blind-checked set. Re-validated with the palette checker: they pass on white and on the frost-white page, with a warning that amber is too light to read as text (2.2:1), so amber is only a fill next to dark text. On the night sky they fail (amber too light, blue and purple too dark), so a level colour is never drawn directly on the sky: in the hero it sits on a white card, and map markers sit on white discs. Text on the sky was checked against every tint at the top, bottom and the brightest point of the glow; the worst case is 4.97:1 (pale text over the Watch glow), above the 4.5:1 minimum. An earlier stronger glow failed (4.4:1), so the glow was kept at 38%.

**Type.** Anek for headings and the big numbers, because it is one family with true Latin, Devanagari and Gujarati designs, so the three languages look like one product. Noto Sans for body text, for the same reason. Both are loaded from Google Fonts with system fonts as fallback. Hindi and Gujarati headings get more line height (1.35) so their marks above and below the line do not touch the next line.

**The map.** On a laptop, Tonight shows a schematic map of the six places, drawn from their latitude and longitude with a degree grid, a north arrow and a 100 km scale. It deliberately has no borders or map tiles: we have not checked any boundary data, and a wrong border on an Indian map is worse than none. The map says it is schematic. A place whose forecast is out of date or missing is grey and says "out of date", never a level colour. The map fetches the six forecasts (about 2 KB each, gzipped); on a phone it is not shown and nothing extra is fetched.

**Everything that matters above the fold.** At 1920x1080 the place, date, level with its shape and name, most likely temperature and range, the chance bars with the 30% marker, what to do, the audio buttons, the evidence line and the air-temperature caveat are all visible without scrolling. The chance bars moved into the summary card to use space that was empty. When a place is Safe, the evidence line names the level it describes ("Watch warnings at Jodhpur: …"), because "tested on 12 cold spells" next to "Safe" would otherwise be unclear.

**Evidence screens grouped.** Replay and Accuracy are labelled together as "How much to trust this" in the navigation, so they read as the evidence behind the warning, not as extra features. Accuracy now starts with what the model does well, computed from `/metrics` when the page loads (no number is typed into the page), and the Limits list comes directly after it. The trade-off is one of the four tiles, not hidden further down. (An earlier version of these tiles added the three levels together, "179 vs 200" caught and "64 vs 202" false-alarm spells. That was removed on 19 December: totals across levels mix very different cold spells, and the rest of the project quotes one level at a time. See the entry below.)

**Logo.** The mark is a rising sun with a frost crystal in front. At 16 px the crystal turned into a smudge, so the browser icon is a simpler sun over the horizon, and the full mark is used in the header and the phone home-screen icon (`docs/figures/logo-sizes.png` shows both at 16, 32 and 180 px). The browser tab title is now fixed ("Aagahi | Cold-night warning for farmers") instead of changing per screen.

**Fast web deploy.** `scripts/deploy_web.ps1` runs the tests, stages the data and web files, and replaces only the API function's code. It does not touch the stack, permissions, schedule, the forecast container or the alert subscription, so it needs no alert email and takes about a minute. CloudFormation does not know about that upload, but it uploads the same files SAM would, so the next full `deploy.ps1` run puts the stack's record back in line. Full deploys are still used for anything outside `web/` and the API code.

**Header and Tonight polish (kept as one commit so it can be reverted alone).** The header is now a slim row: a small mark (a link to Tonight, labelled "Aagahi, go to Tonight"), the screens and the language switch. On Tonight the hero carries the full name, "Aagahi आगाही" with the tagline, above the place name; on the other screens the header shows the name next to the mark. To keep everything important visible at 1920x1080, the "Tonight's cold-night forecast" line is kept for screen readers only on wide screens (the tagline and date line say the same). The model version ("pooled/medium") meant nothing to a farmer on Tonight, so it moved to small print on About. The cards below the hero are two stacks, each card as tall as its content, so no card has an empty bottom.

**Header and hero fix (one more revertable commit).** Two copies of the name (a bare mark in the header, the name in the hero) read as two brands. Now the header carries one lockup on every screen: the mark, "Aagahi" with "आगाही", and the tagline in small type under it on desktop (mark and name only on a phone). The whole lockup is the link to Tonight. The Tonight hero starts with the place name again, with the "Tonight's cold-night forecast" line and the earlier type sizes restored; the summary card still ends at 830 px in English at 1920x1080 (913 Hindi, 942 Gujarati). The big temperature uses proportional figures, because tabular figures left a wide gap before the decimal point in "4.7". The frost-crystal pattern was halved to 3.5% opacity: with the pattern counted, the old 7% dropped pale text to 4.23:1 at the brightest point of the Watch glow; at 3.5% the worst case is 4.56:1, and where the hero text actually sits it is at least 9.97:1. The English tagline now says "cumin (jeera)"; the Hindi and Gujarati taglines already used the everyday word for cumin (जीरा, જીરું).

## 2026-12-19: Accuracy tiles show one level at a time, and a forecast is current until 09:00 IST on its date

**Tiles.** The "What it does well" tiles on Accuracy no longer show numbers added across the three levels. The caught and false-alarm tiles now list each level (Watch, Frost possible, Frost likely) with the model against bias-corrected JMA, read from `/metrics` when the page loads, each labelled "Across the six places, with each winter held out". Caught: 110 vs 118, 45 vs 52, 24 vs 30. False-alarm spells: 35 vs 104, 23 vs 57, 6 vs 41 (these equal the first table in [model_results.md](model_results.md)). The trade-off message stays: the model catches fewer cold spells at every level, for far fewer false alarms. A test fails if a summed field comes back, and checks the values against `metrics.json`. The Hindi and Gujarati strings (`well_scope`, `well_caught_mixed`) are Claude drafts, listed with the other screen text for proofreading.

**When a forecast is stale.** The API decides at read time. Before: a forecast was current from its issue (18:00 IST the evening before) until 18:30 IST on its target date, when the next night's forecast became due, so the morning's forecast still read as current all through the day after its dawn, and was never "out of date" at 2 AM. Now: a forecast is current until 09:00 IST on its target date and stale after that, because by then the cold morning it was for is over. A forecast the nightly run marked stale is stale at any time, a missing one is "none", and the app shows no number as current for either. The consequence is that between 09:00 and the 18:00 run the app shows "Out of date" for every place; this is intended, since the next forecast does not exist yet. `/health` is not affected by the time of day: it reports whether the nightly run happened (each station's newest forecast is for the date expected, with 30 minutes of grace after 18:00), and each station row now says `run_complete`, next to its `freshness`. Tests cover 20:00 the evening before (current), 02:00 and 08:59 on the target date (current), 09:00 and 10:00 (stale), the day after (stale), a stored-stale item, and a missing item.

## 2026-12-19: "Not current" is split into "past" and "stale"

Showing "Out of date" for every place from 09:00 until the 18:00 run looked like a fault, but it is an expected gap: the morning a forecast was for is over, and the next one does not exist yet. The API now returns four states. **current**: until 09:00 IST on the target date. **past**: after that, until 18:30 IST, when tonight's run is due; this is not an error. **stale**: after 18:30 IST there is still no item for the next target date (the nightly run was missed), or the stored item is marked stale; this is a failure. **none**: no item. `/health` stays "ok" for current and past and is "degraded" only for stale or none (the earlier `run_complete` field is gone, since freshness now says the same thing). In the app, "past" gets a calm blue sky, an info banner ("This forecast was for the morning of 19 December. Tonight's forecast arrives at about 18:00 IST."), and neutral "waiting for tonight" map markers; the old forecast sits only inside a collapsed block labelled "past". Neither past nor stale shows any tier, number, band or probability as current. Stale keeps the stronger yellow warning. Python tests cover all four states at 20:00, 02:00, 08:59, 09:00, 14:00, 18:29, 18:31 IST and a missing item; the web tests check that a past forecast never produces a tier marker.

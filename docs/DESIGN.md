# Aagahi: design and defence

This document explains why Aagahi is built the way it is, what it claims, and what it does not. Every number here is copied from a results file in this repository: [model_results.md](model_results.md), `data/artifacts/metrics.json`, `data/artifacts/evidence_labels.json`, `data/artifacts/replay.json`, [station_data.md](station_data.md), [data_coverage.md](data_coverage.md) or the dated entries in [DECISIONS.md](DECISIONS.md). Where a result is a count of cold spells, it is stated for one level at a time and is never added across levels.

## 1. Why this problem

Mustard and cumin (jeera) are winter crops in western Rajasthan and north Gujarat, and a cold night can hurt them. A farmer needs one thing the evening before: will tomorrow morning be cold enough to act on, and how sure is that? Aagahi gives a forecast of the lowest air temperature with an honest range, a plain warning at three levels (Watch 6 °C or lower, Frost possible 4 °C or lower, Frost likely 2 °C or lower), short advice, Hindi and English audio, and an email alert. The levels are assumptions: no crop-specific damage temperature for cumin or Indian mustard could be cited ([SOURCES.md](SOURCES.md)), and the numbers are air temperature, so ground frost can occur at higher readings.

## 2. Why stations, not districts

The project started with six districts. The data said that would not work: the six original points had no frost in nine winters. ERA5 never fell to 6 °C at any of them, and thermometers at Deesa, Bhuj and Rajkot never reached 4 °C ([data_coverage.md](data_coverage.md)). A frost warning could not have been learned or tested there. The scope moved to places that get cold, and to the thermometer's own dawn minimum as the target.

There is a second reason. A grid cell averages over local cold hollows. At Churu, ERA5 reads 3.16 °C warmer than the thermometer on average and 4.8 °C warmer on the coldest tenth of mornings; at Naliya the figures are 5.1 °C and 7.0 °C ([station_data.md](station_data.md)). So the model is given each station's identity and learns that station's offset from the station's own record. The price is stated plainly in the app and the README: **a place with no thermometer history cannot be served.**

Deployed: Churu, Bikaner, Jaisalmer, Jodhpur, Barmer, Deesa. Training only: Naliya, Bhuj.

## 3. Data choices

- **The target is the 08:30 IST minimum report.** NOAA's daily summary counts its day in UTC and, where no minimum was reported, rebuilds one from readings that can include the following night: at Churu on 6 January 2019 it gives 7.4 °C, read at 02:30 IST on the 7th, while the morning report for the 6th was 9.0 °C. It disagrees with the morning report by more than 1 °C on up to 6.8% of mornings. The target is therefore the minimum group in the 03:00 UTC (08:30 IST) hourly report. Where there is none, the morning is left missing.
- **Forecast inputs come from the Previous Runs API only.** It says how old each value is. The Historical Forecast API stitches together the first hours of each new model run, so its value for tomorrow morning was made after our advisory would already have gone out; training on it would look accurate and fail in real use.
- **No lookahead.** Only the 17:30, 23:30 and 05:30 IST forecast hours are used (12:00, 18:00 and 00:00 UTC, where an archived value matches one model run exactly). `scripts/verify_lead_time.py` compared 48 archived values from 8 dates in 2026 with single model runs: 42 matched a run published before 6 PM, and the other 6 could not be matched because those runs are not archived.
- **The issue-time rule.** The forecast is issued at 18:00 IST. Recent temperature comes from ERA5 lagged 7 days, never from the station (the station archive is months behind, so it will not exist at forecast time). The station reading is only ever the target. Every model input can be fetched live; the serve path is checked against the training table (about 90 station-days, tolerance 1e-6) by `tests/test_serve_parity.py`.
- **Nothing is invented.** If an input is missing, that station gets no new forecast; its last good item is marked stale and the app shows no number as current.

## 4. The model and calibration

- LightGBM quantile regression on JMA GSM forecasts, ERA5 lagged 7 days and station identity. One **pooled** model, not one per station: every fold's own cross-validation preferred it at the medium setting (8 leaves, 300 rounds, at least 30 mornings per leaf), because a single station has too few cold mornings to learn from alone.
- **Calibration** is fitted on out-of-fold training predictions: within each fold, each training winter is predicted by a model that left it out, and where each observed minimum fell in its forecast distribution stretches or shrinks every later forecast. The same mapping produces both the intervals and the level probabilities, so they cannot disagree. The test winter is never used. Calibration moved 80% interval coverage from 0.708 to 0.807 in the leave-one-winter-out run ([model_results.md](model_results.md)).
- A level is **warned at 30%** probability. This was fixed before any result and was not tuned. It leans towards catching cold spells at the price of false alarms.

## 5. Validation design

Evaluation was fixed before modelling ([DECISIONS.md](DECISIONS.md)):

- **Leave one winter out** over nine winters, so each winter is predicted by a model that never saw it. Family, settings and calibration are chosen inside each fold from its training winters only.
- **Final test:** trained on 2016-17 to 2022-23, tested once on 2023-24 and 2024-25 (1,401 mornings), after everything else was fixed.
- Leave-one-station-out and both together were also specified; every result is shown with and without Churu and Bikaner, per station, per level.
- **Spells, not just mornings.** A cold spell is a run of consecutive cold mornings (a gap of up to 3 days does not split it), so one long cold wave cannot inflate the counts. A false-alarm spell is a run of warned mornings with no cold morning.
- **Evidence labels** per station and level come from the leave-one-winter-out evaluation only: *tested* means at least 10 distinct cold spells over at least 3 winters, *thin* at least one, *untested* none. The app shows the label next to every forecast. "Tested" does not mean the warning works.
- **Replay.** Ten real nights were chosen by a rule fixed before any model was trained (the rule text is in `data/artifacts/replay.json` and in the Replay screen) and are shown as they came out, misses and false alarms included. Across them, Watch: 6 hits, 3 misses, 1 false alarm; Frost possible: 4 hits, 2 misses, 2 false alarms, 2 correct no-warnings; Frost likely: 3 hits, 2 misses, 5 correct no-warnings. One exception is recorded: predictions for Churu on 13 to 18 January 2023 had already been printed in a timing run before the replay script was committed; the nights were fixed before that run and none was changed after it.

## 6. Results, with their limits

Across the six places, with each winter held out (5,587 mornings): mean absolute error 1.24 °C for the model, 1.71 °C for bias-corrected JMA and 1.97 °C for raw JMA. In the final test (1,401 mornings): 1.30, 1.66 and 1.90 °C. Brier scores are lower (better) for the model at all three levels in both evaluations (leave-one-winter-out Watch 0.036 against 0.049 and 0.062; final test Watch 0.034 against 0.041 and 0.047).

Cold spells caught and false-alarm spells at the 30% trigger, across the six places, with each winter held out, one level at a time:

| Level | Cold spells | Aagahi: caught / false-alarm spells | Bias-corrected JMA: caught / false-alarm spells |
| --- | --- | --- | --- |
| Watch | 163 | 110 / 35 | 118 / 104 |
| Frost possible | 70 | 45 / 23 | 52 / 57 |
| Frost likely | 38 | 24 / 6 | 30 / 41 |

**The limits are part of the result.**

- The model is more accurate and far more selective, but it is **not better at catching cold spells** at the 30% trigger. Lowering the trigger to 10% catches more at the cost of many more false alarms (Watch, same scope: 141 caught and 106 false-alarm spells at 10%, against 110 and 35 at 30%); that is a descriptive result and the product stays at 30%.
- **It works at Churu.** Churu: Watch caught 81 of 93 spells (14 false-alarm spells), Frost possible 43 of 58 (17), Frost likely 24 of 35 (6).
- **It is weak elsewhere.** Without Churu and Bikaner, with each winter held out, Watch caught 15 of 42 spells for the model against 27 of 42 for bias-corrected JMA, with 7 against 62 false-alarm spells; the colder levels have almost no spells to test on. In the final test at those four places, Watch caught 0 of 10. Bikaner Frost possible caught 1 of 10; Jaisalmer Watch 11 of 26; Jodhpur Watch 4 of 12. Barmer and Deesa: thin or untested.
- **The weather model may be drifting.** JMA's raw minimum minus ERA5 in winter 2025-26 was higher than in any of nine earlier winters at Churu, Deesa, Jodhpur and Bhuj, and in 1 November to 12 December 2026 Churu and Deesa were again at the warm end (eighth highest of nine). This compares JMA with ERA5, not with a thermometer, because NOAA's files stop in August 2025. If JMA also ran warm against thermometers, forecasts there are too warm and cold mornings are more likely to be missed. Nothing was adjusted for it.
- Aagahi shows a warm-bias note at Churu and Deesa for this reason.

## 7. The serverless AWS design and its cost

See the diagram and the service table in the [README](../README.md); live evidence is in [aws_evidence.md](aws_evidence.md).

- **EventBridge Scheduler** starts `aagahi-forecast` (a Lambda container image, 1,024 MB, 120 s timeout) at 18:00 Asia/Kolkata. It makes two Open-Meteo calls (one Previous Runs, one ERA5, all six stations each), refuses any station whose grid cell differs from training, writes one DynamoDB item per station and morning, makes Polly audio, and publishes SNS alerts once per station and morning. If any station fails the Lambda raises so Scheduler retries, and stations already written are not duplicated.
- **Reading** goes through an HTTP API to `aagahi-api` (python3.12, 256 MB), which serves the JSON routes, the web page and 15-minute links to private S3 audio. One address means no CORS.
- **Nothing runs all day, and there is no NAT gateway.** Measured on 18 December 2026 (16:13 IST): six stations written, none failed, 19 s billed including a 3 s cold start, 160 MB used. Estimated cost: typically under $1 a month; a worst case in which all six stations warn every night with all-new audio text is about $3 (Polly neural is the part that grows). The AWS Budgets figure shown in [aws_evidence.md](aws_evidence.md) is "not yet billed" as much as "cheap", because billing lags and Cost Explorer is not enabled on the account. The console's Cost and usage page showed $0.08 for December 2026 on the evening of 20 December, all of it Amazon Polly.
- **Blocked services, and what we did.** CloudFront refused to create a distribution (account not verified) and Amazon Translate returned a subscription error. We did not upgrade the account or contact support. The API Lambda serves the site, and the Hindi and Gujarati text was drafted by Claude.
- Open-Meteo is free for non-commercial use only, which fits a hackathon prototype but not a commercial service.

## 8. What is deliberately not claimed

- That the warning levels are validated damage thresholds, or that any advice is crop-specific (the sourced advice is the same for mustard and cumin).
- That Aagahi catches more cold spells than a simple baseline. It does not.
- That any place other than Churu is well supported, or that "tested" means "works".
- That the model works at a new place, or in winter 2026-27 in the same way as in the past nine winters (drift, section 6).
- That ground frost is forecast: the numbers are air temperature in a weather shelter.
- That the Hindi and Gujarati text is right. It is a Claude draft that needs native-speaker and agronomist review.
- That the demo's live numbers are tested numbers: a live forecast is one night; the evidence is in the tables above.

## 9. What I would do next

1. Check the model against station readings for 2025-26 and 2026-27 as soon as NOAA publishes them, before trusting the evidence labels for the current winter.
2. Collect real thermometer data at a few more cold places so more levels move from untested to tested; without it the weak places stay weak.
3. Make the trigger a product decision with farmers and extension officers, on training folds, instead of a fixed 30%.
4. Have Hindi and Gujarati speakers and an agronomist proofread and source the advice.
5. Move the site to CloudFront if the account is ever verified (the app only uses relative URLs), and replace the Open-Meteo dependency before any commercial use.

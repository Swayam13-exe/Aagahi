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

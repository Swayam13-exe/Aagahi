# Submission writeup (draft)

Live: https://1uqqrlj7sl.execute-api.ap-south-1.amazonaws.com · Code: this repository · Team Cold Start (solo)

## Aagahi: a cold-night warning farmers can check before trusting

In western Rajasthan and north Gujarat, one cold night can hurt a mustard or cumin crop, but the forecasts farmers can reach describe a 25 km grid, not the cold hollow around their own thermometer. At Churu, the ERA5 reanalysis reads 3.2 °C warmer than the thermometer on average. I built Aagahi for that gap.

Every evening at 18:00 IST, Aagahi forecasts the next morning's lowest air temperature at six places, with an 80% range and the chance of reaching three levels: Watch (6 °C or lower), Frost possible (4 °C) and Frost likely (2 °C). It warns at 30% or more, gives short advice in English, Hindi and Gujarati, speaks it in Hindi and English, and emails an alert. Beside every warning it shows how many real cold spells that warning has been tested on.

I report the weaknesses next to the strengths. Across the six places, with each winter held out, the average error is 1.24 °C, against 1.71 °C for bias-corrected JMA. Across the six places, with each winter held out, Frost likely caught 24 of 38 cold spells with 6 false-alarm spells, while bias-corrected JMA caught 30 with 41: the model is more selective, not better at catching. At Churu, Watch caught 81 of 93 cold spells. Away from Churu it is weak, and a place with no thermometer history cannot be served.

AWS runs all of it, with nothing on all day: EventBridge Scheduler starts a Lambda container image that writes DynamoDB, makes Hindi and English audio with Polly (stored in private S3), and sends SNS alerts. An HTTP API in front of a second Lambda serves the page and the data. CloudFront and Translate were blocked on my account, so I did not use them.

I built it with Claude Code. The Hindi and Gujarati text is a Claude draft that no native speaker has checked yet. Data: Open-Meteo (CC BY 4.0), ERA5 (Copernicus) and NOAA.

## What the demo video must show

1. The live address in the browser bar, and the Tonight screen at 1920x1080 with Churu, its level and temperature read from the screen at recording time.
2. The Hindi audio playing, audibly.
3. The map or station chips switching to a Safe place, and the line saying Safe does not mean frost is impossible.
4. The evidence line next to the Churu warning (tested, spells caught, false-alarm spells).
5. Replay: the 14 January 2023 miss at Churu and one false alarm (21 December 2024 at Churu).
6. Accuracy: the "What it does well" tiles with the Limits list directly beneath.
7. AWS console: the Scheduler schedule (18:00 Asia/Kolkata), the Lambda function (container image), DynamoDB items, and the CloudWatch log of a scheduled run, with no account ID or e-mail address visible.
8. The limits said aloud, with each figure's scope and per-level numbers only.
9. A spoken mention of Claude Code and the Hindi and Gujarati text being a draft.
10. A running time under 2 minutes 45 seconds.

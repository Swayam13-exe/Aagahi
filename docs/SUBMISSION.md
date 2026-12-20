# Submission writeup

Live: https://1uqqrlj7sl.execute-api.ap-south-1.amazonaws.com · Video: https://youtu.be/JquYlCnqU6g · Code: this repository · Team Cold Start (solo)

## Aagahi: a cold-night warning farmers can check before trusting

In western Rajasthan and north Gujarat, one cold night can hurt a mustard or cumin crop, but the forecasts available online describe grid squares tens of kilometres wide, not the cold hollow around a farmer's own thermometer. At Churu, the ERA5 reanalysis reads 3.2 °C warmer than the thermometer on average. I built Aagahi for that gap.

Every evening at 18:00 IST, Aagahi forecasts the next morning's lowest air temperature at six places, with an 80% range and the chance of reaching three levels: Watch (6 °C or lower), Frost possible (4 °C) and Frost likely (2 °C). It warns at 30% or more, gives short advice in English, Hindi and Gujarati, speaks it in Hindi and English, and emails an alert. Beside every warning it shows how many real cold spells that warning has been tested on.

I report the weaknesses next to the strengths. Across the six places, with each winter held out, the average error is 1.24 °C, against 1.71 °C for bias-corrected JMA. Across the six places, with each winter held out, Frost likely caught 24 of 38 cold spells with 6 false-alarm spells, while bias-corrected JMA caught 30 with 41: the model is more selective, not better at catching. At Churu, Watch caught 81 of 93 cold spells. Away from Churu it is weak, and a place with no thermometer history cannot be served. A Replay screen shows ten real past nights, including a missed warning (Churu, 14 January 2023) and a false alarm (Churu, 21 December 2024).

AWS runs all of it, with nothing on all day. Amazon EventBridge Scheduler starts an AWS Lambda container image (in Amazon ECR) that writes Amazon DynamoDB, makes Hindi and English audio with Amazon Polly (stored in private Amazon S3) and sends Amazon SNS alerts. Amazon API Gateway in front of a second Lambda serves the page and the data, and Amazon CloudWatch holds the run logs. CloudFront and Translate were blocked on my account, so I did not use them.

I built it with Claude Code, and used Claude Code with ffmpeg to edit the demo video; the narration is my own voice. The Hindi and Gujarati text is a Claude draft that no native speaker has checked yet. Data: Open-Meteo (CC BY 4.0), ERA5 (Copernicus) and NOAA.

## What the demo video must show

This is a checklist, not part of the form text.

1. The live address in the browser bar, and the Tonight screen at 1920x1080 with Churu, its level and temperature read from the screen at recording time.
2. The Hindi audio playing, audibly.
3. The map or station chips switching to a Safe place, and the line saying Safe does not mean frost is impossible. If every place is Safe, show the Safe state and its note on Tonight instead of switching places.
4. The evidence line next to the Churu warning (tested, spells caught, false-alarm spells).
5. Replay: when Tonight is Safe, the 17 January 2023 Churu replay card shows what a warning looks like; also the 14 January 2023 miss and the 21 December 2024 false alarm at Churu.
6. Accuracy: the "What it does well" tiles with the Limits list directly beneath.
7. AWS console: the Scheduler schedule (18:00 Asia/Kolkata), the Lambda function (container image), DynamoDB items, and the CloudWatch log of a scheduled run, with no account ID or e-mail address visible.
8. The limits said aloud, with each figure's scope and per-level numbers only.
9. The AI tools used and the draft status of the Hindi and Gujarati text are stated in the writeup and the README, not in the video.
10. A running time under 3 minutes (the recorded video runs 2:48).

# Demo script (estimated about 2:38 with pauses, hard limit 2:45)

Spoken words are in plain text. Values on the live site (scene 2, and the CloudWatch line in scene 4) are read off the screen at recording time: they stay fixed until the next 18:00 IST run, so check them against the screen before you record and never say a live number you cannot see. The Replay numbers and the accuracy figures are fixed and come from the repository's results files.

Pace: about 2.3 words a second. Spoken words per scene: 1: 23, 2: 63 (plus about 6 s of Hindi audio), 3: 101, 4: 59, 5: 47, 6: 36; 329 in all, about 2:23 of speech plus 6 s of audio, so about 2:29 before the clicks between screens; with about 9 s of clicks and pauses, about 2:38 in all. Scenes 3 and 5 run about 4 s and 2 s over their windows at 2.3 words a second; the pauses absorb it, or read them a little faster (about 2.5 words a second).

## 1. The problem (0:00 to 0:10, 10 s)

*Screen: the Tonight page, Churu selected, the header lockup visible.*

"A cold night can hurt mustard and cumin, but forecasts describe a wide grid, not a farmer's own cold hollow. This is Aagahi."

## 2. Live on Tonight, Safe (0:10 to 0:46, 36 s)
*Screen: Tonight, Churu selected, no scrolling. Read the values off the screen at recording time; they stay fixed until the next 18:00 IST run.*
"This is the live site: Churu, for the morning of 20 December. Safe, which means no level reached a 30% chance; it does not mean frost is impossible. Most likely lowest temperature 7.6 degrees, four times out of five between 5.3 and 9.9. Served by API Gateway and Lambda, from DynamoDB. Now the Hindi audio."
*Click "Play in Hindi", let it play about 6 seconds, then say:* "Spoken advice, for people who would rather listen."

## 3. Replay: what a warning looks like (0:46 to 1:26, 40 s)
*Screen: Replay. Open "View as forecast card" on 17 January 2023 (Churu), go back, then scroll to the 14 January 2023 and 21 December 2024 night cards.*
"Tonight is Safe, so here is what a warning looks like, from a real past night. This is a replay, not live. Churu, 17 January 2023, forecast by a model that had never seen that winter: Frost likely, 65 percent. It forecast 0.8 degrees; the thermometer read minus 2.7. All three levels warned, and all three happened. Not every night is a hit. 14 January 2023, the start of that cold wave: forecast 6.7, observed minus 0.7. Only Watch was warned; Frost possible was missed. And a false alarm: 21 December 2024, Frost possible warned, and the morning stayed at 6.7."

## 4. AWS evidence (1:26 to 1:56, about 25 s of speech, the clicks between tabs take the rest)

*Screen: browser tabs prepared in this order. Keep every ARN line off screen (see the checklist).*

"Nothing here runs all day. EventBridge Scheduler fires at 18:00 India time. It starts this Lambda, a container image. The forecast lands in DynamoDB, one item per place. And CloudWatch shows the scheduled run: [CONFIRM ON SCREEN: six written, none failed, or already issued]. Polly audio goes to a private S3 bucket, and an HTTP API serves the page."

*Show, in order: Scheduler schedule (18:00, Asia/Kolkata), Lambda configuration (image, 1024 MB), DynamoDB items tab, CloudWatch log line with the scheduled run's start time.*

## 5. The limits (1:56 to 2:14, 18 s)
*Screen: Accuracy, the "What it does well" tiles with the Limits list under them.*
"Across the six places, with each winter held out, Frost likely caught 24 of 38 cold spells with 6 false-alarm spells, against 30 caught with 41 for the baseline: more selective, not better at catching. It works at Churu, is weak elsewhere, and the levels are assumptions."

## 6. Closing (2:14 to 2:30, 16 s)

*Screen: Tonight again, then the header lockup.*

"Aagahi tells mustard and cumin farmers how cold tomorrow's dawn will be, and how far to trust the warning. Built on AWS for Winter Hacks by team Cold Start. Open the link and try it today."

Total: scenes end at 2:30; with about 8 s of pauses and clicks, about 2:38 (hard limit 2:45), which leaves about 7 s under the 2:45 limit. If a dry run is over, read scenes 3 and 5 faster or trim words there, not scenes.

## Rules for every number you say

- An accuracy figure is said with its scope in the same sentence: "across the six places, with each winter held out" for the all-place rows, "at Churu" for the Churu rows.
- One level at a time. Never add caught spells or false alarms across levels.
- Figures in this script and where they come from (all in [model_results.md](model_results.md) unless noted):

| Said in the script | Source |
| --- | --- |
| Frost likely: 24 of 38 cold spells caught, 6 false-alarm spells (across the six places, each winter held out) | Primary 1, leave one winter out |
| Churu Watch: 81 of 93 cold spells caught, 14 false-alarm spells | per-station table, churu |
| 14 January 2023 at Churu: forecast 6.7, observed -0.7, Watch warned at 41%, Frost possible 11% | `data/artifacts/replay.json` |
| 17 Jan 2023 Churu: Frost likely 65%, forecast 0.8, observed -2.7; all three levels warned and hit | `data/artifacts/replay.json` |
| Baseline (bias-corrected JMA) Frost likely: 30 caught, 41 false-alarm spells, against the model's 24 caught, 6 false-alarm, from 38 spells (across the six places, each winter held out) | Primary 1, leave one winter out |
| 21 December 2024 at Churu: forecast 3.5, observed 6.7, Watch and Frost possible false alarms | `data/artifacts/replay.json` |

If a limit is asked about, the safe extra facts are: Bikaner Frost possible caught 1 of 10 cold spells; in the final test at the four places other than Churu and Bikaner, Watch caught 0 of 10; new places without thermometer history cannot be served.

## Recording checklist

- [ ] Record the screen before 09:00 IST on 20 Dec, or after 18:30 IST on 20 Dec; between 09:00 and 18:30 the Tonight page is in the 'past' state. If you record after 18:30 on 20 Dec, the 21 December forecast replaces the values in scene 2, so read them off the screen again. The voice-over can be recorded at any time.
- [ ] Time is after 18:30 IST on 19 December and `scripts/aws_evidence.ps1` was re-run, so the CloudWatch evidence and the DynamoDB 20 December items are real (see the command in the README).
- [ ] Screen 1920x1080, browser zoom 100 to 110%, full-screen or a clean window.
- [ ] Hide bookmarks bar, extensions, other tabs and any profile picture or name. Turn off notifications and mail pop-ups.
- [ ] Mic check: record 10 s, play it back, no clipping, no room echo, fan or keyboard noise off.
- [ ] Hindi audio check: speakers audible in the recording (play it once before recording; the audio link is short-lived, so reload the page first).
- [ ] No account ID or e-mail address on screen. Create an AWS account alias first (IAM, Account alias) so the console navbar shows the alias and not the account ID; check the navbar before recording. Lambda, DynamoDB and Scheduler overview pages show ARNs that contain the account ID: scroll or zoom so those lines are off screen, or blur them in editing. Never open the SNS subscription page (it shows the e-mail address) or Billing.
- [ ] Region shows Asia Pacific (Mumbai) ap-south-1 in each console tab.
- [ ] Open the four console tabs (Scheduler, Lambda, DynamoDB, CloudWatch) in the order of scene 4 before you start.
- [ ] Put the live URL at the top of the YouTube description.
- [ ] Do a dry run with a timer; trim words, not scenes, if over 2:45.
- [ ] After recording, watch the whole video once at full screen, looking only for an account ID, an e-mail address or a name you did not intend to show.

# Demo script (target 2:20, hard limit 2:45)

Spoken words are in plain text. **[LIVE: ...]** marks a value you read off the screen at recording time, after 18:30 IST on 19 December, when the first fully automatic run should have written the 20 December forecasts. Never say tonight's numbers from memory, and never say a live number you cannot see on screen. The Replay numbers and the accuracy figures are fixed and come from the repository's results files.

Pace: about 2.3 words a second. Each scene's word count is below its heading.

## 1. The problem (0:00 to 0:10, 10 s, about 22 words)

*Screen: the Tonight page, Churu selected, the header lockup visible.*

"A cold night can hurt mustard and cumin, but forecasts describe a wide grid, not a farmer's own cold hollow. This is Aagahi."

## 2. Live on Tonight: Churu and the Hindi audio (0:10 to 0:50, 40 s, about 75 spoken words plus 8 s of audio, so read briskly)

*Screen: Tonight at 1920x1080. Point with the mouse at each thing as you name it. Do not scroll.*

"This is the live site. Churu, for the morning of [LIVE: date]. The level is [LIVE: level name], with a [LIVE: chance of the first warned level]% chance of reaching [LIVE: temperature level, e.g. 6 °C or lower]. Most likely lowest temperature [LIVE: median] °C, four times out of five between [LIVE: low] and [LIVE: high]. The advice: [LIVE: read the "What to do" sentence]. Next to it, how well this warning has been tested: at Churu, Watch caught 81 of 93 cold spells, with 14 false-alarm spells. Now the Hindi audio."

*Click "Play in Hindi". Let it play about 8 seconds, then talk over it:*

"Spoken advice, for people who would rather listen."

*If Churu is Safe on the day: say "Safe", read the note on screen ("Safe means no level reached a 30% chance; it does not mean frost is impossible"), and say the Watch evidence line instead; the scene still works.*

## 3. Replay: the honest miss and a false alarm (0:50 to 1:25, 35 s, about 72 words)

*Screen: Replay. Scroll so the chart and the first night card are visible, then the 21 December 2024 card.*

"Replay shows ten real past nights, forecast by a model that had never seen that winter. Churu, 14 January 2023, the start of the worst cold wave: forecast 6.7 degrees, thermometer minus 0.7. Only Watch was warned, at 41 percent; Frost possible, at 11 percent, was missed. Three days later it warned all three levels, rightly. A false alarm: Churu, 21 December 2024. Watch and Frost possible warned, forecast 3.5, and the morning stayed at 6.7."

## 4. AWS evidence (1:25 to 1:55, 30 s, about 50 words, the clicks between tabs take the rest)

*Screen: browser tabs prepared in this order. Keep every ARN line off screen (see the checklist).*

"Nothing here runs all day. EventBridge Scheduler fires at 18:00 India time. It starts this Lambda, a container image. The forecast lands in DynamoDB, one item per place. And CloudWatch shows the scheduled run: [CONFIRM ON SCREEN: six written, none failed, or already issued]. Polly audio goes to a private S3 bucket, and an HTTP API serves the page."

*Show, in order: Scheduler schedule (18:00, Asia/Kolkata), Lambda configuration (image, 1024 MB), DynamoDB items tab, CloudWatch log line with the scheduled run's start time.*

## 5. The limits (1:55 to 2:10, 15 s, about 33 words)

*Screen: Accuracy, the "What it does well" tiles with the Limits list under them.*

"Across the six places, with each winter held out, Frost likely caught 24 of 38 cold spells, with 6 false-alarm spells. It works at Churu, is weak elsewhere, and the levels are assumptions."

## 6. Closing (2:10 to 2:20, 10 s, about 24 words)

*Screen: Tonight again, then the header lockup.*

"Aagahi: a warning that shows how far to trust it. Built solo on AWS with Claude Code; the Hindi and Gujarati text needs proofreading."

Total about 2:20, which leaves about 25 s for pauses and clicks under the 2:45 limit.

## Rules for every number you say

- An accuracy figure is said with its scope in the same sentence: "across the six places, with each winter held out" for the all-place rows, "at Churu" for the Churu rows.
- One level at a time. Never add caught spells or false alarms across levels.
- Figures in this script and where they come from (all in [model_results.md](model_results.md) unless noted):

| Said in the script | Source |
| --- | --- |
| Frost likely: 24 of 38 cold spells caught, 6 false-alarm spells (across the six places, each winter held out) | Primary 1, leave one winter out |
| Churu Watch: 81 of 93 cold spells caught, 14 false-alarm spells | per-station table, churu |
| 14 January 2023 at Churu: forecast 6.7, observed -0.7, Watch warned at 41%, Frost possible 11% | `data/artifacts/replay.json` |
| 17 January 2023 at Churu: all three levels warned and hit | `data/artifacts/replay.json` |
| 21 December 2024 at Churu: forecast 3.5, observed 6.7, Watch and Frost possible false alarms | `data/artifacts/replay.json` |

If a limit is asked about, the safe extra facts are: Bikaner Frost possible caught 1 of 10 cold spells; in the final test at the four places other than Churu and Bikaner, Watch caught 0 of 10; new places without thermometer history cannot be served.

## Recording checklist

- [ ] Time is after 18:30 IST on 19 December and `scripts/aws_evidence.ps1` was re-run, so the CloudWatch evidence and the DynamoDB 20 December items are real (see the command in the README).
- [ ] Screen 1920x1080, browser zoom 100 to 110%, full-screen or a clean window.
- [ ] Hide bookmarks bar, extensions, other tabs and any profile picture or name. Turn off notifications and mail pop-ups.
- [ ] Mic check: record 10 s, play it back, no clipping, no room echo, fan or keyboard noise off.
- [ ] Hindi audio check: speakers audible in the recording (play it once before recording; the audio link is short-lived, so reload the page first).
- [ ] No account ID or e-mail address on screen. The console's top-right menu shows the account: do not open it. Lambda, DynamoDB and Scheduler overview pages show ARNs that contain the account ID: scroll or zoom so those lines are off screen, or blur them in editing. Never open the SNS subscription page (it shows the e-mail address) or Billing.
- [ ] Region shows Asia Pacific (Mumbai) ap-south-1 in each console tab.
- [ ] Open the five console tabs in the order of scene 4 before you start.
- [ ] Do a dry run with a timer; trim words, not scenes, if over 2:45.
- [ ] After recording, watch the whole video once at full screen, looking only for an account ID, an e-mail address or a name you did not intend to show.

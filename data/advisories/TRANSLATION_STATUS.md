# Translation status

Amazon Translate is blocked on this AWS account (`SubscriptionRequiredException` in ap-south-1,
ap-southeast-1 and us-east-1), so the Hindi (`templates_hi.json`) and Gujarati
(`templates_gu.json`) strings were **drafted by Claude, not machine-translated**. Nobody who
reads these languages has proofread them yet. Please proofread every string before real farmers
see them, especially:

- the frost words: पाला (Hindi) and હિમ (પાલો) (Gujarati);
- the evidence sentences ("tested" means enough cases to judge, not that the warning works).

Placeholders in braces, such as `{median}`, are filled at runtime and must be kept exactly.
`tests/test_advisory.py` checks that every placeholder survives in every language.

## App screen text (added with the web app)

All Hindi and Gujarati text on the screens lives in one file, `web/assets/strings.js`: the `hi` and `gu`
objects, about 170 strings each (screen titles, the Tonight/Replay/Accuracy/About text, the
Limits list, the evidence wording, table headings, the replay captions, month names and the
architecture-diagram labels). **All of it is drafted by Claude and none has been proofread.**
`tests/web/lib.test.mjs` checks that every English key exists in both languages and that every
`{placeholder}` is kept.

Please look first at:

- the tier names (Hindi: सुरक्षित, निगरानी, पाला संभव, पाला संभावित; Gujarati: સલામત, નજર રાખો, હિમની શક્યતા, હિમની પ્રબળ શક્યતા), which match the advisory templates;
- `limits_title` and `lim_1` to `lim_7` (the Limits list on the Accuracy screen), `meaning_*`, `safe_note`, `caveat` and `warm_note`, because they carry the honesty caveats;
- the replay captions `cap_caught`, `cap_missed`, `cap_counts`, `cap_false`, `cap_limit`;
- the table headings on the Accuracy screen: "Brier" is kept as a name; `th_*`, `hl_*`, `sp_*`, `tr_*`;
- the month names (full names are written out so a wrong month cannot appear): `months` in each language;
- Hindi `m_bias` / Gujarati `m_bias` ("bias-corrected"), which has no everyday word in either language.

Added with the redesign (also drafted by Claude, not proofread):

- the map on Tonight: `tonight_eyebrow`, `map_title`, `map_note`, `map_hint`, `map_out`, `map_none`, `map_loading`, `map_key`;
- the navigation group: `nav_trust_group` ("How much to trust this"), `nav_trust_short`, `trust_subtitle`;
- the evidence line on a Safe place, which names the level it describes: `evidence_named_tested`, `evidence_named_thin`, `evidence_named_untested`;
- the "What it does well" tiles on Accuracy: `well_*`; please check `well_caught_fewer`, which states the cost (fewer cold spells caught), and `well_scope` and `well_caught_mixed` (added 19 December, per-level tiles);
- `nights_title` on Replay, and `lim_2`, which now says the tables are below the Limits list (नीचे / નીચેનાં).
- the "past" state (added 19 December): `past_banner`, `past_show`, `past_label` and `map_waiting`.
- the Replay "View as forecast card" screen (added 19 December): `rn_btn`, `rn_back`, `rn_eyebrow`, `rn_banner`, `rn_observed`, `rn_missing`; `rn_banner` says it is a real past night and not a live forecast, so please check that meaning is clear.
- the hit/miss rows on the Replay forecast card (added 19 December): `rn_warned_yes`, `rn_warned_no`, `rn_happened_yes`, `rn_happened_no` (short chips: "Warned: yes, 91%", "Happened: no, observed 6.7 °C").

The brand name Aagahi, the crop and place names, and the data credits stay in the form shown in the app.
Gujarati and Hindi advisory text that comes from the API is covered by the first section above.

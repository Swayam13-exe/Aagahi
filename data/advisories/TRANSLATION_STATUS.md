# Translation status

Amazon Translate is blocked on this AWS account (`SubscriptionRequiredException` in ap-south-1,
ap-southeast-1 and us-east-1), so the Hindi (`templates_hi.json`) and Gujarati
(`templates_gu.json`) strings were **drafted by Claude, not machine-translated**. Nobody who
reads these languages has proofread them yet. Please proofread every string before real farmers
see them, especially:

- the frost words: पाला (Hindi) and હિમ (પાલો) (Gujarati);
- the sentence on light irrigation in the evening, which is generic and not from a crop-specific
  source (no such source was found, see docs/SOURCES.md): an agronomist should confirm or remove it;
- the evidence sentences ("tested" means enough cases to judge, not that the warning works).

Placeholders in braces, such as `{median}`, are filled at runtime and must be kept exactly.
`tests/test_advisory.py` checks that every placeholder survives in every language.

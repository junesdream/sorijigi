# User test T1

A first test of the live service by the developer (a musician and label owner), on 7 December
2026. This is a usability and plausibility test, not an eval with numbers; the evals are in
[iterations.md](iterations.md).

## Setup

- The live service and a 13-point checklist. All 13 points were ok:
  1. home
  2. check
  3. run
  4. review / override
  5. report and sources
  6. upload pack
  7. PDF
  8. own track (cases A and B below)
  9. catalog
  10. history
  11. policy watcher
  12. navigation / footer
  13. mobile, 390 px
- Two cases of the own track (A and B below).

## Cases

| Case | Input | Result | Verdict of the tester |
|---|---|---|---|
| A | Suno Free plan, wants to earn money | License and monetization `not_allowed` | Correct |
| B | Only the mastering is AI (LANDR) | The report found YouTube's "No Gen AI" declaration | Right source; the duties it listed were more than needed (over-flagging) |

Case B is the pattern of the edge eval: the model asks for more than the policy requires
(over-flagging, [Step 71](../decisions.md)). It is the safe direction, and it is listed as a known limit in
[limitations.md](../limitations.md).

## Findings

| No. | Finding | Outcome |
|---|---|---|
| P1 | The license answer was easy to miss: a track could show green platform tiles although the license forbids earning money | Fixed: red banner and a lock on the platform tiles ([Step 67](../decisions.md)) |
| P2 | The license page showed several notes that read as contradictions | Fixed: one box with the answer and the model's own reason; one wording for "with conditions" ([Step 67](../decisions.md)) |
| P3 | The example data could be sent by mistake as the person's own track | Fixed: a notice "This is example data" with a "Clear form" button ([Step 67](../decisions.md)) |
| P4 | Compare the title and artist read from the audio file with the form | Not built; listed under "What's next" in [limitations.md](../limitations.md#whats-next) |
| P5 | Footer name (RainbowDev) | Fixed: same rainbow class as SORIJIGI ([Step 67](../decisions.md)) |

[Step 69](../decisions.md) (the "Release Compliance" subtitle and the sentence "Based on your
description - the audio itself is not analysed") followed outside opinions on the project, not
this test; it answers the same worry, that the output is only as good as the self-reported input.

## Limits

- **One tester, and the tester is the developer.** The test shows that the flow works and where
  it confused one person who knows the product; it does not show how a stranger would fare.
- Two cases; no times, no error counts, no repeat of the test after the fixes. The fixes of
  Step 67 are covered by Playwright tests with a fake API, not by a second person.
- The tester's notes are not in the repo; the findings above are as the developer reported them.
  The artist name in the form ("Daon") was test input, not a second person.

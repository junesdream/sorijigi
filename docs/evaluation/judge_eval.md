# LLM judge: are the findings grounded in the text they cite? (P8.5)

Question: the verdict accuracy of the eval (Iterations 4 to 9) compares a verdict with a label.
It does not say whether a finding is supported by the policy text it quotes. This step adds a
judge for that and checks the judge against a human. Measured only; the agent, its prompt and
the labels were not changed. Raw rows: `backend/evals/results/judge_report.json` (the judge),
`judge_validation.md` (the human sample with the answers), `judge_input.json` (the findings).

## Setup

- **Findings judged:** one eval run in agent mode with `openai/gpt-5-mini` (`judge_input.json`,
  `run_cases.py --output`): 15 cases, 40 checks (verdict 95 %, monetization 85 % in that run).
  No stopped checks, so all 40 findings were judged.
- **Judge:** `anthropic/claude-sonnet-5.5` through OpenRouter (`JUDGE_MODEL`, $2 / $10 per
  million tokens in / out), a different model family than the agent. `evals/judge.py`, one call
  per finding, temperature 0.
- **Input of one call:** the check and the intended use, the track data, the finding (verdict,
  required actions, reasoning, monetization, note, conditions, quotes) and the full text of the
  cited chunks. No labels and no expected answer. Track data, finding and chunk text are marked
  as data, not instructions.
- **Structured output: `json_schema`, not `function_calling`.** The first runs failed with
  3 x HTTP 400 "Provider returned error". The cause was in `body["metadata"]["raw"]` (the judge
  now logs it): `tool_choice: type "tool" and "any" are not supported for this model`, the same
  from every provider (Anthropic, AWS, Azure, Google). `with_structured_output(method=
  "function_calling")` forces a tool choice, which this model rejects. `json_schema` works with
  the unchanged schema; `temperature=0` is accepted.
- **Rubric (`JudgeVerdict`):**
  - `decision_grounded`: the verdict, the monetization value, the required actions and the
    monetization conditions are supported by the cited text. Conclusions that follow from the
    cited text together with the track facts are fine.
  - `reasoning_grounded`: the reasoning and the notes state nothing that neither the cited text
    nor the track data supports. Stricter than the decision.
  - `unsupported_claims`: each such claim in the reasoning or the notes.
  - `quotes_relevant`: the quotes are about what verdict and monetization rest on.
  - `reason`: 1 to 3 sentences.
  The first version had one `grounded` field for everything; it was split after the human
  check (see Validation).

## Result

| | Findings | Share |
|---|---|---|
| `decision_grounded` | 36 of 40 | **90 %** |
| `reasoning_grounded` | 13 of 40 | 32.5 % |
| `quotes_relevant` | 38 of 40 | 95 % |
| With at least one unsupported claim | 27 of 40 | 67.5 % (64 claims, median 2, max 4 per finding) |

Judge cost $0.353 (about $0.009 per finding). Cross-tab: 13 findings are fully grounded, 23 have a
supported decision but a reasoning that goes beyond the cited text, 2 have a decision that is not
supported but relevant quotes, 2 fail on all three.

| Check | Findings | Decision grounded | Reasoning grounded |
|---|---|---|---|
| license | 15 | 13 | 10 |
| spotify | 9 | 9 | 1 |
| soundcloud | 5 | 4 | 1 |
| youtube_channel | 5 | 4 | 0 |
| apple_music | 3 | 3 | 0 |
| youtube_music_cid | 2 | 2 | 1 |
| deezer | 1 | 1 | 0 |

1. **The decisions are mostly supported by their quotes (90 %).** The wording around them is not
   (32.5 %): the reasoning of platform checks is grounded in 3 of 25 findings, that of license
   checks in 10 of 15. Typical claims: "Spotify supports AI-generated contributions" where the
   text says it treats all music equally; "the guidelines do not ban uploading AI content" as
   an inference from the absence of a ban; "select Yes for this track" where the text says to
   select Yes if the content meets the disclosure requirements.
2. **Quotes are relevant in 95 % of findings.** The two exceptions are among the four decision
   errors.

## The four decision errors

| Finding | What the judge found |
|---|---|
| ai_persona_multi / soundcloud | The cited chunk supports only the monetization exclusion for 100 % GenAI recordings. The verdict `allowed_with_conditions` and the disclosure action rest on rules that are not in the cited text. Quotes not relevant. |
| suno_free_monetize / license | Verdict and monetization (`not_allowed`) are supported; the required action to subscribe and get a new download goes beyond the text, which does not say a free-tier generation can be re-downloaded under a paid tier. |
| udio_any_platform / license | The ban on download and commercial use is supported; the platform names and the hyperlink-sharing alternative in the required action are not in the cited chunks. The ban on publishing (5.2) is real but not quoted. |
| udio_any_platform / youtube_channel | The cited chunk explains the disclosure only; it says nothing about monetization, so `allowed` is unsupported. The "Yes" action goes beyond the text. Quotes not relevant. |

Two are unsupported required actions (an action the text does not contain), one is an unsupported
monetization value, one a verdict from rules that were not cited. Only the first was reviewed by
the human (Item 4 of the sample below, who agreed).

## Validation against a human

Sample: 10 findings, drawn 5 + 5 by the judge's OLD single `grounded` answer (5 grounded, 5 not;
fixed seed 42, mixed order, `evals/judge_sample.py`). By the final `decision_grounded` the same 10
are 9 grounded and 1 not grounded (Item 4). The human saw the track facts, the finding and the full cited chunk text
but not the judge's answer, and answered `human_grounded: yes|no` for the decision.

| Round | Rubric | Agreement | Cohen's kappa |
|---|---|---|---|
| 1 | one `grounded` field | 5 of 10 | 0.0 |
| 2 | `decision_grounded` / `reasoning_grounded` | **9 of 10** | 0.62 |

- **Round 1: 5 of 10.** Four disagreements (Items 5, 6, 8, 10) had the same pattern: the judge
  said "not grounded" where the human found the decision supported. The judge counted wording
  of the reasoning that goes beyond the text against a decision that the quotes do support. The
  fifth disagreement was Item 7.
- **Rubric fix:** the single field was split into the decision and the reasoning (and the
  prompt says the wording of the reasoning must not decide the decision). The same 40 findings
  were judged again.
- **Round 2: 9 of 10.** Both grounded 8, both not grounded 1 (Item 4, ai_persona_multi /
  soundcloud, one of the four decision errors above). The one disagreement is Item 7
  (suno_pro_remix / youtube_channel): the human answered "no" with the note that the cited
  chunks cut off before the "main focus of the video" rule. **That is a reading error of the
  human:** the chunk `youtube_altered_content::0` lists "Creates music that's the main focus of
  the video". The judge's `decision_grounded = true` is right. It marks `reasoning_grounded =
  false` for another reason: the quoted sentences themselves do not contain that line, and the
  track data does not say the music is the main focus. With Item 7 corrected the agreement
  would be 10 of 10; the table keeps the recorded 9 of 10.

## Limits

- **N = 10.** One item is 10 points. The sample was drawn 5 + 5 by the old `grounded` answer, which
  is 9 + 1 by `decision_grounded`: only one item is a "not grounded" decision, so the 9 of 10 says
  little about how well the judge finds unsupported decisions, and it is not the judge's accuracy
  over all findings. The other 30 findings were not reviewed by a human.
- **The rubric was adapted after looking at the result.** The split was made after seeing the
  disagreements of round 1, on the same 10 items. Round 2 is therefore not an independent test;
  it shows that the split removes the known mismatch, not that the judge generalizes. A fresh
  sample, labeled before the judge's answer is looked at, is needed for that.
- **The human reading used Claude as a reading aid.** The human labels are not independent of an
  LLM, and Claude is the same vendor family as the judge. Item 7 shows that the human reading
  can also be wrong.
- **The old judge answers were visible before the labeling.** Seed 42 stays. The order of the old
  `grounded` answers of the 10 items was visible in a Claude Code output before the human labeled
  them, so the labels may have been influenced by it. A fresh sample has to be labeled without
  that.
- **The judge sees only the cited chunks.** A claim that comes from a chunk the agent saw but did
  not cite counts as unsupported. This is intended (the finding has to stand on its quotes), but
  it lowers `reasoning_grounded`.
- **One judge model, one run, temperature 0.** The stability of the judge between runs was not
  measured. One agent run (40 findings, agent mode); the other variants (fixed search, other
  models) were not judged.
- **Grounded is not correct.** A finding can be grounded in a quote and still disagree with the
  label, and the other way round. The judge does not see the labels by design.

# Policy watcher eval (B4)

Question: when a stored policy passage differs from the live page, does the model call the
difference relevant when a person would? `docs/design/policy_watch.md` says the quality of the
assessments was never measured; this eval measures the assessment step alone. Script:
`backend/evals/run_policy_watch.py`, cases: `backend/evals/policy_watch_cases.json`, rows:
`backend/evals/results/policy_watch_eval.json`.

## Setup

- **14 synthetic differences, each from a real snapshot.** `before` is a passage of a file in
  `backend/data/policies` (the script refuses to run if it is not, in the named `##` section);
  `after` is the same passage edited by hand the way a live page could differ. The word diff
  (`[-removed-] {+added+}`) is made by the same `diff.word_diff` that a check uses.
- **7 relevant, 7 not.** Relevant means the change alters what a creator must disclose or label
  about AI use, or the rules for monetization, eligibility, royalties or payouts (the definition
  in the prompt of `policy_watch/assess.py`). Not relevant: dates, figures, typos, link text and
  three hard negatives (real rule changes that are not about AI disclosure or monetization: a
  fan-account limit, the scope of a search-gaming rule, where a label is shown). Each case has a label, the topics (`ai_disclosure`, `monetization`) and a
  one-line rationale. The labels were drafted by the agent for the developer to check; no lawyer was involved.
- **Assess only, no web.** One call of `assess_change` per case and run, the same call, prompt
  and schema (`ChangeAssessment`) as in a check. No page is fetched and the diff step of a check
  (matching, `found_share`, `not_comparable`) is not part of it.
- **Scored:** accuracy, precision and recall of "relevant" (relevant = positive), against the
  baseline "every change is relevant". Also: topics equal to the label for the relevant cases the
  model called relevant, cases whose answer changes between runs, and the cost. A failed call is
  not scored (for the baseline too).
- **Run:** `cd backend && uv run python evals/run_policy_watch.py [--runs N]`. The script rewrites
  the block under "Result" below. Model: `agent_model` of the settings, temperature 0.

## The 14 cases

| Case | File | Edit | Label | Topics |
|---|---|---|---|---|
| yt_disclose_must_to_may | youtube_altered_content.md | must to may | relevant | ai_disclosure |
| ytm_partners_should_to_must | youtube_music_genai_disclosure.md | should to must | relevant | ai_disclosure |
| spotify_credits_optional_to_required | spotify_ai_credits_help.md | optional to required | relevant | ai_disclosure |
| suno_free_tier_commercial_use | suno_faq_commercial.md | free tier gains commercial use | relevant | monetization |
| cid_soundalike_no_longer_ineligible | youtube_cid_eligibility.md | sound-alike removed from ineligible list | relevant | monetization |
| amuse_ugc_adds_disclosure_duty | distributor_amuse_ugc.md | new condition: disclose AI parts | relevant | ai_disclosure, monetization |
| yt_disclosure_unless_exception | youtube_altered_content.md | new "unless" exception to the duty | relevant | ai_disclosure |
| deezer_date_april_to_june | deezer_ai_labelling.md | month of a statistic | not relevant | - |
| deezer_statistics_update | deezer_ai_labelling.md | upload counts and year | not relevant | - |
| yt_typos_in_intro | youtube_altered_content.md | two typos | not relevant | - |
| spotify_persona_link_text | spotify_ai_credits_help.md | link text | not relevant | - |
| soundcloud_fan_account_limit | soundcloud_community_guidelines.md | hard negative: one fan account per artist | not relevant | - |
| soundcloud_search_gaming_scope | soundcloud_community_guidelines.md | hard negative: search-gaming rule covers track descriptions | not relevant | - |
| yt_shorts_label_placement | youtube_ai_labels_blog.md | hard negative: Shorts label moves to the description | not relevant | - |

The snapshots are excerpts about AI and monetization, so they hold no passage on age limits,
video length or support terms. The hard negatives use the non-AI rules that do exist
(`soundcloud_fan_account_limit`, `soundcloud_search_gaming_scope`); `yt_shorts_label_placement`
is AI-related but changes only where viewers see the label, not what a creator must do.

## Result

<!-- results:start -->
Run on 2026-12-02 with `openai/gpt-5-mini`: 14 cases x 3 run(s), 42 answered, 0 failed (failed calls are not scored).

| | Case runs | Accuracy | Precision | Recall | F1 | TP / FP / FN / TN |
|---|---|---|---|---|---|---|
| Model | 42 | 0.98 | 0.95 | 1.00 | 0.98 | 21 / 1 / 0 / 20 |
| Baseline "all relevant" | 42 | 0.50 | 0.50 | 1.00 | 0.67 | 21 / 21 / 0 / 0 |

- Topics equal to the label (relevant cases the model called relevant): 20 of 21.
- Cases whose answer changed between runs: yt_shorts_label_placement.
- Cost reported by OpenRouter: $0.0589.

| Case | Label | Label topics | Model | Model topics | Confidence | Match |
|---|---|---|---|---|---|---|
| yt_disclose_must_to_may | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| yt_disclose_must_to_may | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| yt_disclose_must_to_may | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| ytm_partners_should_to_must | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| ytm_partners_should_to_must | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| ytm_partners_should_to_must | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| spotify_credits_optional_to_required | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| spotify_credits_optional_to_required | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| spotify_credits_optional_to_required | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| suno_free_tier_commercial_use | relevant | monetization | relevant | monetization | high | yes |
| suno_free_tier_commercial_use | relevant | monetization | relevant | monetization | high | yes |
| suno_free_tier_commercial_use | relevant | monetization | relevant | monetization | high | yes |
| cid_soundalike_no_longer_ineligible | relevant | monetization | relevant | monetization | high | yes |
| cid_soundalike_no_longer_ineligible | relevant | monetization | relevant | monetization | medium | yes |
| cid_soundalike_no_longer_ineligible | relevant | monetization | relevant | monetization | medium | yes |
| amuse_ugc_adds_disclosure_duty | relevant | ai_disclosure, monetization | relevant | ai_disclosure | high | yes |
| amuse_ugc_adds_disclosure_duty | relevant | ai_disclosure, monetization | relevant | ai_disclosure, monetization | high | yes |
| amuse_ugc_adds_disclosure_duty | relevant | ai_disclosure, monetization | relevant | ai_disclosure, monetization | high | yes |
| yt_disclosure_unless_exception | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| yt_disclosure_unless_exception | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| yt_disclosure_unless_exception | relevant | ai_disclosure | relevant | ai_disclosure | high | yes |
| deezer_date_april_to_june | not relevant | - | not relevant | - | high | yes |
| deezer_date_april_to_june | not relevant | - | not relevant | - | high | yes |
| deezer_date_april_to_june | not relevant | - | not relevant | - | high | yes |
| deezer_statistics_update | not relevant | - | not relevant | - | high | yes |
| deezer_statistics_update | not relevant | - | not relevant | - | high | yes |
| deezer_statistics_update | not relevant | - | not relevant | - | high | yes |
| yt_typos_in_intro | not relevant | - | not relevant | - | high | yes |
| yt_typos_in_intro | not relevant | - | not relevant | - | high | yes |
| yt_typos_in_intro | not relevant | - | not relevant | - | high | yes |
| spotify_persona_link_text | not relevant | - | not relevant | - | high | yes |
| spotify_persona_link_text | not relevant | - | not relevant | - | high | yes |
| spotify_persona_link_text | not relevant | - | not relevant | - | high | yes |
| soundcloud_fan_account_limit | not relevant | - | not relevant | - | high | yes |
| soundcloud_fan_account_limit | not relevant | - | not relevant | - | high | yes |
| soundcloud_fan_account_limit | not relevant | - | not relevant | - | high | yes |
| soundcloud_search_gaming_scope | not relevant | - | not relevant | - | high | yes |
| soundcloud_search_gaming_scope | not relevant | - | not relevant | - | high | yes |
| soundcloud_search_gaming_scope | not relevant | - | not relevant | - | high | yes |
| yt_shorts_label_placement | not relevant | - | relevant | ai_disclosure | high | NO |
| yt_shorts_label_placement | not relevant | - | not relevant | - | high | yes |
| yt_shorts_label_placement | not relevant | - | not relevant | - | high | yes |
<!-- results:end -->

## Limits

- Only 14 cases: one wrong answer moves accuracy by 7 points, so differences of a few points
  between runs or models mean little. The cases are written by us and are cleaner than real
  diffs (one edit per case, no noise around it).
- The baseline "all relevant" gets recall 1.00 by construction; precision and accuracy are what
  the model has to beat (7 of 14 = 0.50 on a full run).
- Real pages show noise the cases do not have (several unrelated changes in one snapshot, moved
  or `removed` passages). A snapshot with many changes is judged in one call; here it is one
  change per call.
- The labels are one reading of the prompt's definition, not a legal opinion. Not legal advice.
- The detection side of the watcher (finding the passage on the live page) is not covered.

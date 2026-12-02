# Policy watcher

The answers of the agent are only as current as the policy snapshots in `backend/data/policies`
(`as_of` in each front matter). The watcher checks whether the live page of a snapshot still says
what the snapshot says, and whether a difference matters for AI disclosure or monetization. It
only reports. It never changes a snapshot, never re-ingests and never touches a run. The output is
informational and not legal advice.

## Endpoints

Both need `X-Access-Code` and count against the per-IP request limit like every `/runs` route.

- `POST /policy-checks` (no body): runs a check over all snapshots and answers `201` with the
  result when it is done (a few seconds, up to about a minute with slow pages). It is stored.
  `409` while another check is running. `429` over the per-IP limit (`RATE_LIMIT_POLICY_CHECKS`,
  default `2/hour`) or when the daily budget is used up (a check's cost counts like a run's).
- `GET /policy-checks/latest`: the most recent stored check, `404` if there is none yet.

## How a check works

1. **Snapshots** (`policy_watch/snapshots.py`): every `data/policies/*.md`; the front matter gives
   `url`, `source`, `title` and `as_of`.
2. **Fetch** (`policy_watch/fetch.py`, httpx): only the snapshot's own `url`, and only hosts that
   occur in some snapshot's `url` (a leading `www.` is ignored). Every redirect hop is checked
   again: https only, no credentials, port 443 only, at most 3 hops, and the host must be one of
   the snapshot domains, otherwise the snapshot gets status `error`. The answer must be HTML and
   at most 2 MiB (read in chunks). Timeout `POLICY_FETCH_TIMEOUT_S` (default 10) per request, 5
   pages at a time, a fixed `User-Agent` without personal details. No cookies, no JavaScript.
3. **Convert** (`policy_watch/convert.py`): markitdown turns the HTML into Markdown.
4. **Compare** (`policy_watch/diff.py`, difflib, no model): a snapshot holds excerpts of a page
   (`[…]` marks the gaps), so the page has far more text. The comparison runs from the snapshot.
   Every line below a `##` heading (at least 25 characters) is looked up on the page:
   - found word for word (case, punctuation and Markdown marks ignored): unchanged;
   - a similar page line (difflib ratio of at least 0.55): `changed`, with a word diff
     (`[-removed-] {+added+}`); one changed word counts, the model decides if it matters;
   - nothing similar: `removed` (it may also have moved or been rewritten);
   - text that is only on the page is not reported: it cannot be told from the gaps.
   If less than 30% of the snapshot's passages are found, the snapshot is `not_comparable`
   (another page, JavaScript, a block page, a rewrite) and nobody is asked; it needs a human.
5. **Assess** (`policy_watch/assess.py`, through `llm.py`): for a `changed` snapshot one
   structured-output call (`ChangeAssessment`: `relevant`, `topics` of `ai_disclosure` and
   `monetization`, `summary`, `reasoning`, `confidence`). The model sees the front matter and the
   differences only; page text is untrusted data. Code validates (a relevant change must name a
   topic, an irrelevant one none). If the same differences (`diff_hash`) were assessed in the
   previous check, that assessment is reused (`assessment_reused`) without a call. Up to 3 calls at
   a time; once the check's cost reaches `MAX_COST_USD` the rest is left unassessed, with a note.

Per snapshot the result has a `status` (`unchanged`, `changed`, `not_comparable`, `error`), the
`found_share`, up to 25 `changes` (`changes_omitted` counts the rest), the `assessment` and a
`note` that says why something is missing. The check has a `summary` (counts), the `model` and
`cost_usd`. One failing snapshot never stops the others. The results are in the `policy_checks`
table (one JSON row per check, same SQLite file as the runs).

## What a person does with it

A `relevant` change is a hint, not a verdict. Open the `url`, read the passage, and if it holds,
update the snapshot in `data/policies` (new `as_of`) and run the ingest by hand. The watcher does
not do that for you on purpose: the index feeds every report, so a change of it needs a human and
a look at the evaluation.

## Known limits

- The check is on demand (no schedule) and the POST waits for the whole check.
- Pages that need JavaScript, sit behind a login or block the watcher come back as `error` or
  `not_comparable`; nothing is rendered in a browser.
- Only the snapshot's passages are compared; a new rule in a part the excerpt left out is not seen
  (the page may have changed there and the watcher says `unchanged`).
- A line is matched alone: a passage that was split or merged on the page shows up as `changed`
  or `removed`. Noise like changed dates is left to the model to call irrelevant.
- The quality of the assessments (false relevant / missed relevant) was not measured and there is
  no evaluation for the watcher.

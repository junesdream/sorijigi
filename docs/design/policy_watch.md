# Policy watcher

The answers of the agent are only as current as the policy snapshots in `backend/data/policies`
(`as_of` in each front matter). The watcher checks whether the live page of a snapshot still says
what the snapshot says, and whether a difference matters for AI disclosure or monetization. It
only reports. It never changes a snapshot, never re-ingests and never edits a run or its report;
once a person accepts a relevant change, it only marks the runs that cite that snapshot as
`needs_recheck`. The output is informational and not legal advice.

## Endpoints

All need a signed-in user and count against the per-IP request limit like every `/runs` route. The result is shared by all users (a policy check has no owner).

- `POST /policy-checks` (no body): starts a check in a background task and answers `202` at once
  with the check (`check_id`, `status: "running"`, no `summary` yet). `409` while another check is
  running. `429` over the per-IP limit (`RATE_LIMIT_POLICY_CHECKS`, default `2/hour`) or when the
  daily budget is used up (a check's cost counts like a run's).
- `GET /policy-checks/{check_id}`: the check; poll it while `status` is `running` (a few seconds,
  up to about a minute with slow pages). `status` is `done` (with `summary` and `snapshots`) or
  `error` (the whole check failed: `error` has a fixed text, the details are in the server log).
  `404` for an unknown id.
- `GET /policy-checks/latest`: the most recent check, running or finished; `404` if none yet.
- `POST /policy-checks/{check_id}/review`: a person decides on relevant changes of a finished
  check (see "Review" below). `404` unknown check, `409` the check is not `done` or a change was
  already reviewed, `422` invalid body or a file that is not a relevant change of this check.

A check is stored as `running` before the `202`, so a poll never finds nothing. A check that is
still `running` when the server starts again (its task died with the old process) is marked
`error` at startup; a normal shutdown cancels the task and marks it the same way.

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
   previous finished check, that assessment (and the person's `review` of it, see below) is reused
   (`assessment_reused`) without a call. Up to 3 calls at
   a time; once the check's cost reaches `MAX_COST_USD` the rest is left unassessed, with a note.

Per snapshot the result has a `status` (`unchanged`, `changed`, `not_comparable`, `error`), the
`found_share`, up to 25 `changes` (`changes_omitted` counts the rest), the `assessment` and a
`note` that says why something is missing. The check has a `summary` (counts), the `model` and
`cost_usd`. One failing snapshot never stops the others. The results are in the `policy_checks`
table (one JSON row per check, same SQLite file as the runs; the row is updated when the check
ends).

## Review

A `relevant` change is a hint, not a verdict. A person opens the `url`, reads the passage and
decides with `POST /policy-checks/{check_id}/review`:

```json
{"decisions": [{"file": "spotify_ai_policy.md", "decision": "accept", "note": "Read the page."}]}
```

- Only snapshots of the check whose assessment is `relevant` can be decided, each once per
  request; any other `file` gives `422`. Several can be decided in one request; all decisions
  are checked before one is applied, so a bad one changes nothing.
- `dismiss`: the change does not matter. It is recorded, nothing else happens.
- `accept`: the change is real. Every finished run whose **approved or edited** report has
  evidence from that policy file (`evidence[].file`, read from the run's checkpoint) is marked
  `needs_recheck` (table `run_rechecks`, one row per run and file). `GET /runs/{id}` then shows
  `needs_recheck: true` and `recheck_reasons` (file, source, title, the check, the model's summary
  of the change, when). Draft reports (still waiting for a review), rejected reports and runs
  that cited other files are not marked.
- The decision is stored in the snapshot's `review` (`decision`, `note`, `decided_at`,
  `runs_marked`) and is final. The same differences in a later check keep it (no second review).

Nothing else changes: the report of a marked run is not edited, no snapshot in `data/policies`
is touched and nothing is re-ingested. The index feeds every report, so a person updates the
snapshot (new `as_of`) and runs the ingest by hand, after a look at the evaluation. A marked run
is a pointer for the person: start a new run for the track to check it against the new policy.

## Known limits

- The check is on demand (no schedule). It runs in a task of the server process: one check at a
  time, and it does not survive a restart (it is marked `error` then).
- Runs are marked when the change is accepted, so a run finished later is not marked, even if it
  cites the (still old) snapshot; `needs_recheck` has no way to be cleared yet.
- The marking matches the policy file name, not the platform: a run that cites another file of
  the same source is not marked.
- Pages that need JavaScript, sit behind a login or block the watcher come back as `error` or
  `not_comparable`; nothing is rendered in a browser.
- Only the snapshot's passages are compared; a new rule in a part the excerpt left out is not seen
  (the page may have changed there and the watcher says `unchanged`).
- A line is matched alone: a passage that was split or merged on the page shows up as `changed`
  or `removed`. Noise like changed dates is left to the model to call irrelevant.
- The quality of the assessments (false relevant / missed relevant) was not measured and there is
  no evaluation for the watcher.

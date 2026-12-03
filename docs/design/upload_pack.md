# Upload pack

After a human approved the report, the user can get, for each platform they chose, a text to
paste where the platform asks about AI use and a checklist for the upload. The output is
informational only and not legal advice.

## Endpoint

`POST /runs/{run_id}/upload-pack` (no body; same guards as the other `/runs` routes).

- Only for a run that is `done` with an approved or edited report. Not done, or a rejected
  report: 409. A second request while the pack is being written: 409.
- The first call asks the model once; the result is stored in the `upload_packs` table (one row
  per run) and every later call returns it without a model call. A run is final once it is done,
  so the pack never goes stale. A stored pack that no longer fits the schema is written again.
- 429 when the daily budget is used up. 502 when the model call fails or times out (the log has
  the details, the response a fixed text, nothing is stored). The cost is added to the run's
  cost, so the daily and the catalog budget count it.

## How it is built

1. **Which platforms** (`upload_pack/select.py`, no judgement): the platforms the user chose
   (`target_platforms`) whose check finished and whose final verdict (after the review) is not
   `not_allowed`. The others are listed in `skipped` with the reason. With none left there is no
   model call.
2. **Model** (`upload_pack/generate.py`, through `llm.py`): one structured-output call
   (`UploadPackDraft`, a tool-less agent with `ToolStrategy` and the retry, limit and PII
   middleware of the checks). It sees the final report only: verdicts and the entries of the
   usable checks (obligations, monetization conditions, policy quotes), each with an id, and the
   track facts without its notes. Per platform it writes the AI disclosure (required, from the
   track facts) and cites entries by id: `disclosure_entry_ids` and `checklist_entry_ids`. It
   never writes checklist text.
3. **Code check** (`upload_pack/entries.py`, `upload_pack/verify.py`): ids are built from the
   report (`spotify.o1` = first obligation of the Spotify check, `m` = monetization condition,
   `e` = policy quote; `license.*` for the AI tool license). A cited id stays only if it is an
   entry of that platform's check or of the `license` check; a checklist step must be an
   obligation or a monetization condition. The pack then holds the exact text of the entry,
   copied from the report. Unknown ids, ids of another platform and entries of the wrong kind
   are removed and counted in `removed_items`; a repeated id is listed once. The prompt asks for
   one id per meaning (the same duty can be a license obligation and a platform monetization
   condition); code only drops a checklist step whose text equals an earlier one (ignoring case
   and spacing, not counted) and never judges whether two different texts mean the same. The
   code never writes or changes text.

The response has the verified `platforms` (verdict, `ai_disclosure`, `disclosure_sources` and
`checklist`, both lists of entries with `id`, `check`, `kind` and the report `text`), `skipped`,
`removed_items`, `cost_usd` and `markdown` (the whole pack as a file, `upload_pack/markdown.py`).

## Frontend

The run page shows an "Upload pack" section for a done run with an approved report. A button
asks for the pack; each platform has a copy button for the disclosure and for the checklist, and
the whole pack can be copied or downloaded as `.md`. Text is shown as plain text.

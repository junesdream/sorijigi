# Catalog mode (backend)

A catalog is a CSV of up to 20 tracks. Each row becomes an ordinary run, so everything that works
for one run (stream, review, audio upload, `GET /runs/{id}`) works for a catalog track. The
catalog only adds a shared `catalog_id` and one shared budget. The output is informational only
and not legal advice.

## Endpoints

Both use the same guards as the other `/runs` routes: the `X-Access-Code` header and the
per-IP request limit (`RATE_LIMIT_API`, one counter for all routes).

- `POST /catalogs` (multipart, field `file`): validates the whole CSV, then creates the catalog
  and one run per row in one transaction. It never starts the graph. Answers 201 with the
  `catalog_id`, the budget and one entry per row (`row`, `run_id`, `title`, `artist`, `status`).
  Own limit per IP: `RATE_LIMIT_CATALOGS` (default `2/hour`, a catalog creates up to 20 runs).
  Refused with 429 when the daily budget is reached (same check as `POST /runs`).
- `GET /catalogs/{catalog_id}`: the tracks in upload order with `status`, `verdicts` (one per
  check; from the report once there is one, so reviewer changes show, otherwise the checks
  finished so far) and the cost of the track, plus the catalog's budget and total cost. The data
  comes from the run view of each track; nothing is copied.

The client starts the tracks with `GET /runs/{run_id}/stream`, one stream per track.

## CSV format

One column per field of `TrackInput` (same names, same rules, `schemas/track.py`); the header is
required, the order is free, names are case-insensitive. `title`, `artist`, `ai_tool`,
`target_platforms` and `monetize` are required columns.

| Rule | Detail |
|---|---|
| Delimiter | `,` or `;` (taken from the header line; Excel in many countries writes `;`) |
| Lists | `ai_parts`, `human_parts`, `target_platforms` separated by `\|`, e.g. `spotify\|deezer` |
| Empty cell | "not given": the field's default (`official_download` stays unset) |
| Booleans | `true`/`false`, `yes`/`no`, `1`/`0` |
| Case | enum values are lowered (`Suno` works); `title`, `artist`, `notes` keep their case |
| Encoding | UTF-8, a BOM is accepted |
| Limits | 20 rows, 128 KiB; blank lines are not rows |

Example:

```csv
title,artist,ai_tool,plan_at_generation,target_platforms,monetize,notes
Midnight Drive,Nova Lane,suno,pro,spotify|youtube_channel,true,Lyrics and vocals are mine
Glass Rain,Nova Lane,none,,deezer,false,
```

A bad file is rejected as a whole with 422 (413 above the size limit) and nothing is created. The
body lists every problem, so the file is fixed once: `{"detail": ..., "errors": [{"row": 2,
"field": "ai_tool", "message": "..."}]}`. `row` counts the tracks below the header from 1; row 0
is a problem of the whole file (header, row count, encoding). Input values are not echoed back.

## Shared budget

`CATALOG_BUDGET_USD` (default 1.0) is the total for all runs of one catalog. It is stored with
the catalog. When a stream is requested for a track that has not started, and the stored costs of
the catalog's runs already reach the budget, the answer is 429 and no node runs. Tracks that have
started (running, paused, interrupted, finished) are never refused, so they can be resumed and
reviewed. It is on top of `MAX_COST_USD` (per run) and `DAILY_BUDGET_USD`.

Like the daily budget it is approximate: a run's cost is stored when its stream ends, so tracks
that are streamed at the same time can overshoot it by their cost.

## Where the code is

`api/catalogs.py` (routes), `api/catalog_csv.py` (CSV to `TrackInput`), `api/catalog_view.py`
(GET), `api/budget.py` (daily and catalog guards), `api/uploads.py` (capped multipart read, shared
with the audio upload), `storage/catalogs.py` (table and queries), `schemas/catalog.py`.
Tests: `tests/api/test_catalogs.py`, `tests/api/test_catalog_csv.py`,
`tests/test_catalog_csv_parser.py`, `tests/test_catalogs_storage.py`.

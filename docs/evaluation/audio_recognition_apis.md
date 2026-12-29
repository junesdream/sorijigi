# Commercial recognition APIs for a stage A2: research, 21 December 2026

Question: can a paid service tell whether an upload is a **released commercial recording**,
which our own references (the FMA pack, CC-licensed) and AcoustID (non-commercial only, and only
what MusicBrainz users submitted) cannot? Read from the public pages on 21 December 2026, without
a sign-up and without a single API call. Prices and terms change: read them again before turning
the stage on.

## 1. Comparison

| | AudD | ACRCloud | Audible Magic | AcoustID (commercial) | ShazamKit |
|---|---|---|---|---|---|
| Public price | **yes**: $5 a month for 1,000 requests, then $5 per 1,000; $450 a month for 100,000 ($4.50 per 1,000 more); $850 for 200,000 ($4.25); custom down to about $2 per 1,000 | **no**: "you only pay for the recognition you use"; prices only in the console after sign-up | no ("Talk to our team") | not on the page read (acoustid.org/commercial: 404; acoustid.org points to AcoustID OÜ, acoustid.biz, not read) | not stated |
| Free trial | 300 requests, 14 days, no card, stops at 300 ("where available") | 14 days, no card, "full API access"; request quota shown only at sign-up | none listed | free only for non-commercial use (stage A) | - |
| Self-serve REST API | yes, `https://api.audd.io/`, form data with `api_token` | yes, `https://identify-<region>.acrcloud.com/v1/identify`, HMAC-SHA1 signed form | no public docs | yes (stage A uses it) | **no**: an SDK for Apple platforms and Android; no server-side endpoint described |
| What one request reads | the first 12 s of the file (up to 10 MB); the enterprise endpoint takes whole files at one request per 12 s | a sample, "less than 15 seconds are generally better", below 5 MB; audio or a local fingerprint | - | a Chromaprint fingerprint (no audio) | - |
| Score in the answer | no (standard); match score only on the enterprise endpoint "on request" | yes, 70-100 | - | yes | - |
| Results shown to our users | **allowed**: licence covers "displaying Results to the customer's users"; "Commercial use is allowed on all paid plans" | **not stated for Music Recognition**: customer-facing use "only where expressly allowed by the applicable plan, order or documentation" (the explicit permission is for the Metadata API) | - | - | - |
| Caching results | allowed: "may cache and store Results" | no customer restriction found | - | - | - |
| Uploaded audio | processed "solely as necessary to provide ... the Service"; FAQ: "fingerprinted and then discarded"; may use content "in de-identified and aggregated form to improve the Service"; no retention period in the terms | "does not retain Customer-uploaded raw audio" after processing; keeps derived data (fingerprints, results); no model training on customer content; optional EEA region | - | only a fingerprint is sent | - |
| Governing law | Delaware (AudD, LLC) or England and Wales (High Expected Value LTD), by invoice | Hong Kong; arbitration in Beijing (CIETAC) | - | - | - |
| Other duties | our users' terms must be "at least as protective of AudD"; we indemnify for uploaded content; liability capped at 12 months of fees or $100 | we need the rights and lawful basis for what we send, and must inform people whose voice is in it; indemnity; brand guidelines may apply | - | - | - |

Sources (read 21 December 2026): [audd.io/pricing](https://audd.io/pricing/),
[docs.audd.io](https://docs.audd.io/), [docs.audd.io/enterprise.md](https://docs.audd.io/enterprise.md),
[audd.io/terms](https://audd.io/terms/) (changed 2026-07-07), [audd.io](https://audd.io/) (FAQ);
[acrcloud.com/music-recognition](https://www.acrcloud.com/music-recognition/),
[ACRCloud identification API](https://docs.acrcloud.com/reference/identification-api/identification-api.md),
[ACRCloud music metadata](https://docs.acrcloud.com/reference/identification-api/metadata/music.md),
[ACRCloud tutorial](https://docs.acrcloud.com/tutorials/recognize-music),
[acrcloud.com/terms](https://www.acrcloud.com/terms/) (effective 13 October 2026);
[audiblemagic.com](https://www.audiblemagic.com/); [acoustid.org](https://acoustid.org/);
[developer.apple.com/shazamkit](https://developer.apple.com/shazamkit/).

Not public or not read: ACRCloud's prices, trial quota, error codes, DPA and retention schedule;
AudD's full error list and error JSON, its log and fingerprint retention for standard accounts;
everything of Audible Magic; AcoustID's commercial terms (acoustid.biz); Apple's terms.

## 2. Choice for the prepared stage: AudD

- The only one whose **price, trial and terms can be read without an account**, and whose terms
  **allow showing results to our users and caching them** on every paid plan.
- ACRCloud is the stronger product on paper (a score in the answer, a client-side fingerprint so
  no audio leaves, an EEA region), but its price is behind a login and its terms do not grant
  customer-facing use of Music Recognition without an order that says so. Worth a written quote
  and that confirmation before choosing; the client is small enough to add a second one.

## 3. What the stage does (`AUDIO_RECOGNITION=audd`, off by default)

- `audio/recognition.py`, `audio/stage_recognition.py`; stage id `A2`, licence class `clear`
  (paid plans allow commercial use) but its own switch and token (`AUDD_API_TOKEN`).
- It sends **three 12 s excerpts** (at 20, 50 and 80 % of the track; fewer when they would
  overlap; the whole file under 12 s; nothing under 3 s) as 16-bit mono WAV at 22.05 kHz, one
  request each, over HTTPS. **3 requests per check = $0.015 on the smallest plan** (1,000
  requests = about 333 checks a month for $5). The token is in the form body, never in a URL.
- An account error (900, 901, 902, 904) stops the stage (`unavailable`), an excerpt the service
  cannot read is skipped, a network error or a non-JSON answer makes it `unavailable`; no reason
  repeats the service's message or an exception (they could hold the token).
- The answer gives title, artist, album, release date, label, the song link (kept only if it is
  https) and the time code in the recording; one row per title and artist.
- **No band**: the standard endpoint returns no score and its error rate was not measured here
  (measuring needs paid requests). The card shows "named by the recognition service ... not
  measured here"; the summary line names it ahead of a possible (medium) match, behind a strong one.
- **It is the only stage that sends audio.** `GET /health` says so (`audio_excerpts_sent`), and the
  upload form then says that three excerpts go to AudD instead of "never the audio".

Tests: `backend/tests/audio/test_audio_recognition.py` (fake transport: no request leaves the
machine), `frontend/e2e/audio-check.spec.ts` and `audio-check-form.spec.ts` (fake API).

## 4. Before turning it on

1. Read the pricing and terms again; buy a plan (the trial is 300 requests).
2. Put the duty from AudD's terms into our own terms of use (users' access must be "at least as
   protective of AudD"), and name AudD as a recipient of audio excerpts in the privacy notice.
3. Measure it once on the frozen eval set's held-out partition: false names on the unrelated
   tracks and hits on the copies (about 1,000 requests for the 325 negatives and a sample of
   copies, $5). Until then it has no band.
4. Set `AUDIO_RECOGNITION=audd` and `AUDD_API_TOKEN` where the stages run (for Modal: in the
   `sorijigi-audio` secret, and `A2` in `MODAL_AUDIO_STAGES` on both sides).

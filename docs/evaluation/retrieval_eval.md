# Retrieval evaluation (P8.1b)

Question: does the retriever put the expected policy snapshot, and the expected section of it,
at the top, for easy questions (P1) and for harder ones (v2)? Measured only; the retriever was not
changed. Script: `backend/evals/retrieval_eval.py`, raw rows (one per case and mode) in
`backend/evals/results/retrieval_eval.csv`.

## Setup

- **P1 set (easy):** the 10 questions of `retrieval_cases.json`. They were written close to the
  clause wording. Each has an expected file, but no expected section.
- **v2 set (hard):** the 20 questions of `retrieval_cases_v2.json`: creator wording, no clause terms,
  every source id at least once, 1 question about YPP monetization, 4 questions where several
  platforms say something similar (`multi-…` ids). Each has an expected file and one expected
  `##` section.
- **Index:** the 21 policy snapshots, one chunk per `##` section, `openai/text-embedding-3-small`,
  cosine, as built by `rag/ingest.py` (up to date, not rebuilt for this run).
- **Mode `filtered` (like a check node):** `search_policy(question, sources)` with its own default k:
  4 hits for one source, 2 per source for several, merged and sorted by score. The sources are the
  `sources` of the P1 case, and for v2 the `source` id from the front matter of the expected file.
  So the filter is the right platform; it does not guess one.
- **Mode `unfiltered`:** one similarity search over all chunks of all sources, no filter, k = 4
  (the retriever's single-source default).
- **Metrics:** hit@k looks at the first k returned *chunks* (k = 1 and 3), on the file, and on file +
  section (a chunk is the expected section of the expected file). File + section is only scored
  for cases with an expected section, so for v2 only.

## Results

| set | mode | n | file hit@1 | file hit@3 | file+section hit@1 | file+section hit@3 |
|---|---|---|---|---|---|---|
| P1 (easy) | filtered | 10 | 9/10 (90 %) | 10/10 (100 %) | n/a | n/a |
| P1 (easy) | unfiltered | 10 | 8/10 (80 %) | 10/10 (100 %) | n/a | n/a |
| v2 (hard) | filtered | 20 | 12/20 (60 %) | 18/20 (90 %) | 7/20 (35 %) | 14/20 (70 %) |
| v2 (hard) | unfiltered | 20 | 8/20 (40 %) | 12/20 (60 %) | 4/20 (20 %) | 10/20 (50 %) |

- **The sets differ a lot.** Everything is at or near the ceiling on P1 (file hit@3 is 10/10 in both
  modes), while v2 drops to 60 % file hit@3 without a filter and to 50 % on file + section. P1 does
  not separate retrievers any more.
- **The source filter is worth about 30 points of file hit@3 on v2** (90 % vs. 60 %) and 20 points of
  hit@1. Without it, 8 of 20 v2 questions do not get the expected file into the top 3.
- **File is much easier than section.** With the filter, 18/20 questions get the file into the top 3
  but only 14/20 get the section there, and only 7/20 get it to rank 1. Inside one platform the
  snapshots overlap (three Spotify AI documents, three Deezer ones, two YouTube claim documents), so
  the right file often comes with the wrong neighbouring section.
- **The four multi-platform questions:** 3 of 4 hit with the filter (file and section) and 2 of 4
  without. The two that fail without the filter are the Spotify impersonation question and the
  SoundCloud AI-training question; the Spotify one fails with the filter too.
- **The YPP question** (`ypp-skip-ai-setting`) is rank 1 on file and section in both modes.
- **P1:** the only rank-1 misses are `soundcloud_monetization_terms.md` (SoundCloud's community
  guidelines come first, both modes) and `spotify_ai_protections_2025.md` (unfiltered). The same
  SoundCloud monetization chunk is the miss of `soundcloud-prompt-song-earn` in v2.

## Misses

Cases whose expected file is not in the top 3 (**file**), or whose file is there but the section is
not (**section**). `top 3` is `file::section` in rank order.

| case | mode | miss | expected | what came instead |
|---|---|---|---|---|
| suno-cancel-keep-earning | both | section | suno_faq_commercial::Do I still have commercial rights to my music? | three other sections of the same FAQ: cancel subscription, download restrictions, tier allowances |
| youtube-free-songs-get-paid | filtered | section | youtube_cid_eligibility::Exclusive rights | claim policy and "eligible for monetization" of youtube_cid_7037712 first; the right file only with "Content eligible for Content ID" |
| youtube-free-songs-get-paid | unfiltered | file | same | youtube_cid_7037712 (twice) and a Suno FAQ section |
| multi-spotify-sound-like-famous-singer | both | file | spotify_ai_protections_2025::Stronger impersonation rules | `spotify_ai_credits_help` (twice) and the provider overview; unfiltered also SoundCloud AI Abuse |
| spotify-older-releases-ai-note | filtered | section | spotify_ai_credits_provider::Backfill | credits help first, the provider file only with "Overview" |
| spotify-older-releases-ai-note | unfiltered | file | same | Apple Music memo, credits help (twice) |
| deezer-partly-ai-song | both | section | deezer_newsroom_2026_10::FAQ | Deezer's AI label (other file), then the right file with "How does Deezer detect and label…", then the July newsroom |
| soundcloud-prompt-song-earn | both | file | soundcloud_monetization_terms::2. Eligibility Criteria | community guidelines AI Abuse and sections of SoundCloud's terms of use; unfiltered also a Spotify credits section |
| suno-screen-record | unfiltered | file | suno_terms::Permitted Commercial Use | Amuse eligibility and two Suno FAQ sections |
| udio-whose-song | unfiltered | file | udio_terms::6.1 Ownership of the Services and Output | SoundCloud "Your Content", Amuse eligibility, Suno FAQ |
| distributor-ai-songs-earn-from-youtubers | unfiltered | file | distributor_amuse_ugc::Eligibility | Spotify credits help, YouTube "How to disclose", SoundCloud AI Abuse |
| multi-soundcloud-ai-learning-from-my-songs | unfiltered | file | soundcloud_terms_of_use::Grant of license | SoundCloud AI Abuse, Deezer's AI label, Deezer's July fraud section |

What the misses have in common (observations from this run, no change made):

- **`spotify_ai_credits_help.md` and SoundCloud's AI Abuse section attract unrelated "AI" questions.**
  They are general texts about AI on one platform and show up as distractors in 6 of the 12 rows above.
  Questions about *rules on voice or ownership* get pulled to *AI disclosure* texts.
- **Chunks written in contract language lose to chunks written in plain language.** The SoundCloud
  monetization eligibility clause (a long legal paragraph in which "100% GenAI" is one phrase) is not
  in the top 3 for the v2 question in either mode, and the P1 question that uses its wording only
  gets it at rank 2, behind the community guidelines.
- **Neighbouring sections in one file fill the top 3.** `suno-cancel-keep-earning` has the right file
  at rank 1 but three FAQ sections ahead of the right answer, which is a chunk-level, not a
  file-level, failure.

## Limits

- **Small and hand-made:** 30 questions, one phrasing each, one embedding model, two identical runs (hits
  repeat; the embedding API moves scores in the 4th decimal, so a close call could flip, and one more
  phrasing could move single cases). v2 was
  written by the same person who read the snapshots, so its expected sections are one reading.
- **One expected section per question.** Some questions have two defensible sections (the Suno FAQ
  rights and cancellation answers, the Deezer FAQ and detection sections), so the section numbers are
  a lower bound for "finds a useful chunk".
- **Chunk-level cut-offs:** hit@3 means the first three chunks. When two of them are from the same
  file the effective number of distinct files is lower; a node sees up to 4 chunks (more with
  several sources).
- **The filtered mode is an oracle for v2:** it uses the expected file's own source. A node picks its
  sources by platform, so a question that needs another platform's file (for example a YouTube
  question answered by `youtube_cid` or `youtube_music`) would score lower in a real run than here.
- **P1 has no expected sections** (the original set only labels files), so file + section is not
  measured for it; adding labels to P1 would be a change to that set and was not done here.
- **Retrieval only.** The nodes send queries the LLM wrote, usually closer to the clause wording than
  the creator questions here, and the agent can search again. These numbers say how hard the raw
  creator question is for the index, not how often a check finds its evidence.
- The `spotify_ai_credits_help.md` snapshot is the one file no v2 question targets, so it can only
  appear as a distractor.

## Reproduce

```bash
cd backend && uv run python evals/retrieval_eval.py
```

About 50 s and about 60 embedding calls (one per search; the filtered mode searches once per source).
Writes `evals/results/retrieval_eval.csv` and prints the table and the misses above.

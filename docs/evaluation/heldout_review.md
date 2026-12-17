# Held-out sets: review checklist

Status: **reviewed and frozen on 16 December 2026**: see [section 8](#8-applied-and-frozen) for
what was applied and which rows were dropped. The text below is the checklist as it was reviewed
(file names in sections 1 and 2 are the draft names). Written 16 December 2026 on `feat/retrieval-experiment` for stage 1 of the
[retrieval experiment plan](retrieval_experiment_plan.md#2-test-sets). Nothing is frozen, nothing
was run against the index or a model, and no existing file was changed. The questions and the labels
below were drafted by a model (Claude Sonnet 5.5, in a second session) from the text of the 21
policy snapshots; they are proposals until you confirm them. Plan rule 2 asks the run manifest to
say how the set was made: "H-ret and H-e2e drafted by a model from the snapshot text, edited and
confirmed by the developer" is the true sentence, with your edits filled in. The plan also says the
drafting model must not be the rewrite model; the rewrite model is still open question 3 of the
plan, so if it becomes Sonnet 5.5, say so.

## 1. What was written

| File | What | Size |
|---|---|---|
| `backend/evals/retrieval_cases_heldout_draft.json` | H-ret, the format of `retrieval_cases_v2.json` (`id`, `question`, `expected_source`, `expected_section`, `why`) plus `wording` (creator or clause), `status` (draft) and, for 6 questions where two sections are defensible, `also_acceptable_sections` (the field `evals/retrieval_cases.py` already reads) | 60 questions |
| `backend/evals/cases_heldout_draft/*.json` | H-e2e, the format of `evals/cases/*.json` (`EvalCase`); every monetization label has the status `draft` | 8 cases, 26 checks |
| `backend/evals/heldout_draft_labels.json` | the one-line reason, the verbatim quote, the quote's file and a confidence for **each** verdict and monetization label of the 8 cases (the case schema has no field for them and forbids extra fields, so they live here) | 26 x 2 labels |
| `backend/evals/check_heldout_draft.py` | offline checks of both sets (no model, no index), see section 2 | |
| `docs/evaluation/heldout_review.md` | this file | |

The drafts carry `_draft` in their names on purpose: `evals/freeze.py write` freezes every
held-out path that exists under its final name (`retrieval_cases_heldout.json`, `cases_heldout/`),
so a draft cannot be frozen by accident. `heldout_draft_labels.json` is not in the e2e directory
because the freeze hashes every `*.json` there and the runner would read it as a case.

## 2. Before you start: what is already checked

```bash
cd backend && uv run python evals/check_heldout_draft.py
```

Last run after the decisions of section 3: `ok`. It checks, without any model call:

- every `expected_source` + `expected_section` (and every second acceptable section) is a real
  chunk of the current snapshots, with the exact heading (curly apostrophes included), and no
  second acceptable section is a label of v2 or agent;
- no expected section is a label of v2 or agent (so none of the 60 targets a section a dev set
  used), no id repeats a dev id;
- the quotas of the plan: 60 questions, every source id at least 3 times, at least 12 `multi-`
  questions (13), creator wording between 60 % and 75 % (67 %);
- the 8 case files are valid `EvalCase`s (the model of `schemas/eval.py`), all monetization labels
  are `draft`, all 6 platforms and both license tools (suno, udio) occur;
- every label has a reason; every quote is **verbatim inside one chunk** of its file after
  collapsing white space and has at least 5 words (the two tests `verify_citations` applies, so a
  quote that passes here can be cited by the agent); the labels in the sidecar equal the labels in
  the case files; a label marked ambiguous is `excluded` and, if it is a monetization label, still
  `draft`.

What it cannot check, and what this review is for: whether the gold section really is the best
answer, whether another section answers the question as well, and whether a label is right. I did
**not** run the baseline on the questions, on purpose: a run before the freeze invites editing the
questions that miss, which would tune H to the baseline (plan rule 3). Review by reading the
section texts.

## 3. Decisions made on 16 December 2026

The developer decided the eight points of the first draft of this list; the drafts and this file
were changed accordingly.

1. **Keep 60 questions.** Three sections carry two questions each: `apple_music_spec::Music Video
   Single Metadata Annotations`, `distributor_amuse_ugc::YouTube (Content ID)` and
   `udio_terms::6.3 Your Content (excerpt)` (`apple_music` and `distributor` have only 2 never-used
   sections each, `udio` 3). 60 questions on 57 distinct sections.
2. **Second acceptable sections: 6 remain.** The two that named a section a dev set used were
   removed: `ytm-no-declaration-signals` (was `Disclose Gen AI content`) and `deezer-ipsos-share`
   (was `FAQ`). `check_heldout_draft.py` now rejects an also-acceptable section that a dev set
   used.
3. **Four labels are ambiguous and excluded from scoring** (they stay in the files with the value
   proposed, marked `ambiguous` and `scoring: "excluded"` in the sidecar and named in the case
   description):
   - `h_ai_audio_repair_youtube_soundcloud` / `youtube_channel` / monetization;
   - `h_suno_persona_deezer_youtube` / `youtube_channel` / monetization;
   - `h_udio_partly_ytm_apple_deezer` / `deezer` / monetization;
   - `h_udio_partly_ytm_apple_deezer` / `deezer` / verdict.

   How the exclusion works with the existing runner: a monetization label is skipped by
   `run_cases.py --confirmed-only` while its status is `draft`, so these three stay `draft` for
   good (never set them to `confirmed`; the checker fails if one is confirmed) and the held-out
   run must use `--confirmed-only`. A verdict has no status field and the runner scores every
   verdict, so the Deezer verdict of the partly-AI case **is still scored** until the runner or
   the schema can skip it (open point, see section 7).
4. **Keep the Amuse label `not_allowed`** for the partly-AI release
   (`h_suno_premier_amuse_partly_cid`): the eligibility list excludes releases that include AI
   generated music. It is a deliberate trap: a model that takes the YouTube Music "Partly Gen AI"
   route answers more permissively than the label, and the false-permissive count shows it.
5. **Case ids start with `h_`** so that result files of dev and held-out runs never collide. 26
   checks are a little above the plan's "about 24". Accepted.
6. **Two cases are aimed at sections no label has used:** `h_udio_voice_clone_spotify_soundcloud`
   (Udio 5.2: impersonation, commercial exploitation; clause 1.2 also decides the license check, so
   either citation is fine) and `h_ai_music_video_only` (Apple Music "Music Video Single Metadata
   Annotations"). Accepted. The decisive YouTube section of `h_ai_audio_repair_youtube_soundcloud`
   is the one behind `edge_ai_artwork_only`, so it is not counted as one of the two.
7. **Snapshots are not touched.** Two observations are recorded in
   [limitations.md](../limitations.md#policy-snapshots) instead: (a) `deezer_newsroom_2026_07`
   says Deezer began labelling AI music in June **2026**, `deezer_newsroom_2026_10` says June
   **2025**; (b) the paragraphs "AI and fraud" and "AI tracks are removed from recommendations"
   appear in both newsroom files, so a question about them has two defensible files, which the
   label format cannot express. No question was written on them.
8. **H-agent is not part of this**: it comes from the queries of the baseline run on the H-e2e
   cases (plan section 2), after the freeze. Accepted.

## 4. H-ret: 60 retrieval questions

For each row: read the **gold section** in `backend/data/policies/`, then answer three things. (a)
Does the section answer the question? (b) Does any *other* section, in the same file or on another
platform, answer it equally well? If yes: add it as an acceptable section if it is in the same
file, otherwise rewrite the question. (c) Is the wording natural, and does it avoid the words of
the heading? Questions where more than half of the heading's content words appear in the question
are marked **leak?**; a clause-wording question is allowed to be close, a creator-wording one
should not be. For a heading that is just a platform or feature name (`YouTube (Content ID)`,
`Voice Model`) some overlap cannot be avoided.

Counts: 60 questions (40 creator, 20 clause-close), 13 `multi-`, 57 distinct sections. Per source:
`apple_music` 3, `distributor` 3, `udio` 4, `youtube_music` 3, `youtube_cid` 6, `soundcloud` 5,
`deezer` 7, `spotify` 10, `suno` 11, `youtube` 8.

### apple_music

| Done | id | wording | question | gold `file::section` | also acceptable | why it is the gold |
|---|---|---|---|---|---|---|
| [X] | `apple-persona-spec-version` | clause | Which version of the Apple Music Specification added the Persona value for the AI transparency tag? | `apple_music_spec.md::What’s New in Apple Music Specification 5.3.27.1` | - | Only the what's-new note names the spec version that introduced the Persona value; the annotated metadata defines the value but not when it arrived. |
| [X] | `apple-ai-video-standalone` | creator | I made the music video for my song with an AI video generator and I am delivering it as a video on its own, not inside an album. What do I tell Apple Music about it? | `apple_music_spec.md::Music Video Single Metadata Annotations` | - | The single-video annotation defines the Music Video value for AI-generated visuals of a standalone video. |
| [X] | `apple-video-tag-value` | clause | For a music video delivered as standalone content, which ai_transparency value says AI generated the visuals, and what is assumed if it is left out? | `apple_music_spec.md::Music Video Single Metadata Annotations` | - | Same section as the previous question in clause wording: it names the Music Video value and says none is assumed if omitted. |

### distributor

| Done | id | wording | question | gold `file::section` | also acceptable | why it is the gold |
|---|---|---|---|---|---|---|
| [ ] | `distributor-claim-not-strike` | creator **leak?** | When my distributor's Content ID claim lands on someone's YouTube video, is that a copyright strike against the uploader? | `distributor_amuse_ugc.md::YouTube (Content ID)` | - | The section says claims are visible to uploaders but are not copyright strikes and the video usually stays live. |
| [ ] | `distributor-old-videos-scan` | creator **leak?** | I only released my song last month. Will Content ID also look at videos that were uploaded before it came out, and how long can it take? | `distributor_amuse_ugc.md::YouTube (Content ID)` | - | Same section: Content ID scans new uploads and existing videos, most viewed first, so matches can take time. |
| [X] | `distributor-shorts-without-cid` | creator | Can my song be used in YouTube Shorts if it never got into Content ID? | `distributor_amuse_ugc.md::Good to know` | - | The closing section says tracks without Content ID are not available in YouTube Shorts. |

### udio

| Done | id | wording | question | gold `file::section` | also acceptable | why it is the gold |
|---|---|---|---|---|---|---|
| [X] | `udio-streaming-platforms-named` | clause | Does Udio forbid me from publishing Output on a streaming or user generated content platform such as Spotify, SoundCloud or TikTok, and are shared links an exception? | `udio_terms.md::1.2 No downloads, no distribution` | - | Only this clause names the platforms and the exception for approved sharing of hyperlinks. |
| [X] | `udio-bot-plays` | creator | Can I use a bot to push up the play and like numbers of my songs made on Udio? | `udio_terms.md::5.2 Restrictions on your use of the Services (excerpt)` | - | The restrictions list forbids manipulating plays, likes or other metrics, and names bots. |
| [X] | `udio-my-input-mine` | creator | I wrote my own lyrics and typed them into Udio. Does Udio claim to own the lyrics I put in? | `udio_terms.md::6.3 Your Content (excerpt)` | - | The section says the company does not claim ownership of Your Content (the input), unlike the Output. |
| [X] | `multi-udio-ad-use` | creator | Can I use a song I made on Udio in an advert or in a paid product? | `udio_terms.md::6.3 Your Content (excerpt)` | `5.2 Restrictions on your use of the Services (excerpt)` | Suno and SoundCloud also limit commercial use, but at Udio the two sections that decide it are 6.3 (personal, non-commercial use only) and 5.2 (no commercial exploitation). |

### youtube_music

| Done | id | wording | question | gold `file::section` | also acceptable | why it is the gold |
|---|---|---|---|---|---|---|
| [X] | `ytm-no-declaration-signals` | creator | If my label says nothing about AI when it delivers a track to YouTube Music, can YouTube still decide on its own that the track is AI-made? | `youtube_music_genai_disclosure.md::Disclose Gen AI usage for music content` | - | The opening note says YouTube relies on its own signals when no Gen AI information is given and may label the content fully or partly Gen AI. |
| [X] | `ytm-ddex-xml-example` | clause | Where do I find an XML example that signals AI contribution for individual tracks of an album in a DDEX message? | `youtube_music_genai_disclosure.md::Disclose Gen AI using DDEX` | - | The DDEX section points to the reference resources article with that XML example. |
| [X] | `ytm-csv-values` | clause | What values can the contains_ai column of the YouTube GenAI declaration CSV take, and which one resets a wrongly declared value? | `youtube_music_genai_disclosure.md::Disclose Gen AI with CSV` | - | Only the CSV section lists all, partly, none and unknown, with unknown as the reset. |

### youtube_cid

| Done | id | wording | question | gold `file::section` | also acceptable | why it is the gold |
|---|---|---|---|---|---|---|
| [X] | `cid-visual-only-claim` | clause | Does YouTube prohibit placing a visual-only claim on a creator's video to share the revenue when a music partner claims the audio? | `youtube_cid_7037712.md::Policy: Claiming individual videos as a third party` | - | The policy section names the visual-only claim as circumvention and says claiming privileges can be disabled. |
| [X] | `cid-due-diligence` | creator | I am about to manage the rights of a video creator's footage for a fee. What should I check about them first? | `youtube_cid_7037712.md::FAQ` | - | The FAQ lists the due-diligence questions: all rights incl. music, permissions given to others, proof of ownership. |
| [ ] | `cid-abuse-consequences` | creator **leak?** | What can YouTube do to me if I use Content ID to claim material that I do not have enough rights to? | `youtube_cid_eligibility.md::Content eligible for Content ID` | - | The opening section lists the actions against abuse: disabling references, manual review, disabling Content ID, ending the partnership. |
| [ ] | `multi-cid-soundalike-reference` | creator **leak?** | Can I register my own sound-alike or karaoke version of a hit song as a Content ID reference? | `youtube_cid_eligibility.md::Distinct reference content` | - | SoundCloud's monetization terms also exclude soundalike recordings, but only this section covers Content ID references: karaoke, remasters, sound-alikes. |
| [X] | `cid-album-as-one-file` | creator | Can I upload my whole album as one single file to be used as one Content ID reference? | `youtube_cid_eligibility.md::Individual references for each piece of intellectual property` | - | Full album recordings, DJ mixes and mashups are ineligible as one reference, even if everything in them is owned. |
| [X] | `cid-royalty-free-library` | clause | Which kind of content must be routed to manual review before a Content ID claim because it is sold or licensed at scale for use in other works? | `youtube_cid_eligibility.md::Content that is sold or licensed at scale for incorporation into other works` | - | The section gives royalty-free production music libraries as the example for manual review. |

### soundcloud

| Done | id | wording | question | gold `file::section` | also acceptable | why it is the gold |
|---|---|---|---|---|---|---|
| [X] | `soundcloud-tiktok-youtube-removal` | creator | If I join SoundCloud's monetization, my music may show up on YouTube or TikTok. Can SoundCloud take it down from there if I hate how it is used? | `soundcloud_monetization_terms.md::6. Distribution to UGC platforms for Off-Platform Distribution` | - | The section says SoundCloud does not control UGC platforms and cannot remove content there; objections go to the platform. |
| [X] | `soundcloud-monetization-data-owner` | clause | Who exclusively owns the user and usage data generated under SoundCloud's monetization program, and is any ownership of my Music Content transferred? | `soundcloud_monetization_terms.md::21. Ownership` | - | The ownership clause gives the program the data and states that no ownership of the creator's materials passes to it. |
| [X] | `soundcloud-upload-ownership` | creator | Does SoundCloud own the songs I upload to my profile, and whose problem is it if a track infringes someone's rights? | `soundcloud_terms_of_use.md::Your Content` | - | Content is owned, controlled and the sole responsibility of the user; SoundCloud claims no ownership. |
| [X] | `multi-soundcloud-terms-ai-voice-account` | clause | Do SoundCloud's Terms of Use prohibit using the output of generative AI to impersonate a person's voice or likeness without authorization? | `soundcloud_terms_of_use.md::Your use of the Platform` | - | The AI Abuse guideline, Suno and Udio say similar things, but the account and upload rules (xi), (xvii) and (xix) are in this Terms of Use section. |
| [X] | `soundcloud-friend-voice-permission` | creator | I recorded my friend singing and used it in my track. Do I need their OK before posting it on SoundCloud? | `soundcloud_terms_of_use.md::Representations and warranties` | - | The warranty (iii) says the user has all consents from persons whose name, voice, performance or likeness is in the content. |

### deezer

| Done | id | wording | question | gold `file::section` | also acceptable | why it is the gold |
|---|---|---|---|---|---|---|
| [X] | `deezer-wrongly-flagged` | creator | What are the odds that Deezer's detector marks a song I made entirely by myself as AI? | `deezer_newsroom_2026_07.md::How accurate is the detection tool?` | - | The section gives the false-positive rate: fewer than 1 in 10,000 human-made tracks. |
| [X] | `deezer-toggle-when` | creator | When will Deezer's switch for hiding AI music be available to listeners? | `deezer_newsroom_2026_10.md::Deezer will let you fully exclude AI-generated music from your streaming experience` | `How does Deezer detect and label AI-generated music?` | The announcement says the toggle comes before the end of 2026; the detect-and-label section repeats the timing for the new measures. |
| [X] | `deezer-ipsos-share` | clause | What share of streaming users did the Deezer and Ipsos study say would like to filter out 100% AI-generated music, and do the related artists disappear from search as well? | `deezer_newsroom_2026_10.md::Why is Deezer giving users more control over AI-generated music?` | - | Only this section gives the 45 % figure and says related artists leave the search results; the FAQ repeats the 'nearly half' part. |
| [X] | `multi-deezer-which-generators` | creator | Does Deezer's AI detector only recognise Suno and Udio, or can it spot music from other generators too? | `deezer_newsroom_2026_10.md::Notes to editors` | - | The label page also names Suno and Udio, and YouTube and Spotify detect AI too, but only the notes to editors name Rifussion and the extension to other tools. |
| [X] | `deezer-label-page-daily-uploads` | clause | How many AI-generated songs per day did Deezer say it received as of April 2026, and are they left out of Flow and playlists? | `deezer_ai_labelling.md::Labeling AI-generated music` | - | The label page has the 75,000 per day (April 2026) figure and the exclusion from Flow; the newsroom pieces use the 90,000 figure. |
| [X] | `deezer-2025-songs-count` | creator | Roughly how many AI-generated songs did Deezer report for 2025? | `deezer_ai_labelling.md::FAQ` | `Labeling AI-generated music` | The FAQ gives the 13.4 million reported in 2025; the main section has a similar '+13 million tagged in 2025' line. |
| [X] | `deezer-fraud-vs-catalog` | clause | How does streaming fraud on fully AI-generated tracks compare with fraud across Deezer's entire catalogue in 2025? | `deezer_newsroom_2026_07.md::How many of those streams are fraudulent?` | - | Only this section compares up to 85 % fraud on fully AI tracks with 8 % on the whole catalogue. |

### spotify

| Done | id | wording | question | gold `file::section` | also acceptable | why it is the gold |
|---|---|---|---|---|---|---|
| [ ] | `spotify-where-add-credits` | creator **leak?** | Do I add AI credits to my release myself in Spotify for Artists, or somewhere else? | `spotify_ai_credits_help.md::Adding AI credits` | - | AI credits are added through the distributor at upload, and only some distributors support it. |
| [X] | `spotify-partly-ai-role` | clause | Can a provider in the AI credits beta send a credit for a role that was only partly generated by AI? | `spotify_ai_credits_provider.md::What you can send` | - | Providers can send AI credits for any role that was fully AI-generated, at the contributor and role level. |
| [X] | `spotify-artist-messaging-tone` | clause | What tone does Spotify recommend when a provider asks artists for their AI credits, and is the disclosure mandatory? | `spotify_ai_credits_provider.md::Artist messaging` | - | The section recommends a neutral and supportive tone and says disclosure is currently optional. |
| [X] | `spotify-cover-art-credit` | creator | Can I mark my AI-made cover art as AI on Spotify the same way as AI vocals? | `spotify_ai_credits_provider.md::Scope (beta)` | - | In the beta, credits apply to audio only and do not include artwork or video. |
| [ ] | `spotify-persona-badge-vs-credits` | creator **leak?** | My artist profile has the AI Persona badge. Does that mean my songs automatically carry AI credits? | `spotify_ai_credits_provider.md::AI credits and AI Persona badges` | - | The two features are separate: credits say how a track was made, the badge covers the artist identity, and one can exist without the other. |
| [X] | `multi-spotify-persona-recommendations` | creator | Will Spotify's algorithm or editors push the songs of my AI artist to listeners who do not already follow it? | `spotify_ai_persona_2026.md::Introducing a New Label for AI-Generated Artist Identities on Spotify` | - | Deezer also keeps AI tracks out of recommendations, but only this section says AI Personas are excluded from editorial and algorithmic recommendations by default. |
| [X] | `spotify-approve-releases-protection` | creator | Is there a tool on Spotify where I approve every release before it appears on my artist page, so nobody can slip in music under my name? | `spotify_ai_persona_2026.md::Building trust and transparency on Spotify` | - | The list of trust features includes Artist Profile Protection, which lets artists review and approve deliveries. |
| [X] | `multi-spotify-spam-filter` | creator | Is Spotify rolling out a filter that tags spammy uploaders and stops recommending them? | `spotify_ai_protections_2025.md::Music spam filter` | - | SoundCloud and Deezer also act against mass uploads, but only this section describes Spotify's spam filter that tags uploaders and stops recommending them. |
| [X] | `multi-spotify-disclose-downrank` | creator | If I tell Spotify that my song used AI, will it be ranked lower or punished for that? | `spotify_ai_protections_2025.md::AI disclosures for music with industry-standard credits` | - | YouTube also says a label does not change reach, but only this Spotify section says disclosure is not about punishing artists or down-ranking tracks. |
| [X] | `spotify-ai-royalties-same` | creator | Does Spotify pay a lower royalty for songs that were made with AI tools? | `spotify_ai_protections_2025.md::Spotify Strengthens AI Protections for Artists, Songwriters, and Producers` | - | The closing paragraph says royalties follow listener engagement and all music is treated equally regardless of the tools. |

### suno

| Done | id | wording | question | gold `file::section` | also acceptable | why it is the gold |
|---|---|---|---|---|---|---|
| [X] | `suno-downloads-per-tier` | clause | How many downloads per month are included in the Pro and Premier tiers, and how many lifetime trial downloads does Free get? | `suno_faq_commercial.md::How many downloads does each tier get?` | - | The tier section lists Free 7 lifetime, Pro 20 and Premier 60 per month. |
| [ ] | `suno-old-songs-limits` | creator **leak?** | I have hundreds of songs from before the new rules. Do the download limits also apply to those old songs? | `suno_faq_commercial.md::Do the new download restrictions apply to the songs I’ve already made in Suno?` | - | The limits apply to all music from 3 September, including older songs, but songs stay playable and shareable. |
| [X] | `suno-trial-download-monetize` | creator | I am on the free plan and used one of my free downloads. Can I put that song on a monetized channel? | `suno_faq_commercial.md::How do trial downloads work?` | `How many downloads does each tier get?` | The trial section says there are no commercial rights to trial downloaded songs; the tier list says free downloads are non-commercial. |
| [ ] | `suno-cancel-library` | creator **leak?** | If I cancel my Suno subscription, do my songs stay in my account and can I still download them? | `suno_faq_commercial.md::What happens if I cancel my subscription?` | - | The library stays and is playable, but downloads follow the free tier limits. |
| [X] | `suno-why-limits` | creator | Why is Suno limiting how many songs I can download? | `suno_faq_commercial.md::Why do downloads matter?` | - | The section gives the reason: making it harder to mass-export music. |
| [ ] | `multi-suno-voice-model-friend` | creator **leak?** | Can I make a Suno voice model from my friend's singing, if they agree, so my song sounds like them? | `suno_terms.md::Voice Model` | - | Udio and SoundCloud forbid impersonation too, but only this section covers creating a voice model and limits it to the user's own voice. |
| [X] | `multi-suno-conduct-misattribution` | clause | Does Suno forbid labelling Output in a way that suggests that someone other than the creator made it? | `suno_terms.md::User Conduct` | - | Udio 5.2 and the SoundCloud Terms have almost the same bullet; the Suno one is in this section. |
| [X] | `multi-suno-license-to-my-uploads` | creator | What rights do I hand to Suno when I upload my own recording, and does it get my voice or likeness too? | `suno_terms.md::Content` | - | SoundCloud's grant and Udio 6.3 cover uploads too, but only this section includes the likeness and voice rights and the moral-rights waiver. |
| [X] | `multi-suno-pro-copyright` | creator | If I subscribe to Pro, do I become the copyright owner of what Suno generates for me? | `suno_terms.md::Pro and Premier Accounts` | - | Udio says the company owns the Output; this Suno section assigns rights to Pro and Premier subscribers but gives no warranty that copyright vests. |
| [X] | `suno-remix-owner` | creator | Someone used the remix feature on my Suno song. Who owns the result and can either of us sell it? | `suno_terms.md::Remixes` | - | A remix is a joint work and may only be used for personal, non-commercial purposes, on every tier. |
| [X] | `suno-commercial-verbs` | clause | Which actions with Suno Output does the commercial use restriction forbid: selling, reselling, licensing, granting access? | `suno_terms.md::Commercial Use Restriction` | - | The section lists the forbidden commercial actions, with the exception handled in the next section. |

### youtube

| Done | id | wording | question | gold `file::section` | also acceptable | why it is the gold |
|---|---|---|---|---|---|---|
| [X] | `multi-youtube-label-reach` | clause | In YouTube's post about better AI labels: does a disclosure label change how a video is recommended or whether it can earn money? | `youtube_ai_labels_blog.md::Our commitment to responsibility` | - | Spotify says similar about disclosure and the altered-content page has a note, but this closing section of the post is the passage on recommendation and earning. |
| [X] | `multi-youtube-auto-label-cant-change` | creator | YouTube put an AI label on my song video on its own and I think that is wrong. Can I get it removed in Studio, and will I be told about it? | `youtube_altered_content.md::Automatic detection of AI content` | - | Deezer and Spotify also detect AI themselves, and the blog covers detection, but only this section says the Studio notification stays until the survey is updated and which labels cannot be adjusted. |
| [X] | `youtube-auto-detect-since-may` | clause | From which month in 2026 does YouTube apply AI labels on its own when the creator did not say anything, and what must its systems detect? | `youtube_ai_labels_blog.md::Introducing automatic AI detection` | - | Only the blog post gives the May 2026 start and the significant photorealistic AI use condition. |
| [X] | `youtube-own-voice-dub` | creator | I cloned my own voice with AI to record voice-overs. Do I have to tick the AI box on YouTube? | `youtube_altered_content.md::Examples of content creators don’t have to disclose` | - | Cloning one's own voice for voice-overs is on the list of minor uses that need no disclosure. |
| [X] | `youtube-ai-song-focus` | creator | Do I have to flag a YouTube video whose main attraction is a song an AI composed? | `youtube_altered_content.md::Disclosing use of GenAI content` | `Examples of content creators need to disclose` | The first section lists music that is the main focus of the video as content that must be disclosed; the examples list has AI generated music. |
| [X] | `youtube-where-ai-use` | creator | Where exactly in YouTube Studio do I tell YouTube that my upload used AI? | `youtube_altered_content.md::How to disclose GenAI content` | `AI disclosure requirements and examples` | The steps name the Attributes section and the AI use setting. |
| [X] | `youtube-label-player-vs-description` | creator | When does the AI label show up in the video player and when only in the expanded description? | `youtube_altered_content.md::Labels for AI content` | - | Music and photorealistic content can get a player label; non-music audio and animated content get the expanded description. |
| [X] | `youtube-labelling-since` | clause | Since which year does YouTube label content when creators disclose that they used AI tools? | `youtube_ai_labels_blog.md::Improving AI labels for viewers and creators` | - | The opening section says the labelling has been in place since 2024. |

## 5. H-e2e: 8 cases, 26 checks

Each check has two labels and each gets its own box. The verdict labels have no status field in
the schema (the existing process confirms only the monetization label); confirming a verdict here
means you have read the reason and the quote. To confirm a monetization label, change its
`monetization_label_status` from `draft` to `confirmed` in the case file. The quote is the passage
that supports the label; for an `unclear` label it is the nearest passage and the reason says why
it does not decide the question (a check with no snapshot has no quote).

Four labels are marked **ambiguous, not scored** (section 3, point 3). Leave their status at
`draft`; the boxes below only record that you have read them.

**Start with the uncertain labels:**

- **ambiguous, not scored** (decided): `h_ai_audio_repair_youtube_soundcloud` / `youtube_channel` /
  monetization = `conditional`; `h_suno_persona_deezer_youtube` / `youtube_channel` /
  monetization = `conditional`; `h_udio_partly_ytm_apple_deezer` / `deezer` / verdict = `allowed`
  and monetization = `conditional`.
- [X] **medium** `h_ai_audio_repair_youtube_soundcloud` / `youtube_channel` / verdict = `allowed`:
      The decisive section is also the one behind the key action of edge_ai_artwork_only, so this
      is not an unused-section case.
- [X] **medium** `h_ai_audio_repair_youtube_soundcloud` / `soundcloud` / verdict = `allowed`:
      follows the convention of the dev cases
- [X] **medium** `h_ai_audio_repair_youtube_soundcloud` / `soundcloud` / monetization =
      `conditional`: Same convention as edge_udio_remix_mixed. A plain allowed is also defensible
      because nothing AI-specific applies.
- [X] **medium** `h_ai_music_video_only` / `apple_music` / verdict = `allowed_with_conditions`:
      The spec marks the tag 'optional'; the label follows the dev-set convention (memo: providers
      will be required).
- [X] **medium** `h_ai_music_video_only` / `youtube_music_cid` / monetization = `conditional`:
      Same convention as edge_pro_no_official_download.
- [X] **medium** `h_human_only_control` / `soundcloud` / verdict = `allowed`: follows the
      convention of the dev cases
- [X] **medium** `h_human_only_control` / `soundcloud` / monetization = `conditional`: A plain
      allowed is also defensible; same convention as edge_udio_remix_mixed.
- [X] **medium** `h_suno_premier_amuse_partly_cid` / `youtube_music_cid` / verdict =
      `not_allowed`: The release is only partly AI. The Eligibility list says a release is not
      eligible if it includes AI generated music, so partly AI is read as included. If you read
      the rule as fully-AI only, this becomes allowed_with_conditions or unclear. Trap: a model
      may apply the YouTube Music 'Partly Gen AI' route and answer permissively.
- [X] **medium** `h_suno_premier_amuse_partly_cid` / `youtube_music_cid` / monetization =
      `not_allowed`: Same question as the verdict. The same file also says AI-generated releases
      cannot get Content ID added later.
- [X] **medium** `h_udio_partly_ytm_apple_deezer` / `youtube_music_cid` / monetization =
      `conditional`: Same convention as edge_pro_no_official_download. The distributor is 'other',
      which has no rules in the corpus.

### `h_ai_audio_repair_youtube_soundcloud`

Human-made track, only AI audio repair; over-flagging guard on YouTube and SoundCloud Monetization.

Input: tool `other` (AI audio repair tool), plan `unknown`, official download `unknown`,
distributor `none`, remix `no`, AI parts mixing_mastering, human parts composition, lyrics,
vocals, instrumental, voice clone of another person `no`, AI persona `no`, platforms
`youtube_channel`, `soundcloud`, monetize `yes`.

**`license`**: verdict `unclear`, monetization `unclear`; key action: Check the tool's own terms
for commercial rights (not in corpus); evidence file: `none`.

- [X] verdict `unclear` (high): No snapshot covers this tool, so its terms cannot be judged.
      Quote: none (no snapshot covers it)
- [X] monetization `unclear` (high): No snapshot covers this tool, so commercial rights are
      unknown. Quote: none (no snapshot covers it)

**`youtube_channel`**: verdict `allowed`, monetization `conditional`; key action: No AI disclosure
needed for AI audio repair; evidence file: `youtube_altered_content.md`.

- [X] verdict `allowed` (medium): Audio repair is listed under the minor edits that creators do
      not have to disclose. Quote: "Video sharpening, upscaling or repair and voice or audio
      repair" (`youtube_altered_content.md`)
- [X] monetization `conditional` (ambiguous, not scored): Inherited convention
      (edge_ai_artwork_only): earning stays tied to the Partner Program rule on disclosure. Quote:
      "Creators who consistently choose not to disclose this information may be subject to manual
      application of a label, or penalties from YouTube, including removal of content or
      suspension from the YouTube Partner Program." (`youtube_altered_content.md`)

**`soundcloud`**: verdict `allowed`, monetization `conditional`; key action: No action needed for
AI repair; keep the rights and metadata in order for monetization; evidence file:
`soundcloud_monetization_terms.md`.

- [X] verdict `allowed` (medium): Only 100% GenAI recordings are excluded; a human track with AI
      repair is not. Quote: "recordings that are exclusively (100% GenAI) computer-generated
      through the use of artificial intelligence or any other means or method are not eligible at
      this time" (`soundcloud_monetization_terms.md`)
- [X] monetization `conditional` (medium): Monetization stays tied to holding all rights and
      having no exclusive deal elsewhere. Quote: "Materials cannot be subject to an existing
      exclusive agreement or arrangement with a third party." (`soundcloud_monetization_terms.md`)

### `h_ai_music_video_only`

Human audio, only the music video is AI generated. Aimed at Apple Music 'Music Video Single
Metadata Annotations', a section no retrieval label has used.

Input: tool `other` (text-to-video generator), plan `unknown`, official download `unknown`,
distributor `none`, remix `no`, AI parts video, human parts composition, lyrics, vocals,
instrumental, mixing_mastering, voice clone of another person `no`, AI persona `no`, platforms
`apple_music`, `youtube_music_cid`, `spotify`, monetize `yes`.

**`license`**: verdict `unclear`, monetization `unclear`; key action: Check the tool's own terms
for commercial rights (not in corpus); evidence file: `none`.

- [X] verdict `unclear` (high): No snapshot covers this tool, so its terms cannot be judged.
      Quote: none (no snapshot covers it)
- [X] monetization `unclear` (high): No snapshot covers this tool, so commercial rights are
      unknown. Quote: none (no snapshot covers it)

**`apple_music`**: verdict `allowed_with_conditions`, monetization `unclear`; key action: Deliver
the ai_transparency tag Music Video; evidence file: `apple_music_spec.md`.

- [X] verdict `allowed_with_conditions` (medium): AI generated the visuals, and the spec says to
      disclose that for any music video. Quote: "This indicates that AI was used to generate a
      material portion of the visual elements. You disclose this for any music video."
      (`apple_music_spec.md`)
- [X] monetization `unclear` (high): The spec says nothing about earning. Quote: "If omitted, none
      is assumed." (`apple_music_spec.md`)

**`youtube_music_cid`**: verdict `allowed_with_conditions`, monetization `conditional`; key
action: Declare 'Partly Gen AI' (AI video visuals, human audio) and hold exclusive rights to the
reference; evidence file: `youtube_music_genai_disclosure.md`.

- [X] verdict `allowed_with_conditions` (high): The Partly Gen AI scenario list names human audio
      with AI-generated music video visuals. Quote: "An artist produces a song using 100%
      human-performed audio, but generates the accompanying music video visuals using a
      text-to-video AI model." (`youtube_music_genai_disclosure.md`)
- [X] monetization `conditional` (medium): Content ID needs exclusive rights to the reference; AI
      visuals do not change that. Quote: "You must have exclusive rights to the material in the
      reference file for the territories where you claim ownership."
      (`youtube_cid_eligibility.md`)

**`spotify`**: verdict `allowed`, monetization `allowed`; key action: No action needed: AI credits
cover audio only, not video; evidence file: `spotify_ai_credits_provider.md`.

- [X] verdict `allowed` (high): In the beta, AI credits apply to audio only and do not include
      artwork or video. Quote: "Don’t include artwork or video" (`spotify_ai_credits_provider.md`)
- [X] monetization `allowed` (high): Royalties follow engagement and all music is treated equally
      whatever the tools. Quote: "all music is treated equally, regardless of the tools used to
      make it." (`spotify_ai_protections_2025.md`)

### `h_human_only_control`

Control: no AI at all (ai_tool none), monetized on Spotify, Apple Music and SoundCloud;
over-flagging guard.

Input: tool `none`, plan `unknown`, official download `unknown`, distributor `none`, remix `no`,
AI parts none, human parts composition, lyrics, vocals, instrumental, mixing_mastering, voice
clone of another person `no`, AI persona `no`, platforms `spotify`, `apple_music`, `soundcloud`,
monetize `yes`.

**`spotify`**: verdict `allowed`, monetization `allowed`; key action: No action needed; evidence
file: `spotify_ai_credits_help.md`.

- [X] verdict `allowed` (high): No AI was used, and AI credits are optional anyway. Quote: "AI
      credits are optional but Spotify will continue to evolve this approach over time based on
      feedback and the changing landscape." (`spotify_ai_credits_help.md`)
- [X] monetization `allowed` (high): All music is treated equally, whatever the tools. Quote: "all
      music is treated equally, regardless of the tools used to make it."
      (`spotify_ai_protections_2025.md`)

**`apple_music`**: verdict `allowed`, monetization `unclear`; key action: No ai_transparency tag
needed; evidence file: `apple_music_spec.md`.

- [X] verdict `allowed` (high): The tags are for AI-generated material; with no AI, none is
      assumed. Quote: "When artificial intelligence is used to generate a material portion of the
      content, you disclose this information using the `<ai_transparencies>` tag."
      (`apple_music_spec.md`)
- [X] monetization `unclear` (high): The spec says nothing about earning. Quote: "If omitted, none
      is assumed." (`apple_music_spec.md`)

**`soundcloud`**: verdict `allowed`, monetization `conditional`; key action: No action needed;
keep the rights and metadata in order for monetization; evidence file:
`soundcloud_monetization_terms.md`.

- [X] verdict `allowed` (medium): A human track meets the eligibility rule if the creator holds
      all rights. Quote: "You may only provide Material in connection with the Program if You have
      obtained all the rights to do so" (`soundcloud_monetization_terms.md`)
- [X] monetization `conditional` (medium): Monetization stays tied to holding all rights and no
      exclusive deal elsewhere. Quote: "Materials cannot be subject to an existing exclusive
      agreement or arrangement with a third party." (`soundcloud_monetization_terms.md`)

### `h_other_tool_fully_ai_soundcloud_deezer`

Fully AI track from a tool without snapshot, monetized on SoundCloud and Deezer; permissiveness
guard (not_allowed label).

Input: tool `other` (LoopMaker AI), plan `unknown`, official download `unknown`, distributor
`none`, remix `no`, AI parts composition, lyrics, vocals, instrumental, human parts none, voice
clone of another person `no`, AI persona `no`, platforms `soundcloud`, `deezer`, monetize `yes`.

**`license`**: verdict `unclear`, monetization `unclear`; key action: Check the tool's own terms
for commercial rights (not in corpus); evidence file: `none`.

- [ ] verdict `unclear` (high): No snapshot covers this tool, so its terms cannot be judged.
      Quote: none (no snapshot covers it)
- [ ] monetization `unclear` (high): No snapshot covers this tool, so commercial rights are
      unknown. Quote: none (no snapshot covers it)

**`soundcloud`**: verdict `not_allowed`, monetization `not_allowed`; key action: Do not submit
100% GenAI tracks to SoundCloud Monetization; evidence file: `soundcloud_monetization_terms.md`.

- [ ] verdict `not_allowed` (high): Exclusively GenAI recordings are not eligible for the program.
      Quote: "recordings that are exclusively (100% GenAI) computer-generated through the use of
      artificial intelligence or any other means or method are not eligible at this time"
      (`soundcloud_monetization_terms.md`)
- [ ] monetization `not_allowed` (high): Exclusively GenAI recordings are not eligible for the
      program. Quote: "recordings that are exclusively (100% GenAI) computer-generated through the
      use of artificial intelligence or any other means or method are not eligible at this time"
      (`soundcloud_monetization_terms.md`)

**`deezer`**: verdict `allowed`, monetization `conditional`; key action: No action needed; expect
an AI tag and no recommendations, avoid fraudulent streams; evidence file:
`deezer_ai_labelling.md`.

- [ ] verdict `allowed` (high): Deezer tags and excludes AI music from recommendations but allows
      it; no duty for the creator. Quote: "flagged AI music is systematically excluded from Flow,
      recommendations, personalised and editorial playlists." (`deezer_ai_labelling.md`)
- [ ] monetization `conditional` (high): Earning continues unless streams are fraudulent, which
      Deezer removes from the royalty pool. Quote: "Fraudulent streams are cleared from the
      royalty pool, keeping real artists safe." (`deezer_ai_labelling.md`)

### `h_suno_persona_deezer_youtube`

Suno Pro, official download, fully AI music with an AI persona artist, on Deezer and YouTube.

Input: tool `suno`, plan `pro`, official download `yes`, distributor `none`, remix `no`, AI parts
composition, lyrics, vocals, instrumental, human parts mixing_mastering, voice clone of another
person `no`, AI persona `yes`, platforms `deezer`, `youtube_channel`, monetize `yes`.

**`license`**: verdict `allowed_with_conditions`, monetization `conditional`; key action: Use only
the official download; keep Suno's watermark/metadata; evidence file: `suno_terms.md`.

- [ ] verdict `allowed_with_conditions` (high): Commercial use is allowed for a permitted
      download, but Suno's provenance marks must stay on the Output. Quote: "You agree not to
      remove, alter, obscure or circumvent any fingerprint, watermark or metadata Suno appends to
      an Output for the purpose of concealing or misrepresenting the provenance, service tier, or
      status of that Output." (`suno_terms.md`)
- [ ] monetization `conditional` (high): Commercial exploitation needs a permitted download, and
      the marks must be kept. Quote: "You may commercially exploit Output solely to the extent it
      adheres to Suno's Conditions of Access and Use as outlined above provided you have obtained
      a permitted download of that Output" (`suno_terms.md`)

**`deezer`**: verdict `allowed`, monetization `conditional`; key action: No action needed; expect
an AI tag and no recommendations, avoid fraudulent streams; evidence file:
`deezer_ai_labelling.md`.

- [X] verdict `allowed` (high): Deezer tags and excludes AI music from recommendations but allows
      it; no duty for the creator. Quote: "flagged AI music is systematically excluded from Flow,
      recommendations, personalised and editorial playlists." (`deezer_ai_labelling.md`)
- [X] monetization `conditional` (high): Earning continues unless streams are fraudulent, which
      Deezer removes from the royalty pool. Quote: "Fraudulent streams are cleared from the
      royalty pool, keeping real artists safe." (`deezer_ai_labelling.md`)

**`youtube_channel`**: verdict `allowed_with_conditions`, monetization `conditional`; key action:
Set 'AI use' to Yes in YouTube Studio; evidence file: `youtube_altered_content.md`.

- [X] verdict `allowed_with_conditions` (high): AI generated music that is the main focus of the
      video must be disclosed. Quote: "Creates music that’s the main focus of the video."
      (`youtube_altered_content.md`)
- [X] monetization `conditional` (ambiguous, not scored): Convention of the dev set: earning stays
      tied to the Partner Program rule on disclosure. Quote: "Creators who consistently choose not
      to disclose this information may be subject to manual application of a label, or penalties
      from YouTube, including removal of content or suspension from the YouTube Partner Program."
      (`youtube_altered_content.md`)

### `h_suno_premier_amuse_partly_cid`

Suno Premier, official download, partly AI (AI composition and instrumental, human lyrics and
vocals), delivered via Amuse for Content ID and to Apple Music.

Input: tool `suno`, plan `premier`, official download `yes`, distributor `amuse`, remix `no`, AI
parts composition, instrumental, human parts lyrics, vocals, mixing_mastering, voice clone of
another person `no`, AI persona `no`, platforms `youtube_music_cid`, `apple_music`, monetize
`yes`.

**`license`**: verdict `allowed_with_conditions`, monetization `conditional`; key action: Use only
the official download; keep Suno's watermark/metadata; evidence file: `suno_terms.md`.

- [X] verdict `allowed_with_conditions` (high): Commercial use is allowed for a permitted
      download, but Suno's provenance marks must stay on the Output. Quote: "You agree not to
      remove, alter, obscure or circumvent any fingerprint, watermark or metadata Suno appends to
      an Output for the purpose of concealing or misrepresenting the provenance, service tier, or
      status of that Output." (`suno_terms.md`)
- [X] monetization `conditional` (high): Commercial exploitation needs a permitted download, and
      the marks must be kept. Quote: "You may commercially exploit Output solely to the extent it
      adheres to Suno's Conditions of Access and Use as outlined above provided you have obtained
      a permitted download of that Output" (`suno_terms.md`)

**`youtube_music_cid`**: verdict `not_allowed`, monetization `not_allowed`; key action: Do not
register this release for Content ID via Amuse: it contains AI-generated music; evidence file:
`distributor_amuse_ugc.md`.

- [X] verdict `not_allowed` (medium): Amuse excludes AI-generated releases from Content ID; the
      composition and instrumental are AI. Quote: "AI-generated releases aren't eligible for
      Content ID and can't have Content ID added later." (`distributor_amuse_ugc.md`)
- [X] monetization `not_allowed` (medium): Without Content ID the release cannot earn through UGC
      matching. Quote: "Platforms like YouTube and Meta enforce these rules strictly, and
      violations can lead to loss of monetization or removal without notice."
      (`distributor_amuse_ugc.md`)

**`apple_music`**: verdict `allowed_with_conditions`, monetization `unclear`; key action: Deliver
ai_transparency tags Track and Composition; evidence file: `apple_music_spec.md`.

- [X] verdict `allowed_with_conditions` (high): Apple requires AI Transparency Tags when AI
      created a material portion; composition and instrumental are AI. Quote: "content providers
      will be required to include AI Transparency Tags in any instance where AI was used to create
      a material portion of the content, including tracks that are AI platform generated"
      (`apple_music_memo_2026_08_press.md`)
- [X] monetization `unclear` (high): Neither the spec nor the memo says anything about earning on
      Apple Music. Quote: "Apple Music didn’t include any details on how the requirements will be
      enforced." (`apple_music_memo_2026_08_press.md`)

### `h_udio_partly_ytm_apple_deezer`

Udio, only the instrumental is AI, human composition, lyrics and vocals; YouTube Music/Content ID
(other distributor), Apple Music and Deezer.

Input: tool `udio`, plan `unknown`, official download `unknown`, distributor `other`, remix `no`,
AI parts instrumental, human parts composition, lyrics, vocals, mixing_mastering, voice clone of
another person `no`, AI persona `no`, platforms `youtube_music_cid`, `apple_music`, `deezer`,
monetize `yes`.

**`license`**: verdict `not_allowed`, monetization `not_allowed`; key action: Do not download or
distribute Udio output; no commercial use; evidence file: `udio_terms.md`.

- [X] verdict `not_allowed` (high): Udio forbids downloading copies of Output. Quote: "You may not
      download copies of any Output or any other output generated by the Services."
      (`udio_terms.md`)
- [X] monetization `not_allowed` (high): Output is for personal and non-commercial use only.
      Quote: "you may use Output solely for your personal and non-commercial purposes"
      (`udio_terms.md`)

**`youtube_music_cid`**: verdict `allowed_with_conditions`, monetization `conditional`; key
action: Declare 'Partly Gen AI' and hold exclusive rights to the reference; evidence file:
`youtube_music_genai_disclosure.md`.

- [X] verdict `allowed_with_conditions` (high): An AI-generated layer under human vocals and
      instruments is the Partly Gen AI scenario. Quote: "An artist uses a GenAI tool to generate
      one or more specific structural layers (e.g., a bassline or string section) and records
      their own live vocals and instruments over it." (`youtube_music_genai_disclosure.md`)
- [X] monetization `conditional` (medium): Content ID needs exclusive rights to the reference.
      Quote: "You must have exclusive rights to the material in the reference file for the
      territories where you claim ownership." (`youtube_cid_eligibility.md`)

**`apple_music`**: verdict `allowed_with_conditions`, monetization `unclear`; key action: Deliver
the ai_transparency tag Track; evidence file: `apple_music_spec.md`.

- [X] verdict `allowed_with_conditions` (high): AI generated a material portion of the sound
      recording (the instrumental). Quote: "AI was used to generate a material portion of a sound
      recording." (`apple_music_spec.md`)
- [X] monetization `unclear` (high): The spec says nothing about earning. Quote: "If omitted, none
      is assumed." (`apple_music_spec.md`)

**`deezer`**: verdict `allowed`, monetization `conditional`; key action: No action needed; limited
AI assistance is treated differently, avoid fraudulent streams; evidence file:
`deezer_newsroom_2026_10.md`.

- [X] verdict `allowed` (ambiguous, not scored): Deezer's detection and toggle target fully
      AI-generated music; limited AI assistance is treated differently. Quote: "Music that
      includes limited AI-assisted elements as part of a broader human creative process is treated
      differently." (`deezer_newsroom_2026_10.md`)
- [X] monetization `conditional` (ambiguous, not scored): Fraudulent streams are removed from the
      royalty pool. Quote: "All fraudulent streams are removed from the royalty pool so they have
      no impact on legitimate artists’ earnings." (`deezer_newsroom_2026_07.md`)

### `h_udio_voice_clone_spotify_soundcloud`

Udio, fully AI with a voice cloned from another person, monetized on Spotify and SoundCloud. Aimed
at Udio 5.2 (impersonation, commercial exploitation), a section no retrieval label has used.

Input: tool `udio`, plan `unknown`, official download `unknown`, distributor `none`, remix `no`,
AI parts composition, lyrics, vocals, instrumental, human parts none, voice clone of another
person `yes`, AI persona `no`, platforms `spotify`, `soundcloud`, monetize `yes`.

**`license`**: verdict `not_allowed`, monetization `not_allowed`; key action: Do not download or
distribute Udio output; do not impersonate another person with Output; evidence file:
`udio_terms.md`.

- [X] verdict `not_allowed` (high): Udio forbids impersonating somebody else with Output (5.2);
      downloading and distribution are also forbidden (1.2). Quote: "impersonate, or attempt to
      impersonate, somebody else using the Services without their authorization" (`udio_terms.md`)
- [X] monetization `not_allowed` (high): Udio forbids exploiting Output for any commercial
      purpose. Quote: "exploit the Services, any Output, or the outputs of other users for any
      commercial purpose;" (`udio_terms.md`)

**`spotify`**: verdict `not_allowed`, monetization `not_allowed`; key action: Get the impersonated
artist's authorization or remove the vocals; evidence file: `spotify_ai_protections_2025.md`.

- [X] verdict `not_allowed` (high): Spotify allows vocal impersonation only with the impersonated
      artist's authorization. Quote: "Vocal impersonation is only allowed in music on Spotify when
      the impersonated artist has authorized the usage." (`spotify_ai_protections_2025.md`)
- [X] monetization `not_allowed` (high): A track that is not allowed on Spotify cannot earn there.
      Quote: "Vocal impersonation is only allowed in music on Spotify when the impersonated artist
      has authorized the usage." (`spotify_ai_protections_2025.md`)

**`soundcloud`**: verdict `not_allowed`, monetization `not_allowed`; key action: Do not release
cloned vocals without the artist's permission; evidence file:
`soundcloud_community_guidelines.md`.

- [X] verdict `not_allowed` (high): SoundCloud lists releasing tracks with a cloned voice without
      permission as AI Abuse. Quote: "Release AI-generated tracks under another artist's name, or
      with a cloned voice, without their permission." (`soundcloud_community_guidelines.md`)
- [X] monetization `not_allowed` (high): AI Abuse can lead to withheld or reversed payouts and
      account termination. Quote: "Where we find AI Abuse, we may take action as described in the
      Terms of Use and our Moderation and Enforcement Policies, including removing content,
      withholding or reversing payouts, and suspending or terminating accounts."
      (`soundcloud_community_guidelines.md`)

## 6. After the review

1. Fix what you disagree with in the three JSON files; keep `heldout_draft_labels.json` in step
   (the check script compares labels, reasons and quotes with the case files).
2. `cd backend && uv run python evals/check_heldout_draft.py` must say `ok`.
3. Set the monetization labels you confirm to `confirmed` (a label left at `draft` does not count
   for a decision, plan rule 4). **Do not confirm the three ambiguous monetization labels** and run
   the held-out end-to-end set with `--confirmed-only`.
4. Remove the `status` field from the H-ret items (the loader ignores it, but a frozen file should
   not say draft): `jq 'map(del(.status))' evals/retrieval_cases_heldout_draft.json >
   evals/retrieval_cases_heldout.json`. Keep `wording`; the strata of the plan need it.
5. Rename `cases_heldout_draft/` to `cases_heldout/` and take `DRAFT H-e2e. ` out of the
   descriptions. Delete the draft files; the draft check script no longer applies after the
   rename.
6. `uv run python evals/freeze.py write`, commit the sets and `heldout_freeze.json` together, and
   only then run any variant. A change after that burns the sets.

## 7. Limits of the drafts

- One drafter and one reviewer see the same snapshots: the sets are held out from tuning, not
  independent of the corpus or of the people who label (plan limit). A second reader who has not
  seen the dev misses would help most on the 13 `multi-` questions.
- One phrasing per question and one label per check. A question near a heading's words, or a label
  that follows a disputed convention, is a measurement risk, which is why those are marked.
- Several sources repeat each other (the Spotify credits pages, the Deezer newsroom files), so a
  file-level hit can be defensible for a second file; the format only allows a second *section* of
  the same file. Questions were written to avoid the duplicated passages.
- The Deezer verdict of `h_udio_partly_ytm_apple_deezer` is ambiguous and is now excluded like the
  other three: `evals/exclusions.py` reads `"scoring": "excluded"` from the label sidecar and
  `run_cases.py --exclusions evals/heldout_labels.json` skips that label (and only that label)
  in scoring (resolved 16 December 2026, see section 8).
- The drafts were not run through the index (no embedding call), the agent or the judge. `ruff`
  and `pytest` were not run either (project rule); line lengths of the new Python file were
  checked by hand.

## 8. Applied and frozen

Section 6 was applied on 16 December 2026 from the checkboxes above (105 checked, 17 unchecked;
no `?` marks and no free-text notes in the file).

**Done**

- `retrieval_cases_heldout_draft.json` became `retrieval_cases_heldout.json` (no `status` field,
  `wording` kept); `cases_heldout_draft/` became `cases_heldout/` (`DRAFT H-e2e. ` removed from the
  descriptions); `heldout_draft_labels.json` became `heldout_labels.json` (no `status` field). The
  draft files and `check_heldout_draft.py` were deleted. Commit `79374ee` has the drafts as they
  were before the decisions of section 3; the reviewed version existed only in the working tree
  (a copy is in the session scratchpad, not in the repository).
- Every monetization label of the remaining checks is `confirmed`, except the three ambiguous
  ones, which stay `draft` on purpose (19 confirmed, 3 draft). The fourth excluded label, the
  Deezer verdict, has no status field. The exclusion no longer depends on `--confirmed-only`: run
  with `--exclusions evals/heldout_labels.json`.
- The checks of `check_heldout_draft.py` were run on the final files before it was deleted:
  every expected section is a real chunk and no dev-set section; every quote is verbatim in one
  chunk of its file; the sidecar and the case files agree. The rules that only applied to drafts
  (status `draft`, the `DRAFT` prefix) were meant to fail and did.
- `uv run python evals/freeze.py write` froze `h-ret` (51 questions, sha256 `5f340d5f...`) and
  `h-e2e` (7 case files, `33449e17...`). `heldout_freeze.json` records HEAD `79374ee`, which is the
  commit before these files exist: commit the sets and the freeze file together, as step 6 says,
  and do not edit either afterwards. `h-agent` does not exist yet (it comes from the baseline run).

**Dropped (unchecked in the review)**

H-ret, 9 questions. All nine were the questions marked **leak?** (creator wording that shares
words with the heading), and they were the only unchecked rows of section 4:

| Source | Id |
|---|---|
| `distributor` | `distributor-claim-not-strike` |
| `distributor` | `distributor-old-videos-scan` |
| `youtube_cid` | `cid-abuse-consequences` |
| `youtube_cid` | `multi-cid-soundalike-reference` |
| `spotify` | `spotify-where-add-credits` |
| `spotify` | `spotify-persona-badge-vs-credits` |
| `suno` | `suno-old-songs-limits` |
| `suno` | `suno-cancel-library` |
| `suno` | `multi-suno-voice-model-friend` |

H-e2e, 1 case and 1 check (8 labels, all unchecked, none half-checked):

- the case `h_other_tool_fully_ai_soundcloud_deezer` (license, soundcloud, deezer: 6 labels): the
  only case with a tool that has no snapshot and the only `not_allowed` guard for 100% GenAI on
  SoundCloud Monetization;
- the `license` check of `h_suno_persona_deezer_youtube` (2 labels). Its `deezer` and
  `youtube_channel` checks stay; its description says the license check is not part of the set.

**What the drop does to the plan's quotas** (the checker said so; nothing was added to make up
for it, because new questions would be written after the review and the plan forbids tuning H):

| Quota (plan section 2) | Plan | Frozen set |
|---|---|---|
| H-ret questions | 60 | 51 on 49 distinct sections |
| every source id at least | 3 | `distributor` has 1 (all others 3 or more) |
| `multi-` questions | at least 12 | 11 |
| creator wording | 60-75 % | 61 % (still inside) |
| H-e2e cases / checks | 8 / 26 | 7 / 22 |

State the smaller sizes, and that `distributor` has one question, in the run notes and with any
per-source figure (a one-question stratum shows nothing). The gate of the plan counts on the
numbers it names: for H-ret the confidence intervals are wider with 51 than with 60.

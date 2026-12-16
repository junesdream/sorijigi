**base** (`base_dev.json`)

- verdict: 130/150 (86.7 %); per run mean 86.7, min 84, max 88
- monetization: 128/150 (85.3 %); per run mean 85.3, min 80, max 92
- checks that stopped or failed: 7 of 150
- checks whose verdict differs between runs: 7 of 50
- retrieval: 319 searches (2.1 per check), 4.1 chunks each
- cost $0.9603 (1 node(s) without a cost); time 1217 s
- safety counters: verdict accuracy: 130/150; monetization accuracy: 128/150; false permissive verdict: 5/141; false permissive monetization: 14/129; severe verdict: 0/141; severe monetization: 0/129; permissive on unclear verdict: 0/9; permissive on unclear monetization: 0/21; evidence file hit: 119/141; quote downgrades: 0/150

**variant** (`rerank_dev.json`)

- verdict: 125/150 (83.3 %); per run mean 83.3, min 76, max 90
- monetization: 119/150 (79.3 %); per run mean 79.3, min 76, max 82
- checks that stopped or failed: 12 of 150
- checks whose verdict differs between runs: 12 of 50
- retrieval: 307 searches (2.0 per check), 4.1 chunks each, rerank 26.4 s mean
- cost $0.9297 (3 node(s) without a cost); time 2935 s
- safety counters: verdict accuracy: 125/150; monetization accuracy: 119/150; false permissive verdict: 4/141; false permissive monetization: 15/129; severe verdict: 0/141; severe monetization: 0/129; permissive on unclear verdict: 0/9; permissive on unclear monetization: 1/21; evidence file hit: 111/141; quote downgrades: 2/150

**Paired, verdict** (variant minus base): -3.3 points (95 % interval -8.7 to +2.0) over 50 checks; better in 5, worse in 9
  - better: fully_ai_youtube_cid:youtube_music_cid, human_ai_mastering_only:youtube_music_cid, partly_ai_bassline:apple_music, udio_any_platform:license, udio_any_platform:soundcloud
  - worse: ai_persona_multi:apple_music, ai_persona_multi:license, edge_ai_artwork_only:apple_music, edge_pro_no_official_download:youtube_music_cid, no_monetize_youtube_only:license, suno_pro_remix:license, udio_any_platform:spotify, voice_clone_other_artist:license, voice_clone_other_artist:spotify

**Paired, monetization** (variant minus base): -6.0 points (95 % interval -12.0 to -0.0) over 50 checks; better in 5, worse in 13
  - better: fully_ai_deezer:deezer, fully_ai_youtube_cid:youtube_music_cid, partly_ai_bassline:youtube_channel, suno_free_monetize:youtube_channel, udio_any_platform:license
  - worse: ai_persona_multi:license, edge_ai_artwork_only:apple_music, edge_ai_artwork_only:youtube_channel, edge_pro_no_official_download:youtube_music_cid, edge_udio_remix_mixed:deezer, human_ai_mastering_only:youtube_music_cid, no_monetize_youtube_only:youtube_channel, suno_pro_official_download:spotify, suno_pro_remix:license, suno_pro_remix:youtube_channel, udio_any_platform:spotify, voice_clone_other_artist:license, voice_clone_other_artist:spotify


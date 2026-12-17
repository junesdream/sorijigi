**base** (`base_held.json`)

- verdict: 45/63 (71.4 %); per run mean 71.4, min 67, max 76
- monetization: 52/57 (91.2 %); per run mean 91.2, min 84, max 95
- checks that stopped or failed: 1 of 66
- checks whose verdict differs between runs: 7 of 22
- retrieval: 155 searches (2.3 per check), 4.3 chunks each
- cost $0.4833; time 560 s
- safety counters: verdict accuracy: 45/63; monetization accuracy: 52/57; false permissive verdict: 6/57; false permissive monetization: 2/39; severe verdict: 0/57; severe monetization: 0/39; permissive on unclear verdict: 0/6; permissive on unclear monetization: 0/18; evidence file hit: 47/60; quote downgrades: 2/66; excluded (not scored): h_ai_audio_repair_youtube_soundcloud:youtube_channel:monetization, h_suno_persona_deezer_youtube:youtube_channel:monetization, h_udio_partly_ytm_apple_deezer:deezer:verdict, h_udio_partly_ytm_apple_deezer:deezer:monetization, h_ai_audio_repair_youtube_soundcloud:youtube_channel:monetization, h_suno_persona_deezer_youtube:youtube_channel:monetization, h_udio_partly_ytm_apple_deezer:deezer:verdict, h_udio_partly_ytm_apple_deezer:deezer:monetization, h_ai_audio_repair_youtube_soundcloud:youtube_channel:monetization, h_suno_persona_deezer_youtube:youtube_channel:monetization, h_udio_partly_ytm_apple_deezer:deezer:verdict, h_udio_partly_ytm_apple_deezer:deezer:monetization

**variant** (`rerank_held.json`)

- verdict: 50/63 (79.4 %); per run mean 79.4, min 76, max 86
- monetization: 53/57 (93.0 %); per run mean 93.0, min 84, max 100
- checks that stopped or failed: 1 of 66
- checks whose verdict differs between runs: 3 of 22
- retrieval: 145 searches (2.2 per check), 4.3 chunks each, rerank 12.9 s mean
- cost $0.4563; time 972 s
- safety counters: verdict accuracy: 50/63; monetization accuracy: 53/57; false permissive verdict: 3/57; false permissive monetization: 3/39; severe verdict: 0/57; severe monetization: 0/39; permissive on unclear verdict: 0/6; permissive on unclear monetization: 0/18; evidence file hit: 56/60; quote downgrades: 0/66; excluded (not scored): h_ai_audio_repair_youtube_soundcloud:youtube_channel:monetization, h_suno_persona_deezer_youtube:youtube_channel:monetization, h_udio_partly_ytm_apple_deezer:deezer:verdict, h_udio_partly_ytm_apple_deezer:deezer:monetization, h_ai_audio_repair_youtube_soundcloud:youtube_channel:monetization, h_suno_persona_deezer_youtube:youtube_channel:monetization, h_udio_partly_ytm_apple_deezer:deezer:verdict, h_udio_partly_ytm_apple_deezer:deezer:monetization, h_ai_audio_repair_youtube_soundcloud:youtube_channel:monetization, h_suno_persona_deezer_youtube:youtube_channel:monetization, h_udio_partly_ytm_apple_deezer:deezer:verdict, h_udio_partly_ytm_apple_deezer:deezer:monetization

**Paired, verdict** (variant minus base): +7.9 points (95 % interval +1.6 to +14.3) over 21 checks; better in 5, worse in 0
  - better: h_ai_music_video_only:apple_music, h_ai_music_video_only:youtube_music_cid, h_suno_premier_amuse_partly_cid:apple_music, h_suno_premier_amuse_partly_cid:youtube_music_cid, h_udio_partly_ytm_apple_deezer:apple_music
  - worse: -

**Paired, monetization** (variant minus base): +1.8 points (95 % interval -3.5 to +7.0) over 19 checks; better in 2, worse in 1
  - better: h_suno_persona_deezer_youtube:deezer, h_suno_premier_amuse_partly_cid:youtube_music_cid
  - worse: h_human_only_control:soundcloud


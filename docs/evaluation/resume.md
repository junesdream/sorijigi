# Resume evaluation (P4.5)

How: `evals/resume_eval.py` runs every case with ≥ 3 checks, cancels the task 3 s after the 3rd check node starts (simulated crash), then resumes with a new SQLite connection and a new compiled graph on the same thread_id.

| case | cancelled in | resumed ok | nodes run twice | duplicated findings | total cost | time |
|---|---|---|---|---|---|---|
| ai_persona_multi | apple_music | yes | apple_music | 0 | $0.0236 | 172.9 s |
| human_ai_mastering_only | spotify | yes | spotify | 0 | $0.0147 | 95.8 s |
| partly_ai_bassline | spotify | yes | spotify | 0 | $0.0225 | 146.3 s |
| suno_free_monetize | spotify | yes | spotify | 0 | $0.0126 | 85.7 s |
| suno_pro_official_download | apple_music | yes | apple_music | 0 | $0.0149 | 95.7 s |
| udio_any_platform | spotify | yes | spotify | 0 | $0.0220 | 133.4 s |
| voice_clone_other_artist | soundcloud | yes | soundcloud | 0 | $0.0140 | 82.6 s |

Result: resume success rate 7/7 = 100 %; only the interrupted node ran twice; 0 duplicated findings; total $0.12.

Limits: the cost of a cancelled in-flight call is not recorded, so "aborted partial cost" ($0–0.0006) is a lower bound. Resume needs at least one checkpoint.

Bug found by the resume tests: LangGraph's default checkpoint durability is async (written while the next step runs). A cancel right after a node finished could lose that checkpoint, so finished nodes ran again. Fix: `durability="sync"`.

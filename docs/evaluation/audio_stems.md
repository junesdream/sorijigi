# Stage C: Demucs stems, and whether searching them helps

*Dev-partition subset, 17 December 2026. The held-out partition was not touched. Script:
`backend/evals/audio_stems_eval.py`; scores per case in the git-ignored
`data/audio_eval/_cache/stems_dev_60s.json`.*

## 1. The result in four sentences

1. **Searching the instrumental and the vocals as well finds more of a reference that lies under
   another track:** on 32 `mixed` queries (the reference at -6 and -12 dB under another track) the
   full mix alone found **17** (53 %), full mix or a stem found **21** (66 %). Four were gained, none
   was lost.
2. **The gain comes from borderline cases.** The four full-mix scores were 8, 9, 11 and 12 against
   a limit of 13; the stems brought three over it through the instrumental (13, 15, 16) and one
   through the vocals (22). The instrumental alone found 19 (59 %), the vocals alone 13 (41 %).
3. **No false alarms were seen:** 0 of 30 separated negatives reached the limit with the full mix,
   the instrumental or the vocals (highest score 7, 8 and 0). With 30 negatives the one-sided 95 %
   upper bound is 9.5 %: it shows no big problem, it does not show a rate of 1 %.
4. **It is the slowest stage by far:** about as long as the audio on the M1 CPU (60 s of audio:
   about 65 s; 120 s: 129 s; model load 18 s once), against under 1 s for B. So the stage splits
   only the first 120 s of an upload, and it is a **modest, unconfirmed gain** (small subset, dev
   only), kept behind the non-commercial flag and listed last.

## 2. What was run

| | |
|---|---|
| Model | htdemucs (`adefossez/HTDemucs`, revision `cbc8a9b`), CPU, no shifts, segment overlap 0.25. The instrumental is drums + bass + other, summed. |
| Cases | the first 16 `mixed` cases per level of the **dev** partition (`mix_m6`, `mix_m12`: the reference from the first second under another track, over the length of the shorter) and the first 30 negatives |
| Query | the **first 60 s** of each case (the queries are whole tracks, 3.5 minutes at the median, and separating takes as long as the audio). The full-mix baseline uses the same 60 s |
| Index | the dev collection (135 tracks) at production density (40 landmarks per second) |
| Limit | 13: the lowest score that at most 1 % of the **177** dev negatives reach as full mixes of the same 60 s. The same limit is applied unchanged to the stems, which have fewer peaks (so it is strict for them) |
| A hit | the top match is the expected reference and its score reaches the limit |

Input quality: the eval set stores 16 kHz mono audio, which Demucs gets upsampled to 44.1 kHz and
as the same channel twice. Real uploads are usually better, and the stems of better audio are
better, so this is the harder case. The stems are compared with the **full-mix** references (no
stems of the references were made).

## 3. Result

| `mixed`, n = 32 (16 per level) | found | rate (95 % Clopper-Pearson) |
|---|---|---|
| Full mix (what stage B does) | 17 | 53 % (35 to 71 %) |
| Instrumental stem | 19 | 59 % (41 to 76 %) |
| Vocals stem | 13 | 41 % (24 to 59 %) |
| **Full mix or a stem** (what B and C show together) | **21** | **66 % (47 to 81 %)** |
| Gained by the stems / lost | 4 / 0 | |

Per level: `mix_m12` 8 / 9 / 6 / **10**, `mix_m6` 9 / 10 / 7 / **11** (full / instrumental /
vocals / any). Wrong reference above the limit: 2 of 96 searches.

**Separated negatives (n = 30), at the limit 13:** full mix 0, instrumental 0, vocals 0; highest
score 7, 8 and 0. (Separation artefacts did not make the vocals stem match: it is nearly empty for
an instrumental track, which is also why its scores are low.)

**The proposed bar** (plan, 4.C): a stage uses stems if the true-positive rate rises by at least 5
points at the same false-alarm rate. The point estimate is **+12.5 points** (4 of 32, none lost),
**but** the paired difference is not statistically firm: with 4 gained and 0 lost the one-sided
sign test gives p = 0.06. This is an indication on a dev subset, not a held-out result.

## 4. How far to trust it, and what was not measured

- **Small and dev-only.** 32 queries, 60 s windows. A held-out run (240 mixed cases and the
  negatives) would take about 6 hours of CPU. It was not run; the numbers above could shrink.
- **One kind of "under another track".** The reference is added at a fixed level over the whole
  query. A reference under *vocals* (the human voice of another song on top) is not in the set.
- **Stage G per stem is not measured.** The style hints have no ground truth for the mixes (the
  30 CLAP references are a subset of the collection), so nothing says whether the style of the
  instrumental or of the vocals is a better question than the style of the mix. The card shows
  them as hints; the evaluation does not support more.
- **Stage F on stems was not run** (the plan listed it as an experiment); F is off by default and
  its result is format-bound.
- **The bands of a stem are borrowed.** They are the limits measured for full mixes, by the length
  that was searched. The card says that a part has fewer fingerprints and to check by ear.
- **The cost is real.** About one minute of CPU per minute of audio, 600 MB to 900 MB of RAM while
  it runs, 18 s to load (all on the M1 CPU). Fine on a 8 GB Mac for one job at a time (the job
  queue already runs one), too slow for a hosted CPU container for long uploads; the plan's GPU
  class would make it seconds. Apple's GPU (MPS) does help: on a Mac mini M4 the 120 s split took
  10.5 s against 54 s on its CPU, with the same stems to 94 dB
  ([audio_device.md](audio_device.md)); the stage follows `AUDIO_DEVICE` since then.
- **Weights.** Their licence is unclear (MUSDB), so the stage is `noncommercial`; see
  `docs/design/audio_licences.md`.

## 5. In the product

- Stage `C` in the job (`StemsStage`): the vocals and the instrumental of the first 120 s, each with
  the landmark hints (as B) and the style hits (as G). `AUDIO_MODE=check` and
  `AUDIO_NONCOMMERCIAL=true` switch it on; `scripts/setup_audio.sh` installs `demucs` 4.1.0 (outside
  the lock: it pins numpy < 2 on Intel Macs). It runs after B and G, so those results appear first.
- The card shows each stem with its hints and says how much was split.
- Checked by hand against the real worker: a 60 s upload (a dev reference at -6 dB under another
  song) ran B (found it, score 40, medium), G and C in 65 s in total; C took 52 s, the vocals stem
  found the reference with score 64 (`high`), the instrumental with 24.

## 6. Reproduce

```bash
cd backend && scripts/setup_audio.sh
uv run --extra audio --extra audio-build --extra audio-stems python evals/audio_stems_eval.py
# about 70 minutes: 62 separations; resumes from the cache after an interruption
```

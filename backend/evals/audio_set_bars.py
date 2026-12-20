"""The bars of the Part 2 stages, written down before any stage is run on the held-out set.

The plan (docs/design/audio_check_plan.md, section 4) proposed them; the developer asked for them
to be set without further questions, and this file is that decision. They are hashed into the
freeze file, so changing one after the first held-out run shows up as a different freeze.

False alarms are gated at 1 %, not at the 0.1 % of the plan: 0.1 % cannot be shown with a few
hundred held-out negatives (zero errors in n tracks only proves a rate below about 3/n at 95 %).
The 0.1 % figure is reported as that upper bound and becomes a gate when the negatives reach
3,000 (the whole commercial pack, build step 2).
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class Bar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: Literal["A", "B", "C", "D", "E", "F", "G"]
    name: str
    classes: list[str]  # case kinds or transforms the number is measured on
    metric: str
    threshold: str  # in words and numbers, as it is judged
    if_missed: str  # what happens to the stage


BARS: list[Bar] = [
    Bar(stage="B", name="copies and excerpts",
        classes=["exact_copy: mp3_128 mp3_64 mono_16k",
                 "altered_copy: eq noise20 excerpt30 excerpt10"],
        metric="true-positive rate at <= 1 % false alarms on held-out negatives (all, then per "
               "genre), 95 % Wilson interval over artists",
        threshold="TPR >= 95 % on every listed class; zero-error upper bound for 0.1 % reported",
        if_missed="stage ships experimental, behind its flag, with the misses listed"),
    Bar(stage="B", name="where in the track",
        classes=["splice: splice10", "altered_copy: excerpt10 excerpt5"],
        metric="share of hits whose reported time offset is within 1 s of the truth",
        threshold=">= 90 % of the hits",
        if_missed="no timestamps are shown on the card"),
    Bar(stage="B", name="synthetic remixes (cut-ups of a reference; SYNTHETIC, not real remixes)",
        classes=["remix_synth: cutup", "remix_synth: cutup_tempo, cutup_mix"],
        metric="share of cases where the parent is the top hit, at <= 1 % false alarms on "
               "held-out negatives; per variant",
        threshold="cutup >= 90 %; cutup_tempo and cutup_mix reported, not gated (a landmark "
                  "fingerprint is not made for tempo or key changes: the number is the limit "
                  "that goes on the card)",
        if_missed="cutup below 90 %: the excerpt row of the first bar is suspect too; no "
                  "remix claim"),
    Bar(stage="B", name="covers are not copies (SYNTHETIC covers)",
        classes=["cover_synth"],
        metric="share of synthetic covers that B reports as a copy of their parent",
        threshold="<= 1 %: a cover is another recording, so a hit would mean B matches something "
                  "other than the recording",
        if_missed="B is not shown for songs it cannot tell from a performance of them"),
    Bar(stage="A", name="released recordings",
        classes=["local released-track set (not in this repository)"],
        metric="found rate on exact and re-encoded copies; recordings that are the wrong one",
        threshold=">= 90 % found, 0 wrong-recording hits on negatives",
        if_missed="stage off; the commercial licence question stays open either way"),
    Bar(stage="G", name="style hint",
        classes=["exact_copy", "altered_copy", "negative"],
        metric="AUC of the top-1 score, copies against held-out negatives, re-measured at each "
               "collection size (28, about 1,000, whole pack)",
        threshold="AUC >= 0.90 at the size shown to users; otherwise no band, only 'nearest "
                  "references'",
        if_missed="band cut, list of nearest references stays"),
    Bar(stage="F", name="false positives on human music",
        classes=["f_human", "f_human_codec"],
        metric="false-positive rate, 95 % Clopper-Pearson upper bound, per genre and per codec",
        threshold="FPR <= 0.5 % overall and the 95 % upper bound < 2 %",
        if_missed="not shown at all (the owner-only hint needs this number to be quotable)"),
    Bar(stage="F", name="detection of fresh Suno output",
        classes=["f_ai_codec: pack_like (the human tracks are MP3, 16 kHz, mono, 24 kbps)",
                 "f_ai: Suno v5.5 and v5, reported with the format confound"],
        metric="true-positive rate, per generator version; the gate is the pack_like row, "
               "because 48 kHz stereo Suno files against 16 kHz mono human files could be told "
               "apart by bandwidth or bitrate alone",
        threshold="TPR >= 90 % on v5.5 and v5 in the pack_like row; older versions are "
                  "reported, not gated",
        if_missed="shown with the measured miss rate in the sentence, or off"),
    Bar(stage="F", name="partly-AI tracks (SYNTHETIC mixes of human and Suno audio)",
        classes=["partly_ai_synth: section25 section50 section75 layer_m6, orig and pack_like"],
        metric="share flagged as AI at the threshold chosen for the two F bars above, per "
               "variant, with 95 % Clopper-Pearson interval",
        threshold="reported, not gated (no prior for it). The card text for a flagged track "
                  "names the smallest AI share that is detected at >= 90 %",
        if_missed="the card says the detector is for whole tracks"),
    Bar(stage="C", name="stems earn their cost",
        classes=["exact_copy", "altered_copy", "mixed", "f_human", "remix_synth",
                 "acappella, remix (empty while ccMixter refuses the files)"],
        metric="per stage, the same held-out run with and without stems",
        threshold="TPR up >= 5 points at the same false-alarm rate, or a class that was 0 becomes "
                  "measurable (reused vocals); false positives of F up by no more than 0.5 point",
        if_missed="that stage does not use stems"),
    Bar(stage="E", name="melody evidence",
        classes=["cover_synth (SYNTHETIC covers)",
                 "acappella, remix (empty while ccMixter refuses the files)"],
        metric="gain in D's TPR at the same false-alarm rate",
        threshold=">= 5 points, else D uses a melody algorithm of its own",
        if_missed="stage dropped"),
    Bar(stage="D", name="covers",
        classes=["cover_synth (SYNTHETIC covers: 12 dev, 36 held-out)", "negative",
                 "negative_same_artist"],
        metric="TPR on covers at <= 1 % false alarms on same-genre negatives; no 'high' band "
               "result on negatives",
        threshold="TPR >= 60 % on the held-out synthetic covers (36 pairs). A re-played melody "
                  "is an easier case than a human cover with a new arrangement: passing here "
                  "does not show the card works on real covers, and the card says so",
        if_missed="card stays off (flag); the build keeps the code and the measured numbers"),
]

// The audio check job for the fake API (AUDIO_MODE=check): POST /runs/{id}/audio-jobs makes a
// job; every GET of the job moves it on, as the real worker would between two polls:
//   queued -> running (stage A done) -> done (A, B, F and G) or failed (A done, then broke).
// Stage A is "unavailable" (AcoustID is off), B finds a passage, F is the detector (owner only,
// with its error rates) and G finds a similar sound.
type Job = Record<string, unknown>;

export type AudioCheckFake = {
  handle: (
    pathname: string, method: string,
  ) => { status: number; body: unknown; headers?: Record<string, string> } | null;
  jobOf: (runId: string) => Job | null; // the latest job, as the run view carries it
  uploads: () => number;
};

const NOTE =
  "Hints to listen to, not evidence of copying and not legal advice. " +
  "A stage that finds nothing does not show that a track is original.";

const STAGE_A = {
  stage: "A", status: "unavailable", seconds: 0, model_revision: "", reference_set: "",
  reason: "AcoustID is switched off on this server (non-commercial use only).", recordings: [],
};
const STAGE_A2 = {
  stage: "A2", status: "done", seconds: 1.2, model_revision: "AudD standard endpoint",
  reference_set: "AudD music database", reason: "", excerpts: 3,
  recordings: [{
    title: "Warriors", artist: "Imagine Dragons", album: "Smoke + Mirrors",
    release_date: "2014-09-18", label: null, url: "https://lis.tn/Warriors", timecode: "00:40",
    excerpt_start_s: 40, excerpt_end_s: 52,
  }],
};
const STAGE_B = {
  stage: "B", status: "done", seconds: 0.4, model_revision: "audfprint 3a1b2c3, density 40",
  reference_set: "496 tracks", reason: "", query_seconds: 200,
  hints: [{
    reference: {
      id: "fma-1", title: "Drunk", artist: "Chamomile", license: "CC-BY 3.0",
      url: "https://freemusicarchive.org/music/Chamomile/Drunk",
    },
    score: 60, band: "high", query_start_s: 10, query_end_s: 70, reference_start_s: 5,
    reference_end_s: 65, offset_s: -5,
  }, {
    reference: {
      id: "fma-2", title: "Maybe", artist: "Other", license: "CC0 1.0", url: "https://example.org/m",
    },
    score: 12, band: "low", query_start_s: 90, query_end_s: 100, reference_start_s: 1,
    reference_end_s: 11, offset_s: -89,
  }],
};
const STAGE_F = {
  stage: "F", status: "done", seconds: 1.2, model_revision: "sonics-spectttra-alpha-120s@094b32a",
  reference_set: "", reason: "", score: 0.91, flagged: true, threshold: 0.8, window_start_s: 0,
  window_end_s: 120, track_seconds: 200, owner_only: true,
  rates: {
    evaluation: "Measured on the held-out part of our frozen evaluation set.",
    human_tracks: 688, human_flagged: 2, false_positive_rate: 0.0029, false_positive_upper95: 0.0087,
    ai_tracks: 97, ai_detected: 3, detection_rate: 0.031, detection_lower95: 0.006,
  },
};
// Stage C: the full mix hides the reference, the instrumental stem finds it.
const STAGE_C = {
  stage: "C", status: "done", seconds: 130, model_revision: "htdemucs@cbc8a9b",
  reference_set: "stems against full-mix references", reason: "", query_seconds: 120,
  stems: [{
    stem: "vocals", landmark: [], style: null,
  }, {
    stem: "instrumental",
    landmark: [{
      reference: {
        id: "fma-3", title: "Hidden Beat", artist: "Under", license: "CC-BY 4.0",
        url: "https://example.org/h",
      },
      score: 40, band: "high", query_start_s: 20, query_end_s: 50, reference_start_s: 0,
      reference_end_s: 30, offset_s: -20,
    }],
    style: { hits: [], model: "laion/clap-htsat-unfused", reference_count: 30, top_band: null, note: "Hint." },
  }],
};
// Stage D: a reference with the same chords (and, with the melody on, the same melody line).
const STAGE_D = {
  stage: "D", status: "done", seconds: 3.1, model_revision: "essentia 2.1b6 HPCP + cross-similarity",
  reference_set: "496 tracks", reason: "", query_seconds: 90, melody_used: false,
  hints: [{
    reference: {
      id: "fma-4", title: "Old Tune", artist: "Cover Band", license: "CC-BY 4.0",
      url: "https://example.org/o",
    },
    score: 7.2, band: "medium", harmony: 7.2, melody: null,
  }],
};
const STAGE_G = {
  stage: "G", status: "done", seconds: 4, model_revision: "laion/clap-htsat-unfused@abc1234",
  reference_set: "30 tracks", reason: "",
  similarity: {
    hits: [{
      title: "Calm Waters", artist: "Nova", license: "CC-BY 4.0", url: "https://example.org/c",
      score: 0.82, band: "medium",
    }],
    model: "laion/clap-htsat-unfused", reference_count: 30, top_band: "medium", note: "Hint.",
  },
};

// `failFirst`: the first job ends failed. `busy`: the first upload is refused (503, audio_busy).
// `notFlagged`: the detector does not flag the track. `noDetector`: stage F is off on the server.
// `stems`: stage C (vocals and instrumental) is on and finds a reference in the instrumental.
// `cover`: stage D (same chords) is on and finds one; `coverMelody` adds the melody line to its
// hint; `coverNothing`: it ran and found nothing. `found`: what B and G find ("weak": only
// low-band hints, "nothing": no hints at all; the default has a high and a medium one).
// `styleNearest`: G searched the large set, which has no bands (the nearest references only).
// `recognized`: stage A2 (a recognition service, excerpts sent) is on and names a recording.
export function audioCheckFake(
  options: {
    failFirst?: boolean; busy?: boolean; notFlagged?: boolean; noDetector?: boolean; stems?: boolean;
    cover?: boolean; coverMelody?: boolean; coverNothing?: boolean; found?: "weak" | "nothing";
    styleNearest?: boolean; recognized?: boolean;
  } = {},
): AudioCheckFake {
  const withCover = !!(options.cover || options.coverMelody || options.coverNothing);
  const expected = [
    "A", ...(options.recognized ? ["A2"] : []),
    ...(options.noDetector ? ["B", "G"] : ["B", "F", "G"]),
    ...(withCover ? ["D"] : []),
    ...(options.stems ? ["C"] : []),
  ];
  const stageD = options.coverNothing
    ? { ...STAGE_D, hints: [] }
    : options.coverMelody
      ? { ...STAGE_D, melody_used: true, hints: [{ ...STAGE_D.hints[0], melody: 3.4 }] }
      : STAGE_D;
  const stageF = options.notFlagged ? { ...STAGE_F, score: 0.2, flagged: false } : STAGE_F;
  const keep = (band: string) => options.found === "nothing" ? false
    : options.found === "weak" ? band === "low" : true;
  const stageB = { ...STAGE_B, hints: STAGE_B.hints.filter((h) => keep(h.band)) };
  const gHits = STAGE_G.similarity.hits.map((h) => options.found === "weak"
    ? { ...h, score: 0.31, band: "low" } : h).filter((h) => keep(h.band));
  const nearest = gHits.map((h) => ({ ...h, score: 0.97, band: null }));
  const stageG = options.styleNearest
    ? { ...STAGE_G, reference_set: "496 references", similarity: {
      ...STAGE_G.similarity, hits: nearest, top_band: null, reference_count: 496,
      collection: "audio_style" } }
    : { ...STAGE_G, similarity: {
      ...STAGE_G.similarity, hits: gHits, top_band: gHits[0]?.band ?? null } };
  const jobs = new Map<string, Job & { polls: number; fails: boolean }>();
  const latest = new Map<string, string>();
  let uploads = 0;
  let refused = !!options.busy;

  const view = ({ polls, fails, ...job }: Job & { polls: number; fails: boolean }): Job => {
    if (polls === 0) return { ...job, status: "queued", stages: [] };
    if (polls === 1) return { ...job, status: "running", stages: [STAGE_A] };
    if (fails) {
      return { ...job, status: "failed", finished_at: "2026-12-17T10:00:09Z", error: "The audio check failed.", stages: [STAGE_A] };
    }
    return { ...job, status: "done", finished_at: "2026-12-17T10:00:09Z", stages: [
      STAGE_A, ...(options.recognized ? [STAGE_A2] : []), stageB,
      ...(options.noDetector ? [] : [stageF]), stageG,
      ...(withCover ? [stageD] : []), ...(options.stems ? [STAGE_C] : []),
    ] };
  };

  return {
    uploads: () => uploads,
    jobOf: (runId) => {
      const job = jobs.get(latest.get(runId) ?? "");
      return job ? view(job) : null;
    },
    handle(pathname, method) {
      const post = pathname.match(/^\/runs\/([^/]+)\/audio-jobs$/);
      if (post && method === "POST") {
        if (refused) {
          refused = false;
          return {
            status: 503, body: { detail: "Busy", code: "audio_busy" }, headers: { "retry-after": "60" },
          };
        }
        uploads += 1;
        const job_id = `job${uploads}`;
        const job = {
          job_id, run_id: post[1], status: "queued", created_at: "2026-12-17T10:00:00Z",
          finished_at: null, expected_stages: expected, stages: [], error: "", note: NOTE,
          polls: 0, fails: !!options.failFirst && uploads === 1,
        };
        jobs.set(job_id, job);
        latest.set(post[1], job_id);
        return { status: 202, body: view(job) };
      }
      const get = pathname.match(/^\/runs\/([^/]+)\/audio-jobs\/([^/]+)$/);
      if (get && method === "GET") {
        const job = jobs.get(get[2]);
        if (!job || job.run_id !== get[1]) return { status: 404, body: { detail: "unknown job" } };
        job.polls += 1;
        return { status: 200, body: view(job) };
      }
      return null;
    },
  };
}

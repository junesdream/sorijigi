// The audio check job for the fake API (AUDIO_MODE=check): POST /runs/{id}/audio-jobs makes a
// job; every GET of the job moves it on, as the real worker would between two polls:
//   queued -> running (stage A done) -> done (A, B and G) or failed (A done, then broke).
// Stage A is "unavailable" (AcoustID is off), B finds a passage, G finds a similar sound.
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
export function audioCheckFake(options: { failFirst?: boolean; busy?: boolean } = {}): AudioCheckFake {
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
    return { ...job, status: "done", finished_at: "2026-12-17T10:00:09Z", stages: [STAGE_A, STAGE_B, STAGE_G] };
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
          finished_at: null, expected_stages: ["A", "B", "G"], stages: [], error: "", note: NOTE,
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

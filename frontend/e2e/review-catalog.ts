// A catalog whose tracks wait for their review, for the fake API: it serves the catalog, the
// run of every track with its draft report, and POST /runs/{id}/review (which finishes the run).
type Track = { run_id: string; title: string; report: ReturnType<typeof import("./report-fixture").makeDraftReport> };

export type RecordedReview = { runId: string; body: Record<string, unknown> };

export type ReviewCatalog = {
  handle: (pathname: string, method: string, body: unknown) => { status: number; body: unknown } | null;
  reviews: () => RecordedReview[];
};

// `refuse`: runs whose review the API answers with 409 (not waiting any more).
export function reviewCatalog(tracks: Track[], refuse: string[] = []): ReviewCatalog {
  const done = new Set<string>();
  const reviews: RecordedReview[] = [];
  const statusOf = (id: string) => (done.has(id) ? "done" : "review_required");

  function view(track: Track) {
    return {
      run_id: track.run_id, status: statusOf(track.run_id), created_at: "2026-12-05T10:00:00Z",
      input: track.report.track, total_cost_usd: 0.2, cost_complete: true, needs_recheck: false,
      audio_file: null, usage: [],
      report: done.has(track.run_id) ? { ...track.report, status: "approved" } : track.report,
    };
  }

  return {
    reviews: () => reviews,
    handle(pathname, method, body) {
      if (pathname === "/catalogs/cat1") {
        return {
          status: 200,
          body: {
            catalog_id: "cat1", created_at: "2026-12-05T10:00:00Z", budget_usd: 5,
            total_cost_usd: 0.2 * tracks.length, cost_complete: true,
            tracks: tracks.map((track, index) => ({
              row: index + 1, run_id: track.run_id, title: track.title, artist: "Nova Lane",
              target_platforms: ["spotify", "youtube_channel"], status: statusOf(track.run_id),
              ai_tool: track.report.track.ai_tool,
              verdicts: track.report.checks.map(({ check, verdict, monetization }) => ({
                check, verdict, monetization,
              })),
              total_cost_usd: 0.2, cost_complete: true,
            })),
          },
        };
      }
      const run = pathname.match(/^\/runs\/([^/]+)(\/review)?$/);
      const track = run && tracks.find((t) => t.run_id === run[1]);
      if (!run || !track) return null;
      if (!run[2]) return method === "GET" ? { status: 200, body: view(track) } : null;
      if (method !== "POST") return null;
      if (refuse.includes(track.run_id) || done.has(track.run_id)) {
        return { status: 409, body: { detail: "The run is not waiting for a review." } };
      }
      reviews.push({ runId: track.run_id, body: body as Record<string, unknown> });
      done.add(track.run_id);
      return { status: 200, body: view(track) };
    },
  };
}
